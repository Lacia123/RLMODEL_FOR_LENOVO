"""PPO + GAE。"""

from __future__ import annotations

from dataclasses import dataclass, field

import torch
import torch.nn as nn

from . import config
from .model import ModeSelectActorCritic


@dataclass
class RolloutBatch:
    """一次/多篇文档采集的轨迹缓冲。"""

    obs: list[list[float]] = field(default_factory=list)
    actions: list[int] = field(default_factory=list)
    log_probs: list[float] = field(default_factory=list)
    rewards: list[float] = field(default_factory=list)
    values: list[float] = field(default_factory=list)
    dones: list[bool] = field(default_factory=list)
    masks: list[list[float]] = field(default_factory=list)

    def __len__(self) -> int:
        """步数。"""
        return len(self.actions)

    def extend(self, other: "RolloutBatch") -> None:
        """合并另一条轨迹。"""
        self.obs.extend(other.obs)
        self.actions.extend(other.actions)
        self.log_probs.extend(other.log_probs)
        self.rewards.extend(other.rewards)
        self.values.extend(other.values)
        self.dones.extend(other.dones)
        self.masks.extend(other.masks)


def compute_gae(
    rewards: list[float],
    values: list[float],
    dones: list[bool],
    *,
    gamma: float = config.GAMMA,
    lam: float = config.GAE_LAMBDA,
) -> tuple[list[float], list[float]]:
    """计算 GAE 优势与 returns。"""
    n = len(rewards)
    advantages = [0.0] * n
    last_gae = 0.0
    next_value = 0.0
    for t in reversed(range(n)):
        if dones[t]:
            next_value = 0.0
            last_gae = 0.0
        delta = rewards[t] + gamma * next_value - values[t]
        last_gae = delta + gamma * lam * last_gae
        advantages[t] = last_gae
        next_value = values[t]
    returns = [adv + val for adv, val in zip(advantages, values)]
    return advantages, returns


def ppo_update(
    model: ModeSelectActorCritic,
    optimizer: torch.optim.Optimizer,
    batch: RolloutBatch,
    *,
    device: torch.device | None = None,
) -> dict[str, float]:
    """对一批轨迹做 PPO clip 更新，返回 loss/entropy/kl 指标。"""
    device = device or config.DEVICE
    if len(batch) == 0:
        return {"policy_loss": 0.0, "value_loss": 0.0, "entropy": 0.0, "approx_kl": 0.0}

    advantages, returns = compute_gae(batch.rewards, batch.values, batch.dones)
    obs = torch.tensor(batch.obs, dtype=torch.float32, device=device)
    actions = torch.tensor(batch.actions, dtype=torch.long, device=device)
    old_log_probs = torch.tensor(batch.log_probs, dtype=torch.float32, device=device)
    adv = torch.tensor(advantages, dtype=torch.float32, device=device)
    ret = torch.tensor(returns, dtype=torch.float32, device=device)
    old_values = torch.tensor(batch.values, dtype=torch.float32, device=device)
    masks = torch.tensor(batch.masks, dtype=torch.float32, device=device)

    adv = (adv - adv.mean()) / (adv.std(unbiased=False) + 1e-8)

    metrics = {"policy_loss": 0.0, "value_loss": 0.0, "entropy": 0.0, "approx_kl": 0.0}
    n_updates = 0

    for _ in range(config.PPO_EPOCHS):
        log_probs, entropy, values = model.evaluate_actions(obs, actions, action_mask=masks)
        ratio = torch.exp(log_probs - old_log_probs)
        surr1 = ratio * adv
        surr2 = torch.clamp(ratio, 1.0 - config.CLIP_EPSILON, 1.0 + config.CLIP_EPSILON) * adv
        policy_loss = -torch.min(surr1, surr2).mean()

        value_pred_clipped = old_values + torch.clamp(
            values - old_values, -config.CLIP_EPSILON, config.CLIP_EPSILON
        )
        value_loss = 0.5 * torch.max(
            (values - ret).pow(2),
            (value_pred_clipped - ret).pow(2),
        ).mean()

        loss = policy_loss + config.VALUE_COEFF * value_loss + config.ENT_COEFF * (-entropy.mean())
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        nn.utils.clip_grad_norm_(model.parameters(), config.MAX_GRAD_NORM)
        optimizer.step()

        approx_kl = (old_log_probs - log_probs).mean().abs().item()
        metrics["policy_loss"] += float(policy_loss.item())
        metrics["value_loss"] += float(value_loss.item())
        metrics["entropy"] += float(entropy.mean().item())
        metrics["approx_kl"] += approx_kl
        n_updates += 1
        if approx_kl > config.TARGET_KL:
            break

    if n_updates:
        for k in metrics:
            metrics[k] /= n_updates
    return metrics

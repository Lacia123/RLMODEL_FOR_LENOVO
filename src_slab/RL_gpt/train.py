"""RL_GPT 过拟合训练入口。

训练目标不是泛化，而是先把这 3 个样本页面学到可稳定复现。
因此这里优先选择：
- 单环境、全样本轮训
- 简单 PPO
- 每个 epoch 导出可读 PSUIP，便于人工检查
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import torch
from torch import nn

from .env import SlabLayoutPlanningEnv
from .model import PlannerActorCritic
from .renderer import render_page_psuip


def _tensor(data: list[list[float]] | list[float], *, device: torch.device) -> torch.Tensor:
    return torch.tensor(data, dtype=torch.float32, device=device)


def collect_rollout(
    env: SlabLayoutPlanningEnv,
    model: PlannerActorCritic,
    device: torch.device,
    *,
    deterministic: bool = False,
) -> dict[str, Any]:
    """按页面逐个采样 rollout。

    当前实现不是并行环境，而是固定把所有样本各跑一遍，
    这样训练日志和页面导出会更稳定、更容易对齐到具体 page_id。
    """
    trajectories: dict[str, list] = {
        "obs": [],
        "masks": [],
        "actions": [],
        "log_probs": [],
        "values": [],
        "rewards": [],
        "dones": [],
        "page_ids": [],
    }
    episode_summaries: list[dict[str, Any]] = []

    for page_id in env.sample_ids():
        obs, info = env.reset(page_id)
        done = False
        episode_reward = 0.0
        step_count = 0
        while not done:
            mask = info["action_mask"]
            obs_tensor = _tensor([obs], device=device)
            mask_tensor = _tensor([mask], device=device)
            action, log_prob, value = model.act(obs_tensor, mask_tensor, deterministic=deterministic)
            next_obs, reward, terminated, truncated, next_info = env.step(int(action.item()))

            trajectories["obs"].append(obs)
            trajectories["masks"].append(mask)
            trajectories["actions"].append(int(action.item()))
            trajectories["log_probs"].append(float(log_prob.item()))
            trajectories["values"].append(float(value.item()))
            trajectories["rewards"].append(float(reward))
            trajectories["dones"].append(float(terminated or truncated))
            trajectories["page_ids"].append(page_id)

            obs = next_obs
            info = next_info
            episode_reward += reward
            step_count += 1
            done = terminated or truncated

        episode_summaries.append(
            {
                "page_id": page_id,
                "reward": episode_reward,
                "steps": step_count,
                "accuracy": info["decision_accuracy"],
            }
        )

    trajectories["episode_summaries"] = episode_summaries
    return trajectories


def assemble_eval_outputs(
    env: SlabLayoutPlanningEnv,
    model: PlannerActorCritic,
    device: torch.device,
) -> list[dict[str, Any]]:
    """用确定性策略跑完整页评估，并导出 PSUIP 文本。"""
    outputs: list[dict[str, Any]] = []
    for page_id in env.sample_ids():
        obs, info = env.reset(page_id)
        done = False
        episode_reward = 0.0
        while not done:
            obs_tensor = _tensor([obs], device=device)
            mask_tensor = _tensor([info["action_mask"]], device=device)
            action, _, _ = model.act(obs_tensor, mask_tensor, deterministic=True)
            obs, reward, terminated, truncated, info = env.step(int(action.item()))
            episode_reward += reward
            done = terminated or truncated

        plan = env.export_plan()
        sample = env.state.sample if env.state is not None else None
        if sample is None or plan["page_template"] is None:
            raise RuntimeError("评估结束后无法导出页面计划")
        psuip_text = render_page_psuip(sample, plan["page_template"], plan["decisions"])
        outputs.append(
            {
                "page_id": page_id,
                "reward": episode_reward,
                "accuracy": info["decision_accuracy"],
                "page_template": plan["page_template"],
                "decisions": plan["decisions"],
                "psuip": psuip_text,
            }
        )
    return outputs


def compute_returns_advantages(
    rewards: list[float],
    values: list[float],
    dones: list[float],
    *,
    gamma: float,
    gae_lambda: float,
) -> tuple[list[float], list[float]]:
    """标准 GAE 计算。"""
    advantages = [0.0] * len(rewards)
    returns = [0.0] * len(rewards)
    gae = 0.0
    next_value = 0.0

    for idx in reversed(range(len(rewards))):
        non_terminal = 1.0 - dones[idx]
        delta = rewards[idx] + gamma * next_value * non_terminal - values[idx]
        gae = delta + gamma * gae_lambda * non_terminal * gae
        advantages[idx] = gae
        returns[idx] = gae + values[idx]
        next_value = values[idx]
    return returns, advantages


def ppo_update(
    model: PlannerActorCritic,
    optimizer: torch.optim.Optimizer,
    batch: dict[str, Any],
    device: torch.device,
    *,
    clip_ratio: float,
    value_coef: float,
    entropy_coef: float,
    train_epochs: int,
) -> dict[str, float]:
    """对一整批 rollout 做 PPO 更新。"""
    obs = _tensor(batch["obs"], device=device)
    masks = _tensor(batch["masks"], device=device)
    actions = torch.tensor(batch["actions"], dtype=torch.long, device=device)
    old_log_probs = torch.tensor(batch["log_probs"], dtype=torch.float32, device=device)
    returns = torch.tensor(batch["returns"], dtype=torch.float32, device=device)
    advantages = torch.tensor(batch["advantages"], dtype=torch.float32, device=device)
    advantages = (advantages - advantages.mean()) / (advantages.std(unbiased=False) + 1e-8)

    stats = {"policy_loss": 0.0, "value_loss": 0.0, "entropy": 0.0}
    for _ in range(train_epochs):
        log_prob, entropy, value = model.evaluate_actions(obs, masks, actions)
        ratio = torch.exp(log_prob - old_log_probs)
        unclipped = ratio * advantages
        clipped = torch.clamp(ratio, 1.0 - clip_ratio, 1.0 + clip_ratio) * advantages
        policy_loss = -torch.min(unclipped, clipped).mean()
        value_loss = nn.functional.mse_loss(value, returns)
        entropy_bonus = entropy.mean()

        loss = policy_loss + value_coef * value_loss - entropy_coef * entropy_bonus
        optimizer.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
        optimizer.step()

        stats["policy_loss"] += float(policy_loss.item())
        stats["value_loss"] += float(value_loss.item())
        stats["entropy"] += float(entropy_bonus.item())

    for key in stats:
        stats[key] /= train_epochs
    return stats


def evaluate(env: SlabLayoutPlanningEnv, model: PlannerActorCritic, device: torch.device) -> dict[str, Any]:
    """评估当前策略，并返回汇总指标与页面级 PSUIP 结果。"""
    assembled = assemble_eval_outputs(env, model, device)
    mean_reward = sum(item["reward"] for item in assembled) / len(assembled)
    mean_accuracy = sum(item["accuracy"] for item in assembled) / len(assembled)
    return {
        "mean_reward": mean_reward,
        "mean_accuracy": mean_accuracy,
        "episodes": [
            {
                "page_id": item["page_id"],
                "reward": item["reward"],
                "accuracy": item["accuracy"],
            }
            for item in assembled
        ],
        "assembled": assembled,
    }


def train(args: argparse.Namespace) -> None:
    """训练主循环。

    每个 epoch 都会额外做两件事：
    1. 评估所有样本的确定性输出
    2. 把当轮 PSUIP 落到 `epoch_outputs/epoch_xxx`

    这样即使 reward 还不高，也能从页面文本上直接看出模型学偏到了哪里。
    """
    device = torch.device("cuda" if torch.cuda.is_available() and not args.cpu else "cpu")
    env = SlabLayoutPlanningEnv(args.expect_dir, seed=args.seed)
    model = PlannerActorCritic(env.obs_dim, env.action_dim, hidden_dim=args.hidden_dim).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=args.lr)

    save_dir = Path(args.output_dir)
    save_dir.mkdir(parents=True, exist_ok=True)
    history: list[dict[str, Any]] = []
    best_accuracy = -1.0
    epoch_output_dir = save_dir / "epoch_outputs"
    epoch_output_dir.mkdir(parents=True, exist_ok=True)

    for epoch in range(1, args.epochs + 1):
        # 先收集一整轮真实 rollout，再统一做 PPO 更新。
        rollout = collect_rollout(env, model, device, deterministic=False)
        returns, advantages = compute_returns_advantages(
            rollout["rewards"],
            rollout["values"],
            rollout["dones"],
            gamma=args.gamma,
            gae_lambda=args.gae_lambda,
        )
        rollout["returns"] = returns
        rollout["advantages"] = advantages

        train_stats = ppo_update(
            model,
            optimizer,
            rollout,
            device,
            clip_ratio=args.clip_ratio,
            value_coef=args.value_coef,
            entropy_coef=args.entropy_coef,
            train_epochs=args.train_epochs,
        )
        eval_stats = evaluate(env, model, device)

        record = {
            "epoch": epoch,
            "train_policy_loss": train_stats["policy_loss"],
            "train_value_loss": train_stats["value_loss"],
            "train_entropy": train_stats["entropy"],
            "eval_mean_reward": eval_stats["mean_reward"],
            "eval_mean_accuracy": eval_stats["mean_accuracy"],
            "episodes": eval_stats["episodes"],
        }
        history.append(record)
        print(
            f"[epoch {epoch:03d}] "
            f"reward={record['eval_mean_reward']:.3f} "
            f"acc={record['eval_mean_accuracy']:.3f} "
            f"policy_loss={record['train_policy_loss']:.4f} "
            f"value_loss={record['train_value_loss']:.4f}"
        )

        current_epoch_dir = epoch_output_dir / f"epoch_{epoch:03d}"
        current_epoch_dir.mkdir(parents=True, exist_ok=True)
        # 为了便于逐轮回看，这里按 epoch 单独落盘，而不是覆盖同名文件。
        for item in eval_stats["assembled"]:
            (current_epoch_dir / f"{item['page_id']}.psuip.md").write_text(
                item["psuip"],
                encoding="utf-8",
            )

        last_output = eval_stats["assembled"][-1]
        print(f"[epoch {epoch:03d}] last_page={last_output['page_id']} template={last_output['page_template']}")
        print(last_output["psuip"])

        last_path = save_dir / "planner_last.pt"
        torch.save(
            {
                "model_state_dict": model.state_dict(),
                "obs_dim": env.obs_dim,
                "action_dim": env.action_dim,
                "history": history,
            },
            last_path,
        )

        if record["eval_mean_accuracy"] > best_accuracy:
            best_accuracy = record["eval_mean_accuracy"]
            torch.save(
                {
                    "model_state_dict": model.state_dict(),
                    "obs_dim": env.obs_dim,
                    "action_dim": env.action_dim,
                    "history": history,
                },
                save_dir / "planner_best.pt",
            )

        (save_dir / "train_history.json").write_text(
            json.dumps(history, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="RL_GPT 过拟合训练")
    parser.add_argument("--expect-dir", default=str(Path(__file__).resolve().parents[1] / "expect"))
    parser.add_argument("--output-dir", default=str(Path(__file__).resolve().parent / "checkpoints"))
    parser.add_argument("--epochs", type=int, default=200)
    parser.add_argument("--train-epochs", type=int, default=8)
    parser.add_argument("--hidden-dim", type=int, default=256)
    parser.add_argument("--lr", type=float, default=3e-4)
    parser.add_argument("--gamma", type=float, default=0.99)
    parser.add_argument("--gae-lambda", type=float, default=0.95)
    parser.add_argument("--clip-ratio", type=float, default=0.2)
    parser.add_argument("--value-coef", type=float, default=0.5)
    parser.add_argument("--entropy-coef", type=float, default=0.01)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--cpu", action="store_true")
    return parser


if __name__ == "__main__":
    train(build_arg_parser().parse_args())

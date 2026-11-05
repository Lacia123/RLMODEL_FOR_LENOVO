"""Actor-Critic：obs → mode 策略（支持 action_mask）。"""

from __future__ import annotations

import torch
import torch.nn as nn
from torch.distributions import Categorical

from .features import OBS_DIM
from .modes import ACTION_DIM


class ResidualMLPBlock(nn.Module):
    """带残差的 MLP 块（LayerNorm → Linear → GELU → Linear）。"""

    def __init__(self, dim: int, hidden_dim: int, dropout: float = 0.1) -> None:
        """构建残差 MLP。"""
        super().__init__()
        self.norm = nn.LayerNorm(dim)
        self.net = nn.Sequential(
            nn.Linear(dim, hidden_dim),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim, dim),
            nn.Dropout(dropout),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """残差前向：x + MLP(norm(x))。"""
        return x + self.net(self.norm(x))


class ModeSelectActorCritic(nn.Module):
    """Actor-Critic：obs → mode logits + value，支持 action_mask。"""

    def __init__(
        self,
        obs_dim: int = OBS_DIM,
        action_dim: int = ACTION_DIM,
        hidden_dim: int = 256,
        n_blocks: int = 2,
        dropout: float = 0.1,
    ) -> None:
        """构建 stem + 残差块 + policy/value 头。"""
        super().__init__()
        self.obs_dim = obs_dim
        self.action_dim = action_dim
        self.stem = nn.Sequential(
            nn.Linear(obs_dim, hidden_dim),
            nn.LayerNorm(hidden_dim),
            nn.GELU(),
            nn.Dropout(dropout),
        )
        self.blocks = nn.ModuleList(
            [ResidualMLPBlock(hidden_dim, hidden_dim * 2, dropout) for _ in range(n_blocks)]
        )
        self.policy_head = nn.Linear(hidden_dim, action_dim)
        self.value_head = nn.Linear(hidden_dim, 1)
        self._init_weights()

    def _init_weights(self) -> None:
        """正交初始化；policy 头用小 gain。"""
        for m in self.modules():
            if isinstance(m, nn.Linear):
                gain = 0.01 if m is self.policy_head else 1.0
                nn.init.orthogonal_(m.weight, gain=gain)
                nn.init.zeros_(m.bias)

    def encode(self, obs: torch.Tensor) -> torch.Tensor:
        """编码观测为隐向量。"""
        x = self.stem(obs)
        for block in self.blocks:
            x = block(x)
        return x

    def forward(
        self,
        obs: torch.Tensor,
        action_mask: torch.Tensor | None = None,
    ) -> tuple[torch.Tensor, torch.Tensor]:
        """返回 (masked_logits, value)。"""
        h = self.encode(obs)
        logits = self.policy_head(h)
        if action_mask is not None:
            # mask: 1=合法；非法置为大负数
            logits = logits.masked_fill(action_mask <= 0, -1e9)
        value = self.value_head(h).squeeze(-1)
        return logits, value

    def act(
        self,
        obs: torch.Tensor,
        *,
        action_mask: torch.Tensor | None = None,
        deterministic: bool = False,
    ) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        """采样或贪心选动作，返回 (action, log_prob, value)。"""
        logits, value = self.forward(obs, action_mask=action_mask)
        dist = Categorical(logits=logits)
        if deterministic:
            action = torch.argmax(logits, dim=-1)
        else:
            action = dist.sample()
        log_prob = dist.log_prob(action)
        return action, log_prob, value

    def evaluate_actions(
        self,
        obs: torch.Tensor,
        actions: torch.Tensor,
        action_mask: torch.Tensor | None = None,
    ) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        """PPO 评估：给定动作的 log_prob、entropy、value。"""
        logits, value = self.forward(obs, action_mask=action_mask)
        dist = Categorical(logits=logits)
        return dist.log_prob(actions), dist.entropy(), value

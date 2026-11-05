"""ModeSelectEnv：文档级 episode，每步选 mode → 规则填槽 → 校验 → 奖励。"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

# 确保仓库根在 path 上
_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from rl_train_legacy.tools.md_cut import markdowncut

from .features import OBS_DIM, build_observation
from .fill import rule_fill
from .modes import (
    ACTION_DIM,
    action_mask,
    id_to_mode,
    is_valid_mode,
    mode_to_id,
    rule_select_mode,
)
from .render_psuip import render_fill_snippet
from .reward import compute_reward
from .signals import extract_block_signals
from .validate import validate_fill_result


class ModeSelectEnv:
    """文档级 RL 环境：每步对当前块选 mode → 规则填槽 → 校验 → 奖励。"""

    def __init__(self) -> None:
        """初始化空 episode 状态。"""
        self.blocks: list[list[dict[str, Any]]] = []
        self.gold_modes: list[str | None] = []
        self.block_index: int = 0
        self.history: list[str] = []
        self.fills: list[Any] = []
        self._episode_rewards: list[float] = []

    @property
    def action_dim(self) -> int:
        """动作空间维度（mode 数）。"""
        return ACTION_DIM

    @property
    def obs_dim(self) -> int:
        """观测向量维度。"""
        return OBS_DIM

    @property
    def n_blocks(self) -> int:
        """当前文档分块数。"""
        return len(self.blocks)

    def reset(
        self,
        markdown_text: str,
        *,
        gold_modes: list[str | None] | None = None,
        use_separator: bool = True,
    ) -> list[float]:
        """用 Markdown 开新 episode，返回首块观测。"""
        self.blocks = markdowncut(markdown_text, use_separator=use_separator)
        if not self.blocks:
            self.blocks = [[]]
        if gold_modes is None:
            self.gold_modes = [None] * len(self.blocks)
        else:
            for g in gold_modes:
                if g is not None and not is_valid_mode(g):
                    raise ValueError(f"非法 gold mode: {g!r}")
            self.gold_modes = list(gold_modes) + [None] * (
                len(self.blocks) - len(gold_modes)
            )
        self.block_index = 0
        self.history = []
        self.fills = []
        self._episode_rewards = []
        return self._obs()

    def current_mask(self) -> list[float]:
        """当前块的 action_mask。"""
        elements = self.blocks[self.block_index]
        return action_mask(extract_block_signals(elements))

    def step(self, action_id: int) -> tuple[list[float] | None, float, bool, dict[str, Any]]:
        """执行一步：选 mode → 填槽 → 校验 → 奖励；返回 (next_obs|None, reward, done, info)。"""
        if self.block_index >= len(self.blocks):
            raise RuntimeError("episode 已结束")
        mode = id_to_mode(int(action_id))
        elements = self.blocks[self.block_index]
        signals = extract_block_signals(elements)
        mask = action_mask(signals)
        if mask[int(action_id)] <= 0:
            # 非法动作：强制 fallback 并重罚
            mode = "fallback_column"

        fill = rule_fill(mode, elements)
        report = validate_fill_result(fill, elements)
        gold = self.gold_modes[self.block_index]
        history_before = list(self.history)
        history_after = history_before + [mode]
        done = self.block_index + 1 >= len(self.blocks)

        reward, reward_info = compute_reward(
            mode,
            signals=signals,
            fill=fill,
            report=report,
            gold_mode=gold,
            history_before=history_before,
            block_index=self.block_index,
            n_blocks=len(self.blocks),
            page_done=done,
            history_after=history_after,
        )
        if mask[int(action_id)] <= 0 and id_to_mode(int(action_id)) != "fallback_column":
            reward -= 0.5
            reward_info["masked_illegal"] = True

        self.history = history_after
        self.fills.append(fill)
        self._episode_rewards.append(reward)
        self.block_index += 1

        snippet = render_fill_snippet(fill)
        info: dict[str, Any] = {
            "mode": mode,
            "card": fill.card,
            "layout_mode": fill.layout_mode,
            "slots": [s.name for s in fill.slots],
            "psuip_snippet": snippet,
            "block_index": self.block_index - 1,
            "n_blocks": len(self.blocks),
            "history": list(self.history),
            "mask": mask,
            **reward_info,
        }
        if done:
            info["episode_modes"] = list(self.history)
            info["episode_reward"] = float(sum(self._episode_rewards))
            return None, float(reward), True, info
        return self._obs(), float(reward), False, info

    def rule_action(self) -> int:
        """规则基线：按信号选 mode 并返回动作 id（非法则 fallback）。"""
        elements = self.blocks[self.block_index]
        signals = extract_block_signals(elements)
        mode = rule_select_mode(signals)
        mask = action_mask(signals)
        if mask[mode_to_id(mode)] <= 0:
            mode = "fallback_column"
        return mode_to_id(mode)

    def _obs(self) -> list[float]:
        """构造当前块观测。"""
        return build_observation(
            self.blocks[self.block_index],
            history=self.history,
            block_index=self.block_index,
            n_blocks=len(self.blocks),
        )


def make_env() -> ModeSelectEnv:
    """工厂：创建 ModeSelectEnv。"""
    return ModeSelectEnv()

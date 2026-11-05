"""
Stage A 环境：对文档的每个布局块选择一个 Slab card。

状态含「已选 card 历史」，动作会改变下一步观测；
奖励含局部适配 + 逐步搭配 + 整页终局质量。
"""

from __future__ import annotations

from typing import Any

from src_slab.tools.md_cut import markdowncut

from .cards import ACTION_DIM, card_to_id, id_to_card, is_valid_card
from .features import OBS_DIM, build_observation
from .reward import compute_reward, rule_select_card
from .signals import extract_block_signals


class CardSelectEnv:
    """
    文档级 episode：每一步对应一个 ``---`` 分出的布局块。

    - observation: 块结构 + 页面搭配上下文（见 features.OBS_DIM）
    - action: [0, ACTION_DIM) → CARD_TYPES
    - transition: history <- history + [card]，故 s' 依赖 a
    """

    def __init__(self) -> None:
        self.blocks: list[list[dict[str, Any]]] = []
        self.gold_cards: list[str | None] = []
        self.block_index: int = 0
        self.history: list[str] = []
        self._episode_rewards: list[float] = []

    @property
    def action_dim(self) -> int:
        return ACTION_DIM

    @property
    def obs_dim(self) -> int:
        return OBS_DIM

    @property
    def n_blocks(self) -> int:
        return len(self.blocks)

    def reset(
        self,
        markdown_text: str,
        *,
        gold_cards: list[str | None] | None = None,
        use_separator: bool = True,
    ) -> list[float]:
        self.blocks = markdowncut(markdown_text, use_separator=use_separator)
        if not self.blocks:
            self.blocks = [[]]

        if gold_cards is None:
            self.gold_cards = [None] * len(self.blocks)
        else:
            if len(gold_cards) > len(self.blocks):
                raise ValueError(
                    f"gold_cards 长度 {len(gold_cards)} 超过块数 {len(self.blocks)}"
                )
            for g in gold_cards:
                if g is not None and not is_valid_card(g):
                    raise ValueError(f"非法 gold card: {g!r}")
            self.gold_cards = list(gold_cards) + [None] * (len(self.blocks) - len(gold_cards))

        self.block_index = 0
        self.history = []
        self._episode_rewards = []
        return self._obs()

    def step(self, action_id: int) -> tuple[list[float] | None, float, bool, dict[str, Any]]:
        if not self.blocks:
            raise RuntimeError("环境未 reset")
        if self.block_index >= len(self.blocks):
            raise RuntimeError("episode 已结束，请先 reset")

        card = id_to_card(int(action_id))
        elements = self.blocks[self.block_index]
        signals = extract_block_signals(elements)
        gold = self.gold_cards[self.block_index]

        history_before = list(self.history)
        history_after = history_before + [card]
        done = self.block_index + 1 >= len(self.blocks)

        reward, reward_info = compute_reward(
            card,
            signals=signals,
            gold_card=gold,
            history_before=history_before,
            block_index=self.block_index,
            n_blocks=len(self.blocks),
            page_done=done,
            history_after=history_after,
        )

        # 转移：写入历史（下一步 state 依赖本次动作）
        self.history = history_after
        self._episode_rewards.append(reward)
        self.block_index += 1

        info: dict[str, Any] = {
            "card": card,
            "block_index": self.block_index - 1,
            "n_blocks": len(self.blocks),
            "n_elements": signals.n_elements,
            "type_seq": [str(e.get("type", "")) for e in elements],
            "history": list(self.history),
            **reward_info,
        }

        if done:
            info["episode_cards"] = list(self.history)
            info["episode_reward"] = float(sum(self._episode_rewards))
            return None, float(reward), True, info

        return self._obs(), float(reward), False, info

    def evaluate_block(
        self,
        elements: list[dict[str, Any]],
        action_id: int,
        *,
        gold_card: str | None = None,
        history_before: list[str] | None = None,
        block_index: int = 0,
        n_blocks: int = 1,
        page_done: bool = False,
    ) -> tuple[float, dict[str, Any]]:
        """单块离线评估（可传入假想历史以评估搭配）。"""
        card = id_to_card(int(action_id))
        if gold_card is not None and not is_valid_card(gold_card):
            raise ValueError(f"非法 gold card: {gold_card!r}")
        hist_before = history_before or []
        reward, info = compute_reward(
            card,
            elements,
            gold_card=gold_card,
            history_before=hist_before,
            block_index=block_index,
            n_blocks=n_blocks,
            page_done=page_done,
            history_after=hist_before + [card],
        )
        info.update(
            {
                "card": card,
                "n_elements": len(elements),
                "type_seq": [str(e.get("type", "")) for e in elements],
            }
        )
        return float(reward), info

    def rule_action(self) -> int:
        """当前块的规则基线（含页面搭配）。"""
        elements = self.blocks[self.block_index]
        card = rule_select_card(
            elements,
            history=self.history,
            block_index=self.block_index,
            n_blocks=len(self.blocks),
        )
        return card_to_id(card)

    def _obs(self) -> list[float]:
        return build_observation(
            self.blocks[self.block_index],
            history=self.history,
            block_index=self.block_index,
            n_blocks=len(self.blocks),
        )


def make_env() -> CardSelectEnv:
    return CardSelectEnv()


__all__ = ["CardSelectEnv", "make_env"]

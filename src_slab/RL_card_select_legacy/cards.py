"""
Stage A 动作空间：Slab 组件清单（与 rl_core.env.CARD_ACTION_LABELS 对齐）。

旧卡精简保留 + 全部新卡，规避与新卡适用面重合。
"""

from __future__ import annotations

from typing import Final

# 顺序即 action_id；勿随意重排（会影响已训练策略）。
CARD_TYPES: Final[tuple[str, ...]] = (
    "summaryCard",
    "pairedImageTextCard",
    "heroCard",
    "textCard",
    "commonStyleServiceListDesc",
    "[table:commonStyle]",
    "showcaseCard",
    "mistakesCard",
    "targetStatCard",
)

ACTION_DIM: Final[int] = len(CARD_TYPES)
CARD_TO_ID: Final[dict[str, int]] = {name: i for i, name in enumerate(CARD_TYPES)}
ID_TO_CARD: Final[dict[int, str]] = {i: name for i, name in enumerate(CARD_TYPES)}


def card_to_id(card: str) -> int:
    try:
        return CARD_TO_ID[card]
    except KeyError as exc:
        raise KeyError(f"未知 card: {card!r}；合法集合见 CARD_TYPES") from exc


def id_to_card(action_id: int) -> str:
    try:
        return ID_TO_CARD[action_id]
    except KeyError as exc:
        raise KeyError(f"非法 action_id={action_id}；合法范围 [0, {ACTION_DIM})") from exc


def is_valid_card(card: str) -> bool:
    return card in CARD_TO_ID

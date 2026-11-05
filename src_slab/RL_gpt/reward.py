"""奖励设计。

这里把奖励拆成两层：
- phase 级即时奖励：当前 token 与 gold 的对齐程度
- 页面终局 bonus：整页动作链整体命中率

partial reward 仍然存在，但不再把“家族规则”写死在函数分支里，
而是显式依赖 `spec.py` 里定义的模板/槽位/card 分组。
"""

from __future__ import annotations

from dataclasses import dataclass

from .spec import (
    CARD_GROUPS,
    PAGE_TEMPLATE_GROUPS,
    PHASE_CARD,
    PHASE_FILL,
    PHASE_MODE,
    PHASE_PAGE,
    PHASE_PLACE,
    PLACE_SLOT_GROUPS,
)


@dataclass(frozen=True, slots=True)
class RewardBreakdown:
    reward: float
    matched: bool
    reason: str


EXACT_REWARDS = {
    PHASE_PAGE: 3.0,
    PHASE_PLACE: 2.0,
    PHASE_CARD: 2.5,
    PHASE_MODE: 1.5,
    PHASE_FILL: 1.5,
}

MISMATCH_REWARDS = {
    PHASE_PAGE: -1.5,
    PHASE_PLACE: -1.0,
    PHASE_CARD: -1.2,
    PHASE_MODE: -0.8,
    PHASE_FILL: -0.8,
}

PARTIAL_REWARDS = {
    PHASE_PAGE: 0.25,
    PHASE_PLACE: 0.20,
    PHASE_CARD: 0.40,
    PHASE_MODE: 0.15,
    PHASE_FILL: 0.15,
}


def _same_group(mapping: dict[str, str], predicted: str, gold: str) -> bool:
    return mapping.get(predicted) is not None and mapping.get(predicted) == mapping.get(gold)


def phase_reward(phase_id: int, predicted: str, gold: str) -> RewardBreakdown:
    if predicted == gold:
        return RewardBreakdown(
            reward=EXACT_REWARDS[phase_id],
            matched=True,
            reason="exact",
        )

    if phase_id == PHASE_PAGE:
        if _same_group(PAGE_TEMPLATE_GROUPS, predicted, gold):
            return RewardBreakdown(PARTIAL_REWARDS[PHASE_PAGE], False, "page_group")
        return RewardBreakdown(MISMATCH_REWARDS[PHASE_PAGE], False, "page_mismatch")

    if phase_id == PHASE_PLACE:
        if _same_group(PLACE_SLOT_GROUPS, predicted, gold):
            return RewardBreakdown(PARTIAL_REWARDS[PHASE_PLACE], False, "place_group")
        return RewardBreakdown(MISMATCH_REWARDS[PHASE_PLACE], False, "place_mismatch")

    if phase_id == PHASE_CARD:
        if _same_group(CARD_GROUPS, predicted, gold):
            return RewardBreakdown(PARTIAL_REWARDS[PHASE_CARD], False, "card_group")
        return RewardBreakdown(MISMATCH_REWARDS[PHASE_CARD], False, "card_mismatch")

    if phase_id == PHASE_MODE:
        pred_card = predicted.split(":", 1)[0]
        gold_card = gold.split(":", 1)[0]
        if pred_card == gold_card:
            return RewardBreakdown(PARTIAL_REWARDS[PHASE_MODE], False, "mode_same_card")
        return RewardBreakdown(MISMATCH_REWARDS[PHASE_MODE], False, "mode_mismatch")

    if phase_id == PHASE_FILL:
        pred_card = predicted.split(":", 1)[0]
        gold_card = gold.split(":", 1)[0]
        if pred_card == gold_card:
            return RewardBreakdown(PARTIAL_REWARDS[PHASE_FILL], False, "fill_same_card")
        return RewardBreakdown(MISMATCH_REWARDS[PHASE_FILL], False, "fill_mismatch")

    return RewardBreakdown(-1.0, False, "unknown")


def terminal_bonus(exact_match_count: int, total_decisions: int) -> float:
    if total_decisions <= 0:
        return 0.0
    accuracy = exact_match_count / total_decisions
    if accuracy >= 0.999:
        return 6.0
    if accuracy >= 0.90:
        return 3.0
    if accuracy >= 0.75:
        return 1.5
    return 0.0

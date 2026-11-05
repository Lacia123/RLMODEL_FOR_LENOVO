"""
Stage A 奖励 = 局部适配 + 逐步搭配 + 整页终局质量。

设计原则：
- 局部适配：这块内容像不像该组件（一类结构→一类卡）；
- 搭配：与已选序列是否协调（动作依赖的逐步分）；
- 整页：多样性 / 角色覆盖 / 节奏（episode 终局分）。
"""

from __future__ import annotations

from typing import Any

from .cards import CARD_TYPES, card_to_id
from .composition import (
    HEAVY_CARDS,
    LIGHT_CARDS,
    composition_adjusted_scores,
    page_composition_score,
    step_composition_score,
)
from .signals import BlockSignals, extract_block_signals

# 局部 / 搭配 / 整页 权重（可在训练时按观感调）
W_LOCAL: float = 1.0
W_STEP_COMP: float = 0.8
W_PAGE_COMP: float = 1.2


def score_cards(signals: BlockSignals) -> dict[str, float]:
    """为每个 card 打局部结构亲和分。"""
    scores = {name: 0.0 for name in CARD_TYPES}

    if signals.has_table_like:
        scores["[table:commonStyle]"] += 4.0
        scores["textCard"] -= 1.0
        scores["targetStatCard"] -= 1.0

    if signals.n_image >= 1:
        scores["summaryCard"] += 2.0
        scores["heroCard"] += 1.2
        scores["showcaseCard"] += 0.8
        scores["pairedImageTextCard"] += 0.5
    if signals.n_image >= 2:
        scores["pairedImageTextCard"] += 2.5
        scores["showcaseCard"] += 1.2
        scores["heroCard"] += 0.5
    if signals.has_clickable_image:
        scores["summaryCard"] += 1.0
        scores["showcaseCard"] += 0.5
        scores["heroCard"] += 0.5
    if signals.n_film > 0:
        scores["summaryCard"] += 0.8
        scores["commonStyleServiceListDesc"] += 0.6
        scores["showcaseCard"] += 1.0

    if signals.n_button == 1:
        scores["textCard"] += 1.0
        scores["summaryCard"] += 1.0
        scores["heroCard"] += 0.8
        scores["showcaseCard"] += 0.5
        scores["targetStatCard"] += 0.8
    if signals.n_button >= 2:
        scores["summaryCard"] += 2.5
        scores["heroCard"] += 1.0
        scores["textCard"] += 1.0

    if signals.has_price or signals.has_rating or signals.has_location:
        scores["summaryCard"] += 1.5
        scores["heroCard"] += 0.5
        scores["textCard"] += 0.8

    if signals.has_long_text:
        scores["textCard"] += 2.0
        scores["summaryCard"] += 1.0
    if signals.n_text >= 1 and signals.n_heading >= 1 and not signals.has_media:
        scores["textCard"] += 1.5
        scores["summaryCard"] += 1.0

    if signals.is_title_only:
        scores["textCard"] += 2.5
        scores["summaryCard"] += 0.5
    if (
        signals.n_heading >= 1
        and signals.n_elements <= 3
        and not signals.has_media
        and not signals.has_long_text
    ):
        scores["textCard"] += 1.2

    if signals.n_list > 0 or (signals.n_icon > 0 and signals.n_heading + signals.n_text >= 1):
        scores["commonStyleServiceListDesc"] += 1.5
        scores["showcaseCard"] += 1.0
        scores["mistakesCard"] += 0.8
    if signals.n_icon > 0 and signals.n_text > 0:
        scores["commonStyleServiceListDesc"] += 0.8
        scores["showcaseCard"] += 0.6

    if signals.n_short_phrase >= 2 and signals.n_heading >= 1 and not signals.has_media:
        scores["targetStatCard"] += 1.2
        scores["mistakesCard"] += 0.8
    if signals.n_math > 0 and signals.n_heading >= 1 and signals.n_elements <= 5:
        scores["targetStatCard"] += 1.5

    if signals.is_tiny and signals.n_button == 0 and not signals.has_media:
        scores["textCard"] += 1.5
    if signals.n_button == 1 and signals.n_elements <= 2 and not signals.has_media:
        scores["textCard"] += 1.5

    if signals.n_image == 1 and signals.n_short_phrase >= 2 and not signals.has_table_like:
        scores["summaryCard"] += 1.5
    if signals.n_code > 0 or signals.n_math > 0:
        scores["summaryCard"] += 0.3
        scores["textCard"] += 0.5

    if signals.n_elements == 0:
        for name in HEAVY_CARDS:
            scores[name] -= 3.0
        scores["textCard"] += 0.5

    return scores


def rule_select_card(
    elements: list[dict[str, Any]] | None = None,
    *,
    signals: BlockSignals | None = None,
    history: list[str] | None = None,
    block_index: int = 0,
    n_blocks: int = 1,
) -> str:
    """规则基线：局部亲和 + 页面搭配。"""
    sig = signals if signals is not None else extract_block_signals(elements or [])
    local = score_cards(sig)
    combined = composition_adjusted_scores(
        local,
        history or [],
        block_index=block_index,
        n_blocks=n_blocks,
    )
    return max(CARD_TYPES, key=lambda name: (combined[name], -card_to_id(name)))


def _structure_penalty(card: str, signals: BlockSignals) -> float:
    penalty = 0.0
    if signals.has_table_like and card in LIGHT_CARDS:
        penalty -= 0.5
    if signals.n_elements == 0 and card in HEAVY_CARDS:
        penalty -= 0.2
    if signals.is_tiny and card in HEAVY_CARDS:
        penalty -= 0.2
    if signals.has_media and card in {"textCard"}:
        penalty -= 0.2
    if signals.n_button >= 3 and card in LIGHT_CARDS:
        penalty -= 0.3
    return penalty


def _local_reward(
    card: str,
    signals: BlockSignals,
    *,
    gold_card: str | None,
) -> tuple[float, dict[str, Any]]:
    scores = score_cards(signals)
    rule_card = max(CARD_TYPES, key=lambda name: (scores[name], -card_to_id(name)))
    best_score = scores[rule_card]
    chosen_score = scores.get(card, 0.0)
    penalty = _structure_penalty(card, signals)

    info: dict[str, Any] = {
        "local_rule_card": rule_card,
        "local_rule_score": best_score,
        "local_chosen_score": chosen_score,
        "structure_penalty": penalty,
        "gold_card": gold_card,
    }

    if gold_card is not None:
        hit = card == gold_card
        reward = (1.0 if hit else -1.0) + 0.2 * penalty
        if best_score != 0:
            reward += 0.1 * (chosen_score - best_score) / (abs(best_score) + 1e-6)
        info["local_mode"] = "gold"
        info["local_hit"] = hit
        return float(reward), info

    if best_score == chosen_score:
        reward = 0.5 + penalty
    else:
        gap = (chosen_score - best_score) / (abs(best_score) + abs(chosen_score) + 1e-6)
        reward = max(-0.3, min(0.3, gap)) + penalty
    info["local_mode"] = "rule"
    info["local_hit"] = card == rule_card
    return float(reward), info


def compute_reward(
    card: str,
    elements: list[dict[str, Any]] | None = None,
    *,
    signals: BlockSignals | None = None,
    gold_card: str | None = None,
    history_before: list[str] | None = None,
    block_index: int = 0,
    n_blocks: int = 1,
    page_done: bool = False,
    history_after: list[str] | None = None,
) -> tuple[float, dict[str, Any]]:
    """
    总奖励 = W_LOCAL * 局部 + W_STEP_COMP * 逐步搭配 [+ W_PAGE_COMP * 整页终局]。
    """
    sig = signals if signals is not None else extract_block_signals(elements or [])
    hist_before = history_before or []

    local_r, info = _local_reward(card, sig, gold_card=gold_card)
    step_comp = step_composition_score(
        card,
        hist_before,
        block_index=block_index,
        n_blocks=n_blocks,
    )
    page_comp = 0.0
    if page_done:
        page_comp = page_composition_score(history_after or (hist_before + [card]))

    reward = W_LOCAL * local_r + W_STEP_COMP * step_comp + W_PAGE_COMP * page_comp

    # 给训练日志用的「综合规则卡」
    combined = composition_adjusted_scores(
        score_cards(sig),
        hist_before,
        block_index=block_index,
        n_blocks=n_blocks,
    )
    rule_card = max(CARD_TYPES, key=lambda name: (combined[name], -card_to_id(name)))

    info.update(
        {
            "rule_card": rule_card,
            "step_composition": step_comp,
            "page_composition": page_comp,
            "local_reward": local_r,
            "reward": reward,
            "hit": card == rule_card if gold_card is None else card == gold_card,
            "mode": "page" if page_done else "step",
        }
    )
    return float(reward), info

"""页级 mode 搭配分。"""

from __future__ import annotations

from collections import Counter

from .modes import HEAVY_MODES, STAT_MODES


def step_composition_score(
    mode: str,
    history_before: list[str],
    *,
    block_index: int = 0,
    n_blocks: int = 1,
) -> float:
    """单步搭配分：连续 heavy 扣分、连续 stat 加分、页头/fallback 微调。"""
    score = 0.0
    if history_before and history_before[-1] == mode and mode in HEAVY_MODES:
        score -= 0.25
    if mode in STAT_MODES and history_before and history_before[-1] in STAT_MODES:
        score += 0.15  # 鼓励连续 stat 以便成 row
    if block_index == 0 and mode in {"hero_block", "text_note", "summary_visual"}:
        score += 0.1
    if mode == "fallback_column":
        score -= 0.05
    return float(score)


def page_composition_score(history: list[str]) -> float:
    """整页终局搭配分：多样性、heavy 比例、stat 成组、fallback 占比。"""
    if not history:
        return 0.0
    score = 0.0
    unique_ratio = len(set(history)) / len(history)
    score += 0.3 * unique_ratio
    heavy_ratio = sum(1 for m in history if m in HEAVY_MODES) / len(history)
    if heavy_ratio > 0.75:
        score -= 0.3
    elif 0.2 <= heavy_ratio <= 0.6:
        score += 0.2
    # 连续 stat 成组加分
    run = 0
    best = 0
    for m in history:
        if m in STAT_MODES:
            run += 1
            best = max(best, run)
        else:
            run = 0
    if best >= 2:
        score += 0.25
    counts = Counter(history)
    if counts.get("fallback_column", 0) / len(history) > 0.5:
        score -= 0.2
    return float(max(-1.0, min(1.0, score)))

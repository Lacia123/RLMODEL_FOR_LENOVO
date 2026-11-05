"""
页面级卡片搭配：上下文编码 + 逐步/整页组合分。

目标：避免「每张卡局部都合适，但整页节奏混乱」。
动作会改变 history，从而改变下一步 state —— 形成真转移依赖。
"""

from __future__ import annotations

from collections import Counter
from typing import Final

from .cards import ACTION_DIM, CARD_TO_ID, CARD_TYPES

# 角色族：用于版式节奏，而不是单卡特判
OPENER_CARDS: Final = frozenset({"heroCard", "summaryCard", "textCard"})
MEDIA_CARDS: Final = frozenset(
    {"pairedImageTextCard", "heroCard", "summaryCard", "showcaseCard", "targetStatCard"}
)
ACTION_CARDS: Final = frozenset({"summaryCard", "textCard", "heroCard", "targetStatCard", "showcaseCard"})
TEXT_CARDS: Final = frozenset({"textCard", "summaryCard"})
LIST_CARDS: Final = frozenset(
    {"commonStyleServiceListDesc", "mistakesCard", "showcaseCard"}
)
TABLE_CARDS: Final = frozenset({"[table:commonStyle]"})
LIGHT_CARDS: Final = frozenset({"textCard"})
HEAVY_CARDS: Final = frozenset(
    {
        "pairedImageTextCard",
        "heroCard",
        "summaryCard",
        "[table:commonStyle]",
        "showcaseCard",
        "mistakesCard",
    }
)

# 页面上下文特征维
PAGE_SCALAR_NAMES: Final[tuple[str, ...]] = (
    "progress",
    "remaining",
    "unique_ratio",
    "consecutive_same_norm",
    "last_is_heavy",
    "last_is_light",
    "has_opener",
    "has_media_card",
    "has_action_card",
    "has_table_card",
    "heavy_ratio",
)
PAGE_CTX_DIM: Final[int] = (
    len(PAGE_SCALAR_NAMES) + ACTION_DIM + ACTION_DIM  # scalars + last one-hot + used hist
)


def _role(card: str) -> str:
    if card in OPENER_CARDS:
        return "opener"
    if card in TABLE_CARDS:
        return "table"
    if card in MEDIA_CARDS:
        return "media"
    if card in ACTION_CARDS:
        return "action"
    if card in LIST_CARDS:
        return "list"
    if card in TEXT_CARDS:
        return "text"
    if card in LIGHT_CARDS:
        return "light"
    return "other"


def _consecutive_same(history: list[str]) -> int:
    if not history:
        return 0
    last = history[-1]
    n = 0
    for c in reversed(history):
        if c != last:
            break
        n += 1
    return n


def encode_page_context(
    history: list[str],
    *,
    block_index: int,
    n_blocks: int,
) -> list[float]:
    """把已选卡片序列编码进 state（使 s_{t+1} 依赖 a_t）。"""
    n_blocks = max(int(n_blocks), 1)
    block_index = max(0, min(int(block_index), n_blocks))
    hist_len = len(history)

    progress = block_index / n_blocks
    remaining = (n_blocks - block_index) / n_blocks
    unique_ratio = (len(set(history)) / hist_len) if hist_len else 1.0
    consec = _consecutive_same(history)
    consec_norm = min(consec / max(n_blocks, 1), 1.0)

    last = history[-1] if history else None
    last_is_heavy = float(last in HEAVY_CARDS) if last else 0.0
    last_is_light = float(last in LIGHT_CARDS) if last else 0.0

    counts = Counter(history)
    has_opener = float(any(c in OPENER_CARDS for c in history))
    has_media = float(any(c in MEDIA_CARDS for c in history))
    has_action = float(any(c in ACTION_CARDS for c in history))
    has_table = float(any(c in TABLE_CARDS for c in history))
    heavy_ratio = (
        sum(1 for c in history if c in HEAVY_CARDS) / hist_len if hist_len else 0.0
    )

    scalars = [
        progress,
        remaining,
        unique_ratio,
        consec_norm,
        last_is_heavy,
        last_is_light,
        has_opener,
        has_media,
        has_action,
        has_table,
        heavy_ratio,
    ]

    last_oh = [0.0] * ACTION_DIM
    if last is not None and last in CARD_TO_ID:
        last_oh[CARD_TO_ID[last]] = 1.0

    # 已用次数 / 总块数，反映整页占用
    used = [float(counts.get(name, 0)) / n_blocks for name in CARD_TYPES]
    return scalars + last_oh + used


def step_composition_score(
    card: str,
    history_before: list[str],
    *,
    block_index: int,
    n_blocks: int,
) -> float:
    """
    逐步搭配分：当前选择相对「此前页面」是否协调。

    正分=有助于节奏；负分=重复堆叠/角色错位。
    """
    n_blocks = max(int(n_blocks), 1)
    score = 0.0
    last = history_before[-1] if history_before else None
    counts = Counter(history_before)

    # 连续同卡（尤其重卡）—— 整页最常见的「混乱感」来源之一
    if last is not None and card == last:
        score -= 0.6 if card in HEAVY_CARDS else 0.35
        if _consecutive_same(history_before) >= 2:
            score -= 0.4

    # 同角色连续（媒体接媒体、动作接动作）
    if last is not None and _role(card) == _role(last) and card != last:
        if _role(card) in {"media", "action", "heavy"}:
            score -= 0.25

    # 开场卡应靠前；中后段再上 hero/banner 惩罚
    if card in OPENER_CARDS:
        if block_index == 0:
            score += 0.35
        elif block_index >= max(n_blocks // 2, 1):
            score -= 0.45

    # 同卡在页内出现过多次
    prev = counts.get(card, 0)
    if prev >= 1 and card in HEAVY_CARDS:
        score -= 0.3 * prev
    if prev >= 2:
        score -= 0.2

    # 轻重交替加一点节奏分
    if last in HEAVY_CARDS and card in LIGHT_CARDS | TEXT_CARDS:
        score += 0.15
    if last in LIGHT_CARDS | TEXT_CARDS and card in HEAVY_CARDS:
        score += 0.1

    # 表格不宜连发
    if card in TABLE_CARDS and last in TABLE_CARDS:
        score -= 0.5

    return score


def page_composition_score(history: list[str]) -> float:
    """
    整页终局搭配分：多样性、角色覆盖、节奏、避免单一类型霸屏。
    """
    if not history:
        return 0.0

    n = len(history)
    counts = Counter(history)
    unique_ratio = len(counts) / n
    score = 0.0

    # 多样性
    score += 0.8 * (unique_ratio - 0.5)  # 高于 0.5 奖励，低于惩罚

    # 角色覆盖：有开场 / 有内容体 / 不要全是轻标签
    roles = {_role(c) for c in history}
    if "opener" in roles or history[0] in OPENER_CARDS | TEXT_CARDS:
        score += 0.25
    if roles & {"media", "text", "list", "table", "action"}:
        score += 0.25
    if all(c in LIGHT_CARDS for c in history) and n >= 3:
        score -= 0.6

    # 单一卡型占比过高
    top = max(counts.values()) / n
    if top >= 0.5 and n >= 3:
        score -= 0.7 * (top - 0.5) * 2

    # 连续同卡段长度
    run = 1
    max_run = 1
    for i in range(1, n):
        if history[i] == history[i - 1]:
            run += 1
            max_run = max(max_run, run)
        else:
            run = 1
    if max_run >= 3:
        score -= 0.4 * (max_run - 2)

    # 重卡过密
    heavy_ratio = sum(1 for c in history if c in HEAVY_CARDS) / n
    if heavy_ratio > 0.75:
        score -= 0.5
    elif 0.3 <= heavy_ratio <= 0.7:
        score += 0.2

    # 角色序列变化（相邻角色不同）
    switches = sum(1 for i in range(1, n) if _role(history[i]) != _role(history[i - 1]))
    score += 0.15 * (switches / max(n - 1, 1))

    return float(max(-2.0, min(2.0, score)))


def composition_adjusted_scores(
    local_scores: dict[str, float],
    history_before: list[str],
    *,
    block_index: int,
    n_blocks: int,
    composition_weight: float = 1.0,
) -> dict[str, float]:
    """局部亲和分 + 逐步搭配分，供规则基线使用。"""
    out = dict(local_scores)
    for name in CARD_TYPES:
        out[name] = local_scores.get(name, 0.0) + composition_weight * step_composition_score(
            name,
            history_before,
            block_index=block_index,
            n_blocks=n_blocks,
        )
    return out

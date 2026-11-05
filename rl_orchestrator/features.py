"""块 + 页上下文 → 固定维观测。"""

from __future__ import annotations

from typing import Any, Final

from .modes import ACTION_DIM, HEAVY_MODES, MODE_TO_ID, STAT_MODES
from .signals import BlockSignals, extract_block_signals

ELEMENT_FEATURE_TYPES: Final[tuple[str, ...]] = (
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "paragraph",
    "focus_paragraph",
    "long_p",
    "quote",
    "code",
    "math",
    "icon",
    "ul",
    "ol",
    "image",
    "film",
    "button",
    "table",
    "chart",
    "topology",
)

FEASIBILITY_NAMES: Final[tuple[str, ...]] = (
    "n_elements_norm",
    "has_heading",
    "has_text",
    "has_long_text",
    "has_list",
    "has_image",
    "has_film",
    "has_button",
    "has_table",
    "has_math",
    "has_pure_number",
    "has_allcaps_label",
    "has_metric_phrase",
    "has_percent",
    "has_preview_image",
    "text_len_bucket_norm",
    "can_fill_stat",
    "can_fill_mistakes",
    "can_fill_table",
    "content_risk_long",
)

PAGE_SCALAR_NAMES: Final[tuple[str, ...]] = (
    "progress",
    "remaining",
    "count_stat_in_row_norm",
    "heavy_ratio",
    "unique_ratio",
)

BLOCK_OBS_DIM: Final[int] = len(ELEMENT_FEATURE_TYPES) + len(FEASIBILITY_NAMES)
PAGE_CTX_DIM: Final[int] = len(PAGE_SCALAR_NAMES) + ACTION_DIM  # scalars + last mode one-hot
OBS_DIM: Final[int] = BLOCK_OBS_DIM + PAGE_CTX_DIM
_N_ELEMENTS_CAP: Final[float] = 32.0


def build_block_features(
    elements: list[dict[str, Any]] | None = None,
    *,
    signals: BlockSignals | None = None,
) -> list[float]:
    """块级观测：元素类型直方图 + 可行性标量。"""
    sig = signals if signals is not None else extract_block_signals(elements or [])
    hist = [float(sig.type_counts.get(name, 0)) for name in ELEMENT_FEATURE_TYPES]
    feas = [
        min(sig.n_elements / _N_ELEMENTS_CAP, 1.0),
        float(sig.n_heading > 0),
        float(sig.n_text > 0),
        float(sig.has_long_text),
        float(sig.n_list > 0),
        float(sig.n_image > 0),
        float(sig.n_film > 0),
        float(sig.n_button > 0),
        float(sig.n_table > 0),
        float(sig.n_math > 0),
        float(sig.has_pure_number),
        float(sig.has_allcaps_label),
        float(sig.has_metric_phrase),
        float(sig.has_percent),
        float(sig.has_preview_image),
        float(sig.text_len_bucket) / 2.0,
        float(sig.can_fill_stat),
        float(sig.can_fill_mistakes),
        float(sig.can_fill_table),
        float(sig.content_risk_long),
    ]
    return hist + feas


def encode_page_context(
    history: list[str],
    *,
    block_index: int = 0,
    n_blocks: int = 1,
) -> list[float]:
    """页上下文：进度、连续 stat、heavy 比例、上一 mode one-hot。"""
    n = max(n_blocks, 1)
    progress = float(block_index) / float(n)
    remaining = float(max(n_blocks - block_index - 1, 0)) / float(n)

    # 连续末尾 stat 数
    count_stat = 0
    for m in reversed(history):
        if m in STAT_MODES:
            count_stat += 1
        else:
            break

    heavy_n = sum(1 for m in history if m in HEAVY_MODES)
    heavy_ratio = heavy_n / max(len(history), 1)
    unique_ratio = len(set(history)) / max(len(history), 1)

    scalars = [
        progress,
        remaining,
        min(count_stat / 4.0, 1.0),
        heavy_ratio,
        unique_ratio,
    ]
    last_oh = [0.0] * ACTION_DIM
    if history:
        mid = MODE_TO_ID.get(history[-1])
        if mid is not None:
            last_oh[mid] = 1.0
    return scalars + last_oh


def build_observation(
    elements: list[dict[str, Any]] | None = None,
    *,
    signals: BlockSignals | None = None,
    history: list[str] | None = None,
    block_index: int = 0,
    n_blocks: int = 1,
) -> list[float]:
    """拼接块特征与页上下文，得到固定维 obs。"""
    return build_block_features(elements, signals=signals) + encode_page_context(
        history or [],
        block_index=block_index,
        n_blocks=n_blocks,
    )

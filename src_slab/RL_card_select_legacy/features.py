"""
Block + 页面上下文 → 固定维观测向量。

观测 = 当前块结构 + 已选 card 历史（使转移依赖动作）。
"""

from __future__ import annotations

from typing import Any, Final

from .composition import PAGE_CTX_DIM, encode_page_context
from .signals import BlockSignals, extract_block_signals

# 直方图维度顺序固定；增删类型时只改此处。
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

SCALAR_FEATURE_NAMES: Final[tuple[str, ...]] = (
    "n_elements_norm",
    "has_heading",
    "has_text",
    "has_long_text",
    "has_list",
    "has_image",
    "has_film",
    "has_button",
    "has_table",
    "has_chart",
    "has_topology",
    "has_icon",
    "has_code",
    "has_math",
    "has_price",
    "has_rating",
    "has_location",
    "has_clickable_image",
    "multi_image",
    "multi_button",
    "short_phrase_dense",
)

BLOCK_OBS_DIM: Final[int] = len(ELEMENT_FEATURE_TYPES) + len(SCALAR_FEATURE_NAMES)
OBS_DIM: Final[int] = BLOCK_OBS_DIM + PAGE_CTX_DIM
_N_ELEMENTS_CAP: Final[float] = 32.0


def build_block_features(
    elements: list[dict[str, Any]] | None = None,
    *,
    signals: BlockSignals | None = None,
) -> list[float]:
    """仅当前块结构特征。"""
    sig = signals if signals is not None else extract_block_signals(elements or [])
    hist = [float(sig.type_counts.get(name, 0)) for name in ELEMENT_FEATURE_TYPES]
    scalars = [
        min(sig.n_elements / _N_ELEMENTS_CAP, 1.0),
        float(sig.n_heading > 0),
        float(sig.n_text > 0),
        float(sig.has_long_text),
        float(sig.n_list > 0),
        float(sig.n_image > 0),
        float(sig.n_film > 0),
        float(sig.n_button > 0),
        float(sig.n_table > 0),
        float(sig.n_chart > 0),
        float(sig.n_topology > 0),
        float(sig.n_icon > 0),
        float(sig.n_code > 0),
        float(sig.n_math > 0),
        float(sig.has_price),
        float(sig.has_rating),
        float(sig.has_location),
        float(sig.has_clickable_image),
        float(sig.n_image >= 2),
        float(sig.n_button >= 2),
        float(sig.n_short_phrase >= 2),
    ]
    return hist + scalars


def build_observation(
    elements: list[dict[str, Any]] | None = None,
    *,
    signals: BlockSignals | None = None,
    history: list[str] | None = None,
    block_index: int = 0,
    n_blocks: int = 1,
) -> list[float]:
    """完整 state：块特征 + 页面搭配上下文。"""
    block_feats = build_block_features(elements, signals=signals)
    page_feats = encode_page_context(
        history or [],
        block_index=block_index,
        n_blocks=n_blocks,
    )
    return block_feats + page_feats

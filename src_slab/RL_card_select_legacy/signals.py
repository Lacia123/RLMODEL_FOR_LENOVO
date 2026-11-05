"""
从一块元素序列抽取结构信号。

features / reward 共用此层，避免两套启发式各写各的。
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from typing import Any, Mapping

from src_slab.tools.element_types import HEADING_TYPES, LONG_PARAGRAPH_MIN_CHARS

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_SHORT_PHRASE_CHARS_CJK = 12
_SHORT_PHRASE_CHARS_LATIN = 36
_TEXT_TYPES = frozenset({"paragraph", "focus_paragraph", "long_p", "quote"})
_LIST_TYPES = frozenset({"ul", "ol"})
_MEDIA_TYPES = frozenset({"image", "film"})
_ACTION_TYPES = frozenset({"button", "link"})  # link 兼容旧数据
_PRICE_RE = re.compile(
    r"[¥￥$€£]|\d+(?:\.\d+)?\s*(?:元|万|亿|usd|eur|gbp|cny|rmb)\b",
    re.I,
)
_RATING_RE = re.compile(
    r"★|✩|评分|\brating\b|\d(?:\.\d)?\s*/\s*5|\d(?:\.\d)?\s*stars?\b",
    re.I,
)
_LOCATION_RE = re.compile(
    r"📍|地址|位置|路|街|号|"
    r"\b(?:room|rm|bldg|building|hall|lab|classroom|office|floor|"
    r"street|st\.?|ave\.?|avenue|road|rd\.?|addr(?:ess)?)\b",
    re.I,
)


def _raw_text(element: Mapping[str, Any]) -> str:
    if str(element.get("type", "") or "") == "topology":
        return str(element.get("title") or element.get("text") or "").strip()
    return str(element.get("text") or element.get("content") or element.get("label") or "").strip()


def _compact_text(text: str) -> str:
    return re.sub(r"[\s`*_~]+", "", text)


def _is_cjk_heavy(text: str) -> bool:
    if not text:
        return False
    return (len(_CJK_RE.findall(text)) / float(len(text))) >= 0.25


def _is_short_phrase(compact: str) -> bool:
    if not compact:
        return False
    limit = _SHORT_PHRASE_CHARS_CJK if _is_cjk_heavy(compact) else _SHORT_PHRASE_CHARS_LATIN
    return 0 < len(compact) <= limit


def _long_text_threshold(compact: str) -> int:
    # 英文长段阈值略高于中文，避免普通英文段落误判为长文信号
    return LONG_PARAGRAPH_MIN_CHARS if _is_cjk_heavy(compact) else max(LONG_PARAGRAPH_MIN_CHARS, 180)


@dataclass(frozen=True, slots=True)
class BlockSignals:
    """一块的结构化摘要，供观测与规则评分使用。"""

    type_counts: dict[str, int]
    n_elements: int
    n_heading: int
    n_text: int
    n_list: int
    n_image: int
    n_film: int
    n_button: int
    n_table: int
    n_chart: int
    n_topology: int
    n_icon: int
    n_code: int
    n_math: int
    n_short_phrase: int
    has_long_text: bool
    has_price: bool
    has_rating: bool
    has_location: bool
    has_clickable_image: bool  # image 且带 href

    @property
    def has_table_like(self) -> bool:
        return self.n_table > 0 or self.n_chart > 0 or self.n_topology > 0

    @property
    def has_media(self) -> bool:
        return self.n_image > 0 or self.n_film > 0

    @property
    def has_action(self) -> bool:
        return self.n_button > 0 or self.n_film > 0

    @property
    def is_title_only(self) -> bool:
        return (
            self.n_elements > 0
            and self.n_heading == self.n_elements
            and self.n_elements <= 2
        )

    @property
    def is_tiny(self) -> bool:
        return self.n_elements <= 1 and not self.has_table_like and not self.has_media


def extract_block_signals(elements: list[dict[str, Any]]) -> BlockSignals:
    """对任意元素列表做统一结构统计。"""
    counts: Counter[str] = Counter()
    short_n = 0
    has_long = False
    has_price = False
    has_rating = False
    has_location = False
    has_clickable_image = False

    for el in elements:
        etype = str(el.get("type", "") or "")
        counts[etype] += 1
        text = _raw_text(el)
        compact = _compact_text(text)

        if _is_short_phrase(compact):
            short_n += 1
        if etype == "long_p" or len(compact) > _long_text_threshold(compact):
            has_long = True
        if text:
            if _PRICE_RE.search(text):
                has_price = True
            if _RATING_RE.search(text):
                has_rating = True
            if _LOCATION_RE.search(text):
                has_location = True
        if etype == "image" and str(el.get("href", "") or "").strip():
            has_clickable_image = True

    n_heading = sum(counts[t] for t in HEADING_TYPES)
    n_text = sum(counts[t] for t in _TEXT_TYPES)
    n_list = sum(counts[t] for t in _LIST_TYPES)
    n_button = sum(counts[t] for t in _ACTION_TYPES)

    return BlockSignals(
        type_counts=dict(counts),
        n_elements=len(elements),
        n_heading=n_heading,
        n_text=n_text,
        n_list=n_list,
        n_image=counts.get("image", 0),
        n_film=counts.get("film", 0),
        n_button=n_button,
        n_table=counts.get("table", 0),
        n_chart=counts.get("chart", 0),
        n_topology=counts.get("topology", 0),
        n_icon=counts.get("icon", 0),
        n_code=counts.get("code", 0),
        n_math=counts.get("math", 0),
        n_short_phrase=short_n,
        has_long_text=has_long,
        has_price=has_price,
        has_rating=has_rating,
        has_location=has_location,
        has_clickable_image=has_clickable_image,
    )

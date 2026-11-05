"""将 Markdown 解析并分组，并判定每个 group 的 card 类型。"""

from __future__ import annotations

from dataclasses import dataclass
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import unquote

try:
    from .parser import parse_markdown_text
except ImportError:
    # 支持直接运行：python rl_train_legacy/tools/md_cut.py
    _PKG = Path(__file__).resolve().parents[1]
    if str(_PKG) not in sys.path:
        sys.path.insert(0, str(_PKG))
    from tools.parser import parse_markdown_text

try:
    from ..env import CARD_ACTION_LABELS, DEFAULT_CARD
except ImportError:
    try:
        from env import CARD_ACTION_LABELS, DEFAULT_CARD
    except ImportError:
        CARD_ACTION_LABELS = {
            "textCard": ["text_title", "text_subtitle", "text_text", "cta"],
            "summaryCard": ["title", "text", "commit", "commitWide", "icon", "preview", "topImage", "backgroundImage", "command"],
        }
        DEFAULT_CARD = "textCard"

_SHORT_PERCENT_RE = re.compile(r"^\d{1,3}(?:\.\d+)?%$")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
# 中英双语时间/相对时间：中文原词 + ago / today / yesterday 等
_TIME_WORD_RE = re.compile(
    r"刚刚|\d+\s*(?:分钟|小时|天)前|今天|昨天|"
    r"just\s+now|"
    r"\d+\s*(?:min|mins|minute|minutes|h|hr|hrs|hour|hours|day|days)\s+ago|"
    r"\b(?:today|yesterday|tonight)\b|"
    r"\d{1,2}:\d{2}|\d{4}[-/年.]\d{1,2}",
    re.I,
)
_TREND_RE = re.compile(
    r"[↑↓➔→←↗↘]|同比|环比|增长|下降|"
    r"\b(?:yoy|mom|qoq|increase|decrease|growth|decline)\b|"
    r"[+-]\d+(?:\.\d+)?%",
    re.I,
)
_PRICE_RE = re.compile(
    r"[¥￥$€£]|\d+(?:\.\d+)?\s*(?:元|万|亿|usd|eur|gbp|cny|rmb)\b",
    re.I,
)
_RATING_RE = re.compile(
    r"★|✩|评分|\brating\b|\d(?:\.\d)?\s*/\s*5|\d(?:\.\d)?\s*stars?\b",
    re.I,
)
_LOCATION_RE = re.compile(
    r"📍|地址|位置|地点|广场|大厦|教室|\d+号|"
    r"[\u4e00-\u9fa5A-Za-z0-9]+路|[\u4e00-\u9fa5A-Za-z0-9]+街|"
    r"\b(?:room|rm|bldg|building|hall|lab|classroom|office|floor|"
    r"street|st\.?|ave\.?|avenue|road|rd\.?|addr(?:ess)?)\b",
    re.I,
)
_EMOJI_LINE_RE = re.compile(
    r"^[\U00002600-\U000027BF\U0001F300-\U0001FAFF\uFE0F\u200D]+$"
)
_ARROW_LINE_RE = re.compile(r"^[⬆︎⬇︎↑↓→←↻>›»⟶]+$")
_TIME_UNIT_RE = re.compile(
    r"^(?:min|mins|minute|minutes|h|hr|hrs|hour|hours|sec|secs|second|seconds|"
    r"day|days|秒|分|分钟|小时|天)$",
    re.I,
)
_DURATION_NUM_RE = re.compile(r"^\d{1,4}$")
# 英文按钮文案更长，放宽括号动作标签长度
_BRACKET_ACTION_RE = re.compile(r"\[[^\[\]\n]{1,40}\]")
_FILE_LIKE_RE = re.compile(
    r"(?:\d+(?:\.\d+)?)\s*(?:kb|mb|gb|tb)|"
    r"发送|创建|更新|附件|文件|文档|课件|"
    r"\b(?:sent|shared|updated|modified|created|"
    r"attachment|attachments|file|files|document|documents|"
    r"deck|slides?|notes?|handout|handouts|workbook)\b",
    re.I,
)
_DOC_FILE_EXT_RE = re.compile(
    r"\.(?:md|txt|docx?|pptx?|xlsx?|pdf|csv|json|xml|rtf|zip|rar|7z)\b",
    re.I,
)
_IMAGE_FILE_EXT_RE = re.compile(
    r"\.(?:png|jpe?g|gif|webp|bmp|svg|avif|heic)\b",
    re.I,
)
_DOC_ACTION_RE = re.compile(
    r"action=(?:open_document|open_smart_doc)\b|"
    r"url=file(?::|%3a)",
    re.I,
)
_ORDER_HINT_RE = re.compile(
    r"primary|secondary|left|right|pair(?:ed)?|dual|"
    r"第一|第二|其一|其二|对照|双卡|左右|双图",
    re.I,
)
_RELATED_FILES_RE = re.compile(
    r"相关文件|related\s+files?|attachments?|文件列表|附件",
    re.I,
)
_MISTAKES_HINT_RE = re.compile(
    r"weak\s*spots?|mistakes?|mastery|易错|薄弱|错题|掌握度",
    re.I,
)
_STAT_CAPTION_RE = re.compile(
    r"total\s+problems?|active\s+users?|总计|总数|题目|用户|"
    r"problems?|users?|tasks?|days?",
    re.I,
)
_PURE_NUMBER_RE = re.compile(r"^\d{1,6}(?:\.\d+)?%?$")

# 短句/长句阈值：中文按字符；英文去空白后字符预算更宽（信息密度更低）
_SHORT_PHRASE_CHARS_CJK = 12
_SHORT_PHRASE_CHARS_LATIN = 36
_LONG_PHRASE_CHARS_CJK = 40
_LONG_PHRASE_CHARS_LATIN = 100
_BODY_LEN_MIN_CJK = 40
_BODY_LEN_MIN_LATIN = 80


@dataclass(frozen=True, slots=True)
class CardSelectionResult:
    """card 选择结果，便于调试选择依据。"""

    card_type: str
    score: float
    reason: str


@dataclass(slots=True)
class RLBlock:
    """供 rl_core 训练/rollout 使用的分块结果。"""

    card_type: str
    elements: list[dict[str, Any]]
    block_text: str
    score: float = 0.0
    reason: str = ""


# 透传卡：不进 CARD_ACTION_LABELS / 不走 RL，分块后原样输出
PASSTHROUGH_CARD_TYPES: frozenset[str] = frozenset({"Topology"})
_PASSTHROUGH_ELEMENT_TYPES: frozenset[str] = frozenset({"topology"})


def is_passthrough_card(card_type: str) -> bool:
    """是否为原样透传卡（跳过 RL 标注）。"""
    return str(card_type or "").strip() in PASSTHROUGH_CARD_TYPES


def passthrough_block_text(elements: list[dict[str, Any]], fallback: str = "") -> str:
    """从透传元素还原可直接写入输出的原文。"""
    if len(elements) == 1:
        el = elements[0]
        raw = str(el.get("raw") or "").strip("\n")
        if raw:
            return raw
        if str(el.get("type", "")) == "topology":
            return _topology_element_to_text(el)
    return str(fallback or "").strip("\n")


def _topology_element_to_text(el: dict[str, Any]) -> str:
    """由 topology 元素字段拼回 Markdown（优先用 raw）。"""
    raw = str(el.get("raw") or "").strip("\n")
    if raw:
        return raw
    title = str(el.get("title") or el.get("text") or "").strip()
    body = str(el.get("content") or "")
    lines = [f"[Topology|title={title}]", "@@@"]
    if body:
        lines.append(body)
    lines.append("@@@")
    return "\n".join(lines)


# XML 安全标签名 ↔ CARD_ACTION_LABELS 中含特殊字符的卡名
_CARD_TAG_ALIASES: dict[str, str] = {
    "[table:commonStyle]": "table_commonStyle",
}
_TAG_CARD_ALIASES: dict[str, str] = {v.lower(): k for k, v in _CARD_TAG_ALIASES.items()}


def card_type_to_tag(card_type: str) -> str:
    """将组件名转为可写进 Markdown 的 XML 标签名。"""
    return _CARD_TAG_ALIASES.get(card_type, card_type)


def tag_to_card_type(tag_name: str) -> str:
    """将 XML 标签名还原为 CARD_ACTION_LABELS 中的组件名。"""
    raw = (tag_name or "").strip()
    if not raw:
        return ""
    lower = raw.lower()
    if lower.startswith("card:"):
        lower = lower.split(":", 1)[1]
        raw = raw.split(":", 1)[1]
    if lower in _TAG_CARD_ALIASES:
        return _TAG_CARD_ALIASES[lower]
    for key in CARD_ACTION_LABELS:
        if key.lower() == lower:
            return key
    return ""


def _split_markdown_parts(
    markdown_text: str,
    *,
    use_separator: bool = True,
) -> list[tuple[str, list[dict[str, Any]]]]:
    """将整篇 Markdown 切成若干块，每块带原文与解析后的元素列表。

    切分策略（二选一，优先分隔线）：

    1. ``use_separator=True`` 且文中存在至少两段由独占一行 ``---`` 隔开的内容时，
       按分隔线切开；每段独立 ``_parse_elements``。
    2. 否则整篇解析后按标题切：
       - 无任何标题 → 整篇作为一块（无元素则返回空列表）；
       - 仅有一种最高级标题（如只有一个 ``h1``，下面还有 ``h2``）→ 用次高级标题切块；
       - 否则用最高级标题本身切块（同级标题各起一块）。

    Args:
        markdown_text: 原始 Markdown。
        use_separator: 是否优先按 ``---`` 分块。

    Returns:
        ``[(block_text, elements), ...]``：``block_text`` 为该块原文（标题路径下由元素粗还原）；
        ``elements`` 为该块内解析出的元素 dict 列表。
    """
    parts = [
        part.strip()
        for part in re.split(r"(?m)^\s*---\s*$", markdown_text)
        if part.strip()
    ]
    if use_separator and len(parts) > 1:
        out: list[tuple[str, list[dict[str, Any]]]] = []
        for part in parts:
            els = _parse_elements(part)
            out.extend(_subsplit_by_h3_sections(part, els))
        return out

    elements = _parse_elements(markdown_text)
    headings = [
        element["type"]
        for element in elements
        if element.get("type") in {"h1", "h2", "h3", "h4", "h5", "h6"}
    ]
    if not headings:
        return [(markdown_text.strip(), elements)] if elements else []

    top_heading = min(headings, key=lambda type_name: int(type_name[1:]))
    lower_headings = [type_name for type_name in headings if type_name != top_heading]
    split_heading = (
        min(lower_headings, key=lambda type_name: int(type_name[1:]))
        if headings.count(top_heading) == 1 and lower_headings
        else top_heading
    )

    chunks: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    for element in elements:
        if element.get("type") == split_heading and current:
            chunks.append(current)
            current = []
        current.append(element)
    if current:
        chunks.append(current)

    return [(_elements_to_block_text(chunk), chunk) for chunk in chunks if chunk]


def _subsplit_by_h3_sections(
    block_text: str,
    elements: list[dict[str, Any]],
) -> list[tuple[str, list[dict[str, Any]]]]:
    """
    对 ``---`` 切出的大块再按 h3/h4 拆开。

    仅用于长笔记（如 Today's Review Note 多小节）；
    **不**拆 Weak Spots / mistakes（多 h3 应同属一张 mistakesCard）。
    """
    if not elements:
        return []
    joined = " ".join(
        str(el.get("text") or el.get("content") or el.get("label") or "")
        for el in elements
    )
    # mistakes / 薄弱点：保持整卡，供 mistakesCard 规则命中
    if re.search(r"weak\s*spots|mastery|\d+\s*mistakes?|错题|薄弱", joined, re.I):
        return [(block_text.strip(), elements)]

    sub_heads = {"h3", "h4"}
    h3_indices = [
        i for i, el in enumerate(elements)
        if str(el.get("type", "")).lower() in sub_heads
    ]
    # 至少两个小节，且块足够长才拆
    if len(h3_indices) < 2 or len(elements) < 6:
        return [(block_text.strip(), elements)]

    para_like = {
        "paragraph", "focus_paragraph", "long_p", "short_p", "p", "quote", "math", "li",
    }
    para_n = sum(1 for el in elements if str(el.get("type", "")).lower() in para_like)
    if para_n < 3:
        return [(block_text.strip(), elements)]

    chunks: list[list[dict[str, Any]]] = []
    for j, start in enumerate(h3_indices):
        end = h3_indices[j + 1] if j + 1 < len(h3_indices) else len(elements)
        if j == 0:
            chunk = list(elements[:end])  # 含前置 h2 与第一节
        else:
            chunk = list(elements[start:end])
        if chunk:
            chunks.append(chunk)

    if len(chunks) <= 1:
        return [(block_text.strip(), elements)]
    return [(_elements_to_block_text(c), c) for c in chunks]


def _elements_to_block_text(elements: list[dict[str, Any]]) -> str:
    """从元素序列粗略还原块文本（供状态统计 / 调试）。"""
    lines: list[str] = []
    for el in elements:
        t = str(el.get("type", ""))
        if t.startswith("h") and len(t) == 2 and t[1].isdigit():
            level = int(t[1])
            title = str(el.get("text") or el.get("content") or "").strip()
            if title:
                lines.append("#" * level + " " + title)
            continue
        if t in {"image", "img"}:
            alt = str(el.get("alt") or "").strip()
            src = str(el.get("src") or "").strip()
            href = str(el.get("href") or "").strip()
            img = f"![{alt}]({src})" if src else alt
            lines.append(f"[{img}]({href})" if href else img)
            continue
        if t == "image_group":
            for im in el.get("images") or []:
                if not isinstance(im, dict):
                    continue
                alt = str(im.get("alt") or "").strip()
                src = str(im.get("src") or "").strip()
                href = str(im.get("href") or "").strip()
                img = f"![{alt}]({src})" if src else alt
                lines.append(f"[{img}]({href})" if href else img)
            continue
        if t == "topology":
            lines.append(_topology_element_to_text(el))
            continue
        if t in {"button", "link", "a", "film"}:
            label = str(el.get("label") or el.get("text") or "").strip()
            href = str(el.get("href") or "").strip()
            if label and href:
                lines.append(f"[{label}]({href})")
            else:
                lines.append(label or href)
            continue
        if t in {"ul", "ol"}:
            items = el.get("items") or []
            bullet = "-" if t == "ul" else "1."
            for item in items:
                lines.append(f"{bullet} {item}")
            continue
        if t == "li":
            bullet = "-" if str(el.get("list_type") or "").lower() == "ul" else "1."
            text = _element_raw_text(el)
            if text:
                lines.append(f"{bullet} {text}")
            continue
        if t == "quote":
            text = _element_raw_text(el)
            if text:
                # 还原为 Markdown 引用；连续 quote 元素由上层 \n\n 拼接
                q = "\n".join(
                    f"> {ln}" if ln.strip() else ">" for ln in text.splitlines()
                )
                lines.append(q)
            continue
        text = _element_raw_text(el)
        if text:
            lines.append(text)
    return "\n\n".join(lines).strip()


def _isolate_passthrough_groups(
    block_text: str,
    elements: list[dict[str, Any]],
) -> list[tuple[str, list[dict[str, Any]]]]:
    """将 topology 等透传元素拆成独立块；其余元素保持相邻成组。"""
    if not elements:
        return []
    if not any(str(el.get("type", "")) in _PASSTHROUGH_ELEMENT_TYPES for el in elements):
        return [(block_text, elements)]

    out: list[tuple[str, list[dict[str, Any]]]] = []
    buf: list[dict[str, Any]] = []

    def flush_buf() -> None:
        nonlocal buf
        if not buf:
            return
        out.append((_elements_to_block_text(buf), buf))
        buf = []

    for el in elements:
        if str(el.get("type", "")) in _PASSTHROUGH_ELEMENT_TYPES:
            flush_buf()
            text = passthrough_block_text([el])
            out.append((text, [el]))
        else:
            buf.append(el)
    flush_buf()
    return out


def markdowncut(
    markdown_text: str,
    *,
    use_separator: bool = True,
) -> list[list[dict[str, Any]]]:
    """将 Markdown 切分为元素组（兼容旧调用方）。

    Args:
        markdown_text: 原始 Markdown 文本。
        use_separator: 为 True 时优先按独占一行的 ``---`` 分块。

    Returns:
        元素组列表；每个内部列表对应一个 group。
    """
    groups: list[list[dict[str, Any]]] = []
    for _text, elements in _split_markdown_parts(markdown_text, use_separator=use_separator):
        for _bt, els in _isolate_passthrough_groups(_text, elements):
            if els:
                groups.append(els)
    return groups


def cut_for_rl(
    markdown_text: str,
    *,
    use_separator: bool = True,
) -> list[RLBlock]:
    """切分 Markdown 并为每块选定 Slab card，供 rl_train_legacy 训练/推理消费。

    Topology（@@@ 知识图谱）会单独成块，card_type=Topology，不走 RL。

    Returns:
        RLBlock 列表：含 card_type / elements / block_text。
    """
    blocks: list[RLBlock] = []
    for block_text, elements in _split_markdown_parts(markdown_text, use_separator=use_separator):
        for part_text, part_els in _isolate_passthrough_groups(block_text, elements):
            if not part_els:
                continue
            selection = select_card_type_for_group(part_els)
            blocks.append(
                RLBlock(
                    card_type=selection.card_type,
                    elements=part_els,
                    block_text=part_text,
                    score=selection.score,
                    reason=selection.reason,
                )
            )
    return blocks


def to_tagged_markdown(
    markdown_text: str,
    *,
    use_separator: bool = True,
    blocks: list[RLBlock] | None = None,
) -> str:
    """将分块结果写成 ``<cardType>...markdown...</cardType>``，便于落盘或旧 tagged 流程。"""
    rl_blocks = blocks if blocks is not None else cut_for_rl(markdown_text, use_separator=use_separator)
    chunks: list[str] = []
    for block in rl_blocks:
        tag = card_type_to_tag(block.card_type)
        body = (block.block_text or "").strip()
        chunks.append(f"<{tag}>\n{body}\n</{tag}>")
    return "\n\n".join(chunks).strip() + ("\n" if chunks else "")


def decide_group_card_type(group: list[dict[str, Any]]) -> str:
    """根据 group 内容决定 card 类型。

    对 ``CARD_ACTION_LABELS`` 中各 Slab 新卡计算接近度，取最高分。
    """
    return select_card_type_for_group(group).card_type


def select_card_type_for_group(group: list[dict[str, Any]]) -> CardSelectionResult:
    """根据块内元素特征选择最合适的 card 类型。

    设计思路：
    1. topology 独占块 → 透传卡 Topology（不走 RL）；
    2. 先用强规则覆盖 expect / 组件说明中最稳定的结构；
    3. 再回退到信号加权打分，避免长尾块完全失配。
    """
    if not group:
        return CardSelectionResult(DEFAULT_CARD, 0.0, "empty_group")

    if (
        len(group) == 1
        and str(group[0].get("type", "")) in _PASSTHROUGH_ELEMENT_TYPES
    ):
        return CardSelectionResult("Topology", 10.0, "topology_passthrough")

    signals = _extract_group_signals(group)
    forced = _select_card_type_by_strong_rules(signals)
    if forced is not None:
        return forced

    best_card = DEFAULT_CARD
    best_score = float("-inf")
    for card_type, labels in CARD_ACTION_LABELS.items():
        score = _proximity_score(signals, card_type, labels)
        if score > best_score:
            best_score = score
            best_card = card_type
    return CardSelectionResult(best_card, float(best_score), "weighted_signals")


def decide_group_card_types(
    groups: list[list[dict[str, Any]]],
) -> list[str]:
    """批量判定每个 group 的 card 类型。"""
    return [decide_group_card_type(group) for group in groups]


def _parse_elements(markdown_text: str) -> list[dict[str, Any]]:
    """解析元素，并为缺少 ``$`` 的数学公式补充行内公式标记。"""
    elements = parse_markdown_text(markdown_text)
    for element in elements:
        if element.get("type") != "math":
            continue
        content = str(element.get("content", ""))
        if "$" not in content:
            element["content"] = f"${content}$"
    return elements


def _element_raw_text(element: dict[str, Any]) -> str:
    """元素用于信号抽取的文本；topology 只用 title，避免大段 JSON 干扰。"""
    if str(element.get("type", "")) == "topology":
        return str(element.get("title") or element.get("text") or "").strip()
    return str(element.get("text") or element.get("content") or "").strip()


def _element_compact_text(element: dict[str, Any]) -> str:
    """去掉空白与常见 Markdown 强调标记后的紧凑文本。"""
    return re.sub(r"[\s`*_~]+", "", _element_raw_text(element))


def _cjk_ratio(text: str) -> float:
    """返回文本中 CJK 字符占比；空串为 0。"""
    if not text:
        return 0.0
    return len(_CJK_RE.findall(text)) / float(len(text))


def _is_cjk_heavy(text: str) -> bool:
    """中文密度较高时按中文字符阈值处理，否则按英文阈值。"""
    return _cjk_ratio(text) >= 0.25


def _is_short_phrase(compact: str) -> bool:
    """短元信息行：中文 ≤12 字；英文去空白后 ≤36 字符。"""
    if not compact:
        return False
    limit = _SHORT_PHRASE_CHARS_CJK if _is_cjk_heavy(compact) else _SHORT_PHRASE_CHARS_LATIN
    return 0 < len(compact) <= limit


def _is_long_phrase(compact: str) -> bool:
    """长说明行：中文 ≥40；英文去空白后 ≥100。"""
    if not compact:
        return False
    limit = _LONG_PHRASE_CHARS_CJK if _is_cjk_heavy(compact) else _LONG_PHRASE_CHARS_LATIN
    return len(compact) >= limit


def _href_points_to_image_asset(href: str) -> bool:
    """判断 href 是否明显指向图片资源。"""
    raw = unquote(str(href or "").strip()).lower()
    return bool(raw and _IMAGE_FILE_EXT_RE.search(raw))


def _href_points_to_document_asset(href: str) -> bool:
    """判断 href 是否是文档/附件资源入口（而非图片）。"""
    raw = str(href or "").strip()
    if not raw:
        return False
    decoded = unquote(raw)
    if _href_points_to_image_asset(decoded):
        return False
    if _DOC_ACTION_RE.search(decoded):
        return True
    return bool(_DOC_FILE_EXT_RE.search(decoded))


def _text_looks_like_document_name(text: str) -> bool:
    """文件名/标题是否像文档资源。"""
    raw = unquote(str(text or "").strip())
    if not raw:
        return False
    if _DOC_FILE_EXT_RE.search(raw):
        return True
    return bool(_FILE_LIKE_RE.search(raw))


def _body_len_threshold(text: str) -> int:
    """块级正文长度门槛（中英分阈值）。"""
    return _BODY_LEN_MIN_CJK if _is_cjk_heavy(text) else _BODY_LEN_MIN_LATIN


def _has_short_percent(group: list[dict[str, Any]]) -> bool:
    """是否存在数字+% 且去格式后字符数小于 5 的元素。"""
    for element in group:
        compact = _element_compact_text(element)
        if len(compact) < 5 and _SHORT_PERCENT_RE.fullmatch(compact):
            return True
    return False


def _extract_group_signals(group: list[dict[str, Any]]) -> dict[str, float]:
    """从单块元素列表抽出选卡用的结构信号。

    输出供强规则与加权打分共用，大致分四类：
    - 计数类：``heading_n`` / ``image_n`` / ``film_doc_n`` 等；
    - 布尔命中类：``heading`` / ``image`` / ``file_meta`` 等（0/1 float）；
    - 组合形态类：``header_info_like`` / ``file_entry_like`` / ``compact_file_link_like`` 等；
    - 调试文本：``heading_texts`` / ``paragraph_texts`` / ``texts``（非打分权重）。

    关键约定：文档型 ``film``（open_document / .md/.docx 等）计入 ``film_doc``，
    不计入 ``image``，避免被 ``summaryCard`` 当成封面图。
    """
    # ── 1) 遍历元素：类型计数、原文、紧凑文，并区分文档/图片 film ──
    type_counts: dict[str, int] = {}
    texts: list[str] = []
    compacts: list[str] = []
    film_doc_n = 0
    film_visual_n = 0
    for element in group:
        etype = str(element.get("type", "") or "")
        type_counts[etype] = type_counts.get(etype, 0) + 1
        raw = _element_raw_text(element)
        compact = _element_compact_text(element)
        if raw:
            texts.append(raw)
        if compact:
            compacts.append(compact)
        if etype == "film":
            href = str(element.get("href") or "").strip()
            label = str(element.get("label") or element.get("text") or "").strip()
            if _href_points_to_image_asset(href):
                film_visual_n += 1
            elif _href_points_to_document_asset(href) or _text_looks_like_document_name(label):
                film_doc_n += 1

    # ── 2) 文本侧特征：短/长句、标题与段落文案 ──
    joined = "\n".join(texts)
    short_phrases = [c for c in compacts if _is_short_phrase(c)]
    long_phrases = [c for c in compacts if _is_long_phrase(c)]
    heading_texts = [
        _element_compact_text(element)
        for element in group
        if str(element.get("type", "")) in {"h1", "h2", "h3", "h4", "h5", "h6"}
    ]
    paragraph_texts = [
        _element_compact_text(element)
        for element in group
        if str(element.get("type", "")) in {"paragraph", "focus_paragraph", "long_p", "quote"}
    ]

    # ── 3) 结构计数：标题/段/图/链/表等（link 含 button/a/film） ──
    heading_n = sum(type_counts.get(f"h{i}", 0) for i in range(1, 7))
    para_n = (
        type_counts.get("paragraph", 0)
        + type_counts.get("focus_paragraph", 0)
        + type_counts.get("long_p", 0)
    )
    list_n = type_counts.get("ul", 0) + type_counts.get("ol", 0)
    image_n = type_counts.get("image", 0) + type_counts.get("img", 0)
    for el in group:
        if str(el.get("type", "")).lower() != "image_group":
            continue
        imgs = el.get("images")
        image_n += max(len(imgs), 1) if isinstance(imgs, list) else 1
    film_n = type_counts.get("film", 0)
    link_n = (
        type_counts.get("link", 0)
        + type_counts.get("button", 0)
        + type_counts.get("a", 0)
        + film_n
    )
    table_n = type_counts.get("table", 0)
    chart_n = type_counts.get("chart", 0)
    topology_n = type_counts.get("topology", 0)
    math_n = type_counts.get("math", 0)
    code_n = type_counts.get("code", 0)
    icon_n = type_counts.get("icon", 0)
    quote_n = type_counts.get("quote", 0)
    focus_n = type_counts.get("focus_paragraph", 0)

    # ── 4) 内容语义命中：时间/价格/地点/文件元信息等 ──
    has_percent = any(_SHORT_PERCENT_RE.fullmatch(c) for c in compacts)
    has_time = bool(_TIME_WORD_RE.search(joined)) or any(
        _TIME_UNIT_RE.fullmatch(c) for c in compacts
    )
    has_duration = any(_DURATION_NUM_RE.fullmatch(c) for c in compacts)
    has_trend = bool(_TREND_RE.search(joined))
    has_price = bool(_PRICE_RE.search(joined))
    has_rating = bool(_RATING_RE.search(joined))
    has_location = bool(_LOCATION_RE.search(joined))
    has_emoji = icon_n > 0 or any(_EMOJI_LINE_RE.fullmatch(c) for c in compacts)
    has_arrow = any(_ARROW_LINE_RE.fullmatch(c) for c in compacts)
    has_pipe_table = "|" in joined and joined.count("|") >= 2
    action_text_n = sum(len(_BRACKET_ACTION_RE.findall(text)) for text in texts)
    # 文件元信息：大小/发送文案、扩展名，或已识别出的文档 film
    has_file_meta = bool(
        _FILE_LIKE_RE.search(joined)
        or _DOC_FILE_EXT_RE.search(joined)
        or film_doc_n > 0
    )
    has_dual_item_hint = bool(_ORDER_HINT_RE.search(joined))
    has_hash_tags = joined.count("#") >= 2 or any(c.startswith("#") for c in compacts)
    image_with_meta = bool(image_n and (has_price or has_rating or has_location or has_hash_tags))
    list_item_count = sum(
        len(element.get("items", []))
        for element in group
        if isinstance(element.get("items"), list)
    ) + sum(
        1
        for element in group
        if str(element.get("type", "")).lower() == "li"
        or bool(element.get("from_list"))
    )
    # from_list 的 film/button 已计入 list_item_count；勿与 items[] 双重计算 ul/ol 残留
    short_phrase_n = len(short_phrases)

    # ── 5) 组合形态：给强规则直接用的高置信模板 ──
    # 课程页头：标题 + 少量说明，无图无链 → textCard（勿匹配超长多小节笔记）
    sub_heading_n = sum(
        1 for el in group
        if str(el.get("type", "")).lower() in {"h3", "h4", "h5", "h6"}
    )
    header_info_like = bool(
        heading_n >= 1
        and para_n >= 2
        and image_n == 0
        and link_n == 0
        and len(group) <= 5
        and sub_heading_n <= 1
    )
    # 完整文件行：icon + 文档入口 + 时间/大小说明
    file_entry_with_meta = bool(
        icon_n >= 1 and link_n >= 1 and para_n >= 1 and has_file_meta and image_n == 0
    )
    # 精简文件行：icon + 文档型 film（无描述也可），不应落 summaryCard
    compact_file_link_like = bool(
        film_doc_n >= 1
        and image_n == 0
        and film_visual_n == 0
        and heading_n == 0
        and 1 <= len(group) <= 4
        and (icon_n >= 1 or has_file_meta)
        and para_n <= 1
    )
    file_entry_like = bool(file_entry_with_meta or compact_file_link_like)
    # 确认/继续面板：标题 + 长说明 + 动作入口
    cta_panel_like = bool(
        heading_n >= 1 and para_n >= 2 and link_n >= 1 and image_n == 0
    )
    # 内容展示：真图 + 标题 + 多信息短语/数学等
    content_display_like = bool(
        image_n >= 1 and heading_n >= 1 and para_n >= 2
        and (math_n > 0 or short_phrase_n >= 4 or has_location or has_price or has_rating)
    )
    # 双图故事卡
    paired_story_like = bool(image_n >= 2 and heading_n >= 1 and para_n >= 4)
    # 展示型：相关文件区 / 多条目文件列表 / 双图并排（非长文配对故事）
    related_files_heading = any(_RELATED_FILES_RE.search(h) for h in heading_texts)
    showcase_like = bool(
        (
            related_files_heading
            and (film_doc_n + list_item_count + icon_n) >= 1
            and image_n <= 1
        )
        or (
            heading_n >= 1
            and (film_doc_n >= 2 or list_item_count >= 2)
            and image_n == 0
            and has_file_meta
        )
        or (image_n >= 2 and heading_n >= 1 and para_n <= 3 and not paired_story_like)
        or (
            heading_n >= 1
            and image_n == 1
            and len(group) <= 4
            and para_n <= 1
            and action_text_n == 0
            and related_files_heading
        )
    )
    # 易错点/薄弱点：掌握度/Mistakes 等多条短行
    mistakes_hint = bool(_MISTAKES_HINT_RE.search(joined))
    mastery_line_n = sum(
        1 for c in compacts
        if _SHORT_PERCENT_RE.fullmatch(c) or re.search(r"mastery|掌握|mistakes?", c, re.I)
    )
    mistakes_like = bool(
        mistakes_hint
        and heading_n >= 1
        and image_n == 0
        and (para_n + list_item_count + mastery_line_n) >= 2
    )
    # 目标统计：标题 + 关键短数字 + 说明标签
    pure_number_n = sum(1 for c in compacts if _PURE_NUMBER_RE.fullmatch(c))
    has_stat_caption = bool(_STAT_CAPTION_RE.search(joined))
    target_stat_like = bool(
        heading_n >= 1
        and pure_number_n >= 1
        and image_n == 0
        and table_n == 0
        and list_item_count == 0
        and len(group) <= 5
        and (has_stat_caption or short_phrase_n >= 1)
        and not mistakes_hint
    )
    # 轻量块：元素很少，且无真图/图片 film/表/知识图谱
    tiny = float(len(group) <= 2 and not (image_n or film_visual_n or table_n or topology_n))

    # ── 6) 组装信号字典（计数 + 0/1 命中 + 组合形态 + 调试文本） ──
    return {
        "n_elements": float(len(group)),
        "heading_n": float(heading_n),
        "paragraph_n": float(para_n),
        "quote_n": float(quote_n),
        "image_n": float(image_n),
        "link_n": float(link_n),
        "table_n": float(table_n),
        "math_n": float(math_n),
        "focus_n": float(focus_n),
        "icon_n": float(icon_n),
        "film_n": float(film_n),
        "film_doc_n": float(film_doc_n),
        "film_visual_n": float(film_visual_n),
        "topology_n": float(topology_n),
        "list_item_count": float(list_item_count),
        "action_text_n": float(action_text_n),
        "heading": float(heading_n > 0),
        "multi_heading": float(heading_n >= 2),
        "paragraph": float(para_n > 0),
        "long_text": float(bool(long_phrases)),
        "list": float(list_n > 0),
        # image 仅含真实图片或图片型 film，不含文档链接
        "image": float(image_n > 0 or film_visual_n > 0),
        "film": float(film_n > 0),
        "film_doc": float(film_doc_n > 0),
        "link": float(link_n > 0 or has_arrow),
        "multi_link": float(link_n >= 2),
        "table": float(table_n > 0 or has_pipe_table),
        "chart": float(chart_n > 0),
        "topology": float(topology_n > 0),
        "code": float(code_n > 0),
        "icon": float(has_emoji or has_arrow),
        "percent": float(has_percent),
        "time": float(has_time),
        "duration": float(has_duration),
        "trend": float(has_trend),
        "price": float(has_price),
        "rating": float(has_rating),
        "location": float(has_location),
        "hash_tags": float(has_hash_tags),
        "file_meta": float(has_file_meta),
        "dual_item_hint": float(has_dual_item_hint),
        "image_with_meta": float(image_with_meta),
        "short_phrase": float(len(short_phrases) >= 2),
        "short_phrase_n": float(short_phrase_n),
        "feed_like": float((list_n > 0 or icon_n > 0) and heading_n + para_n > 0),
        "header_info_like": float(header_info_like),
        "file_entry_like": float(file_entry_like),
        "compact_file_link_like": float(compact_file_link_like),
        "cta_panel_like": float(cta_panel_like),
        "content_display_like": float(content_display_like),
        "paired_story_like": float(paired_story_like),
        "showcase_like": float(showcase_like),
        "mistakes_like": float(mistakes_like),
        "target_stat_like": float(target_stat_like),
        "tiny": tiny,
        "title_only": float(
            heading_n >= 1 and len(group) <= 2 and not (image_n or film_visual_n or link_n)
        ),
        "text_joined_len": float(len(joined)),
        "body_len_min": float(_body_len_threshold(joined)),
        "heading_texts": heading_texts,
        "paragraph_texts": paragraph_texts,
        "texts": texts,
    }


def _select_card_type_by_strong_rules(signals: dict[str, float]) -> CardSelectionResult | None:
    """使用高置信结构规则优先命中典型 card。

    这些规则主要参考：
    - `src_slab/expect/*.psuip.md` 中的常见组合；
    - `src_slab/slab_card/slab组件说明.md` 中的组件结构约束。
    """
    n_elements = int(signals.get("n_elements", 0.0))
    heading_n = int(signals.get("heading_n", 0.0))
    para_n = int(signals.get("paragraph_n", 0.0))
    image_n = int(signals.get("image_n", 0.0))
    table_n = int(signals.get("table_n", 0.0))
    math_n = int(signals.get("math_n", 0.0))
    action_text_n = int(signals.get("action_text_n", 0.0))
    quote_n = int(signals.get("quote_n", 0.0))
    list_item_count = int(signals.get("list_item_count", 0.0))
    link_n = int(signals.get("link_n", 0.0))
    short_phrase_n = int(signals.get("short_phrase_n", 0.0))
    text_joined_len = int(signals.get("text_joined_len", 0.0))

    if table_n > 0:
        return CardSelectionResult("[table:commonStyle]", 10.0, "table_block")

    # 单元素 topology（隔离后应已被 select_card_type 截获；此处作兜底）
    if int(signals.get("topology_n", 0.0)) >= 1 and int(signals.get("n_elements", 0.0)) == 1:
        return CardSelectionResult("Topology", 10.0, "topology_passthrough")

    # 目标统计卡：单一关键数字 + 标题/说明
    if signals.get("target_stat_like", 0.0) > 0.5:
        return CardSelectionResult("targetStatCard", 9.4, "single_target_metric")

    # 易错点/薄弱点分级列表
    if signals.get("mistakes_like", 0.0) > 0.5:
        return CardSelectionResult("mistakesCard", 9.3, "weak_spots_or_mistakes")

    # 展示型：相关文件区 / 多文件条目 / 双图并排
    if signals.get("showcase_like", 0.0) > 0.5:
        return CardSelectionResult("showcaseCard", 9.2, "showcase_files_or_gallery")

    # h1 + 两段信息文字，常见于课程首页 / 概览说明
    if signals.get("header_info_like", 0.0) > 0.5:
        return CardSelectionResult("textCard", 9.3, "header_info_block")

    # 文件条目块：icon + 文档入口（可带时间/大小描述），不应落 summaryCard/topImage
    # 单条仍走 ServiceListDesc；多条展示区已由 showcase_like 抢先
    if signals.get("file_entry_like", 0.0) > 0.5:
        reason = (
            "compact_file_link_row"
            if signals.get("compact_file_link_like", 0.0) > 0.5
            else "file_entry_with_meta"
        )
        return CardSelectionResult("commonStyleServiceListDesc", 9.1, reason)

    # 相关文件区头：标题 + 数量说明 + 文档链接（无真实封面图）
    if (
        heading_n >= 1
        and int(signals.get("film_doc_n", 0.0)) >= 1
        and image_n == 0
        and int(signals.get("film_visual_n", 0.0)) == 0
        and n_elements <= 4
        and (para_n >= 1 or signals.get("file_meta", 0.0) > 0.5)
    ):
        return CardSelectionResult("textCard", 8.8, "file_section_with_doc_link")

    # 标题 + 状态短句 + 长说明 + 一个动作 → textCard（旧 confirmable 已移除）
    body_len_min = int(signals.get("body_len_min", float(_BODY_LEN_MIN_CJK)))
    if signals.get("cta_panel_like", 0.0) > 0.5 and text_joined_len >= body_len_min:
        return CardSelectionResult("textCard", 9.0, "heading_body_cta_panel")

    if signals.get("paired_story_like", 0.0) > 0.5:
        return CardSelectionResult("pairedImageTextCard", 9.6, "paired_story_block")

    # 图 + 标题 + 元信息 → summaryCard / showcase（旧 contentDisplay 已移除）
    if signals.get("content_display_like", 0.0) > 0.5 or signals.get("image_with_meta", 0.0) > 0.5:
        return CardSelectionResult("summaryCard", 9.0, "image_with_entity_metadata")

    if (action_text_n >= 2 or link_n >= 2) and heading_n >= 1 and para_n >= 1:
        return CardSelectionResult("summaryCard", 8.4, "multiple_actions_detected")

    if image_n >= 1 and heading_n >= 1 and n_elements <= 5 and para_n <= 2 and action_text_n <= 1:
        return CardSelectionResult("summaryCard", 7.8, "compact_visual_summary")

    if image_n >= 1 and heading_n >= 1 and n_elements <= 6 and para_n <= 2:
        return CardSelectionResult("heroCard", 7.5, "visual_lead_block")

    if list_item_count >= 2 and heading_n >= 1 and math_n == 0:
        return CardSelectionResult("commonStyleServiceListDesc", 7.4, "list_items_with_heading")

    if quote_n >= 1 and heading_n >= 1 and para_n >= 1 and action_text_n == 0:
        return CardSelectionResult("textCard", 7.0, "heading_plus_explanatory_text")

    # 轻量双元素信息块：标题 + 一行统计/说明
    if heading_n >= 1 and para_n >= 1 and image_n == 0 and link_n == 0 and short_phrase_n >= 1:
        return CardSelectionResult("textCard", 6.9, "heading_with_fact_line")

    if n_elements <= 2 and heading_n >= 1 and para_n == 0 and image_n == 0:
        return CardSelectionResult("textCard", 6.8, "light_title_transition")

    return None


# 各 card 的期望信号权重：对齐精简后的 Slab 动作空间。
_CARD_SIGNAL_WEIGHTS: dict[str, dict[str, float]] = {
    "summaryCard": {
        "heading": 2.0, "paragraph": 1.5, "link": 2.0, "image": 2.0,
        "film": 0.4, "film_doc": -2.5, "file_entry_like": -2.0,
        "short_phrase": 1.0, "icon": 0.8, "code": 0.5, "topology": 1.5,
        "table": -1.5, "list": -0.5, "content_display_like": 2.0,
        "cta_panel_like": 1.0,
    },
    "pairedImageTextCard": {
        "image": 3.5, "heading": 2.0, "paragraph": 1.5, "long_text": 1.0,
        "paired_story_like": 3.0,
        "short_phrase": 0.5, "table": -2.0, "link": -0.5,
    },
    "heroCard": {
        "image": 3.0, "heading": 2.0, "link": 1.5, "short_phrase": 1.0,
        "paragraph": 0.5, "icon": 0.5, "code": 0.5, "table": -1.5,
    },
    "textCard": {
        "heading": 2.5, "paragraph": 2.0, "long_text": 1.5, "link": 1.0,
        "header_info_like": 2.8, "cta_panel_like": 2.5,
        "title_only": 2.0, "tiny": 1.0,
        "time": 0.8, "location": 0.8, "table": -1.5, "image": -0.5,
    },
    "commonStyleServiceListDesc": {
        "icon": 2.0, "heading": 1.2, "time": 1.5, "paragraph": 1.5,
        "link": 1.3, "file_meta": 2.5, "file_entry_like": 3.0,
        "compact_file_link_like": 3.0, "film_doc": 2.5,
        "feed_like": 1.5, "film": 1.0, "list": 1.5, "table": -1.5,
    },
    "[table:commonStyle]": {
        "table": 4.5, "heading": 1.0, "paragraph": 0.5,
        "image": -1.0, "list": -0.5,
    },
    "showcaseCard": {
        "heading": 2.0, "showcase_like": 3.5, "file_entry_like": 1.5,
        "file_meta": 1.5, "film_doc": 1.5, "icon": 1.2, "image": 1.5,
        "list": 1.0, "short_phrase": 1.0, "link": 0.8,
        "paragraph": 0.8, "table": -1.5, "paired_story_like": -1.0,
    },
    "mistakesCard": {
        "mistakes_like": 3.5, "heading": 2.0, "percent": 2.0, "short_phrase": 1.5,
        "paragraph": 1.5, "list": 1.0, "image": -2.0, "link": -1.0, "table": -1.5,
    },
    "targetStatCard": {
        "target_stat_like": 3.5, "heading": 2.5, "short_phrase": 2.0, "percent": 1.0,
        "paragraph": 0.8, "link": 0.5,
        "image": -2.0, "list": -1.5, "table": -2.0, "long_text": -2.0,
    },
}


def _proximity_score(
    signals: dict[str, float],
    card_type: str,
    labels: list[str],
) -> float:
    """信号与卡定义的接近度：加权命中分 − 缺失惩罚，并按标签规模微调。"""
    weights = dict(_CARD_SIGNAL_WEIGHTS.get(card_type, {}))
    label_bonus = {
        "image": "image", "cover_image": "image", "preview": "image",
        "topImage": "image", "backgroundImage": "image", "visual": "image",
        "primary_image": "image", "secondary_image": "image",
        "table": "table", "command": "code",
        "cta": "link", "cta_primary": "link", "cta_secondary": "link",
        "primaryAction": "link", "secondaryAction": "link",
        "commit": "link", "commitWide": "link", "cornerIconAction": "link",
        "link": "link", "button": "link",
        "price": "price", "rating": "rating", "location": "location",
        "icon": "icon", "cornerIcon": "icon", "commonListItem-icon": "icon",
        "item_icon": "icon", "badge": "short_phrase",
        "tags": "short_phrase", "tag": "short_phrase", "label": "short_phrase",
        "title": "heading", "subtitle": "heading",
        "imageTextItem-title": "heading", "commonListItem-title": "heading",
        "item_title": "heading",
        "mistakesCardItem_normal_title": "heading",
        "mistakesCardItem_warning_title": "heading",
        "mistakesCardItem_error_title": "heading",
        "text_title": "heading", "text_subtitle": "heading",
        "description": "paragraph", "body": "paragraph", "content": "paragraph",
        "text": "paragraph", "text_text": "paragraph", "desc": "paragraph",
        "imageTextItem-text": "paragraph", "commonListItem-text": "paragraph",
        "item_text": "paragraph", "item_caption": "short_phrase", "caption": "short_phrase",
        "mistakesCardItem_normal_text": "paragraph",
        "mistakesCardItem_warning_text": "paragraph",
        "mistakesCardItem_error_text": "paragraph",
        "mistakesCardItem_normal_caption": "short_phrase",
        "mistakesCardItem_warning_caption": "short_phrase",
        "mistakesCardItem_error_caption": "short_phrase",
        "imageTextItem-image": "image", "doubleImageItem-image": "image",
        "item_image": "image", "double_image": "image",
        "metrics": "short_phrase", "actionLabel": "short_phrase",
        "titleAccent": "heading", "loading": "short_phrase",
    }
    for label in labels:
        signal_name = label_bonus.get(label)
        if signal_name:
            weights[signal_name] = weights.get(signal_name, 0.0) + 0.35

    score = 0.0
    positive_total = 0.0
    for name, weight in weights.items():
        value = signals.get(name, 0.0)
        if weight >= 0:
            positive_total += weight
            score += weight * value
        else:
            score += weight * value

    n_labels = max(len(labels), 1)
    n_elements = signals.get("n_elements", 0.0)
    size_gap = abs(n_elements - n_labels) / n_labels
    score += max(0.0, 1.0 - size_gap) * 0.5

    if positive_total > 0:
        score /= positive_total
    return score


def format_groups(
    groups: list[list[dict[str, Any]]],
    card_types: list[str] | None = None,
) -> str:
    """将分组与 card 类型格式化为可读文本。"""
    if card_types is None:
        card_types = decide_group_card_types(groups)
    lines: list[str] = []
    for index, (group, card_type) in enumerate(zip(groups, card_types), start=1):
        lines.append(f"<group {index} card={card_type}>")
        for element in group:
            content = element.get("text") or element.get("content") or ""
            lines.append(f"  {element.get('type')}: {content}")
        lines.append("</group>")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def format_rl_blocks(blocks: list[RLBlock]) -> str:
    """将 RLBlock 列表格式化为可读调试文本。"""
    lines: list[str] = []
    for index, block in enumerate(blocks, start=1):
        lines.append(
            f"<block {index} card={block.card_type} score={block.score:.3f} reason={block.reason}>"
        )
        lines.append("--- block_text ---")
        for bt_line in (block.block_text or "").splitlines() or [""]:
            lines.append(f"| {bt_line}")
        lines.append("--- elements ---")
        for ei, element in enumerate(block.elements, start=1):
            et = element.get("type")
            content = element.get("text") or element.get("content") or element.get("label") or ""
            href = str(element.get("href") or "").strip()
            src = str(element.get("src") or "").strip()
            extra = []
            if href:
                extra.append(f"href={href}")
            if src:
                extra.append(f"src={src}")
            suffix = f" ({', '.join(extra)})" if extra else ""
            lines.append(f"  [{ei}] {et}: {content}{suffix}")
        lines.append("</block>")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def print_groups(
    groups: list[list[dict[str, Any]]],
    card_types: list[str] | None = None,
) -> None:
    """打印每个 group 的 card 类型、元素类型与文本内容。"""
    print(format_groups(groups, card_types), end="")


# 本地调试样例：分块 + 元素解析
DEMO_MARKDOWN = """
 # Math Class

Haidian · Make-up Lesson

17:54

---

## Related Files

8 related files

[数学课课件提纲-函数图像初步.txt](ding://navigate-internal?action=open_document&url=file:///sdcard/Download/数学课课件提纲-函数图像初步.txt&title=数学课课件提纲-函数图像初步.txt)

---

📄

[数学公式汇总.md](ding://navigate-internal?action=open_document&url=file:///sdcard/Download/数学公式汇总.md&title=数学公式汇总.md)

---

📄

[数学课堂练习题.txt](ding://navigate-internal?action=open_document&url=file:///sdcard/Download/数学课堂练习题.txt&title=数学课堂练习题.txt)

---

📄

[数学考试复习提纲.txt](ding://navigate-internal?action=open_document&url=file:///sdcard/Download/数学考试复习提纲.txt&title=数学考试复习提纲.txt)

---

📄

[数学作业-第12周练习题.txt](ding://navigate-internal?action=open_document&url=file:///sdcard/Download/数学作业-第12周练习题.txt&title=数学作业-第12周练习题.txt)

---

📄

[初等数学知识点梳理.txt](ding://navigate-internal?action=open_document&url=file:///sdcard/Download/初等数学知识点梳理.txt&title=初等数学知识点梳理.txt)

---

📄

[高等数学复习笔记.txt](ding://navigate-internal?action=open_document&url=file:///sdcard/Download/高等数学复习笔记.txt&title=高等数学复习笔记.txt)

---

📄

[线性代数数学讲义.md](ding://navigate-internal?action=open_document&url=file:///sdcard/Download/线性代数数学讲义.md&title=线性代数数学讲义.md)
""".strip()


def main() -> None:
    """用 DEMO_MARKDOWN 测试分块与元素解析，结果写入 expect/temp。"""
    base_dir = Path(__file__).resolve().parents[1]
    out_dir = base_dir / "expect" / "temp"
    out_dir.mkdir(parents=True, exist_ok=True)

    markdown_text = DEMO_MARKDOWN
    rl_blocks = cut_for_rl(markdown_text)
    text = format_rl_blocks(rl_blocks)
    tagged = to_tagged_markdown(markdown_text, blocks=rl_blocks)

    stem = "demo_gaoshu"
    out_path = out_dir / f"{stem}.txt"
    tagged_path = out_dir / f"{stem}.tagged.md"
    out_path.write_text(text, encoding="utf-8")
    tagged_path.write_text(tagged, encoding="utf-8")

    print(f"\n=== DEMO ({len(rl_blocks)} blocks) ===")
    print(text, end="")
    print(f"saved: {out_path}")
    print(f"saved: {tagged_path}")


if __name__ == "__main__":
    main()

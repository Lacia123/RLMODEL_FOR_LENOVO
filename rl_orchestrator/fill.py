"""规则填槽：对齐 RL_env 组件 slot 语义与人工 mock 习惯。

================================================================================
文件结构总览（自上而下）
================================================================================

本文件只负责「给定 mode + 块内 elements → 填哪些槽」。
不负责选卡（见 modes.rule_select_mode）；不负责校验（见 validate）；
不负责渲 XML（见 render_psuip）。

调用链::

    env.step / demo
        -> rule_fill(mode, elements)          # 本文件唯一对外入口（文末）
            -> _fill_<card>(elements)         # 按 mode 分派
                -> 产出 FillResult(slots, sources, missing)
        -> validate_fill_result(fill, elements)
        -> compute_reward(...)

--------------------------------------------------------------------------------
[1] 约定与依赖（本 docstring + import）
--------------------------------------------------------------------------------
  下方「关键约定」描述各卡槽位语义（对齐 mock 金标）。
  依赖 modes.get_mode_spec；signals._compact / _raw_text；
  md_cut._elements_to_block_text（透传还原 MD）。

--------------------------------------------------------------------------------
[2] 常量与正则（_PURE_NUMBER_RE … _MAX_*）
--------------------------------------------------------------------------------
  识别：纯数字/时长、ALLCAPS 标签、掌握度/错题、MD 链接/图片。
  类型集合：_HEADING / _TEXT_TYPES / _ACTION_TYPES / _LIST_ITEM_TYPES。
  长度上限仅用于「候选筛选」，正文禁止截断（_clip ≡ _clean）。

--------------------------------------------------------------------------------
[3] 数据结构（SlotBinding / FillResult）
--------------------------------------------------------------------------------
  SlotBinding : 单槽 name + text/src/href/alt + sources（贡献元素下标）
  FillResult  : mode/card/layout_mode + slots + used_element_indices + missing

--------------------------------------------------------------------------------
[4] 占用与通用工具（_claim … _iter_content）
--------------------------------------------------------------------------------
  _claim / _used_from_slots : 一元素一用的占用账本
  文本判别 : _is_allcaps_label / _is_metric_number / _is_image_md / …
  MD 解析  : _parse_md_link / _parse_md_image / _md_links_to_html
  块扫描  : _first_heading / _images（含段落内 ![]()）/ _iter_content

--------------------------------------------------------------------------------
[5] 各卡填槽实现（_fill_*）—— 主体
--------------------------------------------------------------------------------
  _fill_stat                 -> targetStatCard     (stat_metric)
  _fill_mistakes             -> mistakesCard       (mistakes_list)
  _fill_showcase_preview     -> showcaseCard       (preview 布局，窄槽)
  _fill_showcase_list        -> showcaseCard       (目录 li / 图谱 / 概念 / 通用列表)
  _fill_summary              -> summaryCard        (少元素有图 -> 大图槽)
  _fill_text                 -> textCard           (text_note / fallback_column)
  _fill_table                -> [table:commonStyle]
  _fill_service              -> commonStyleServiceList(Desc)
  _fill_paired               -> pairedImageTextCard
  _fill_hero                 -> heroCard           (图例多 metrics)
  _fill_markdown_passthrough -> __rawMarkdown__    (整块原文，不填组件槽)

--------------------------------------------------------------------------------
[6] 分派入口 rule_fill（文末）
--------------------------------------------------------------------------------
  mode -> 上表对应 _fill_*；未知 mode 回退 _fill_text(fallback_column)。

================================================================================
填槽总原则（所有 _fill_* 共用）
================================================================================
1. 一元素一用：_claim(used, idx)；同一 element 不跨槽复用
2. 正文槽例外：text_text / summary.text / 透传 markdown 可多源拼接
3. 不造假内容：无 icon/图就不写对应槽；缺必填记 missing_required
4. 禁止超长截断：_clip 只 strip；放不下的元素留给 validate.uncovered
5. 尽量用尽：吃不完 = 选错 mode 的训练硬信号（不是悄悄丢掉）

关键约定（来自 RL_env docs + mock 金标）：
- targetStatCard:
  · ALLCAPS 标题块：subtitle=顶栏；title=主文；text=数字；caption=单位标签
  · 命名指标块：title(+href)=名称；text=数字；caption=ALLCAPS；subtitle=说明；可选 preview
  · 与标题同名的重复段落丢弃；链接写在 title.href
- summaryCard: 少元素有图 -> topImage/preview 大图槽；短文进 text
- showcaseCard: 标题+可点大图 -> imageTextItem；概念卡可用 subtitle/title/text
- textCard: 页头短说明优先 text_subtitle；长段才进 text_text；勿塞图片 markdown
- heroCard: 图例多行 -> 多条 metrics（可无封面）
- mistakesCard: 可带 preview；item 的 text=掌握度、caption=Mistakes
- 禁止超长截断；一元素只用一次；text_text/summary.text 可多源
- 缺料留空；目录序号 icon 可由列表位次生成
"""


from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .modes import get_mode_spec
from .signals import _compact, _raw_text

try:
    from rl_train_legacy.tools.md_cut import _elements_to_block_text
except ImportError:  # pragma: no cover

    def _elements_to_block_text(elements: list[dict[str, Any]]) -> str:
        """降级：仅拼接可见文本。"""
        parts: list[str] = []
        for el in elements:
            t = _raw_text(el)
            if t:
                parts.append(t)
        return "\n\n".join(parts)


# =============================================================================
# [2] 常量与正则：形态识别 + 候选长度上限（不用于截断正文）
# =============================================================================

_PURE_NUMBER_RE = re.compile(r"^\d{1,6}(?::\d{2}){0,2}(?:\.\d+)?%?$")
_DURATION_RE = re.compile(r"^\d{1,2}:\d{2}(?::\d{2})?$")
_ALLCAPS_RE = re.compile(r"^[A-Z][A-Z0-9][A-Z0-9\s\-_/&.]{0,28}$")
_PERCENT_RE = re.compile(r"^(\d{1,3}(?:\.\d+)?)%\s*(?:mastery)?$", re.I)
_MASTER_Y_RE = re.compile(r"(\d{1,3}(?:\.\d+)?)\s*%\s*mastery", re.I)
_MISTAKES_RE = re.compile(r"(\d+)\s*mistakes?", re.I)
_IMG_MD_RE = re.compile(r"!\[.*?\]\([^)]+\)")
_MD_LINK_RE = re.compile(r"^\[([^\]]+)\]\(([^)]+)\)$")
_MD_LINK_ANY_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
_MD_IMG_RE = re.compile(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"([^\"]*)\")?\)")
_MD_LINKED_IMG_RE = re.compile(
    r"\[!\[([^\]]*)\]\(([^)\s]+)(?:\s+\"([^\"]*)\")?\)\]\(([^)\s]+)\)"
)
_HEADING = frozenset({f"h{i}" for i in range(1, 7)})
_TEXT_TYPES = frozenset({"paragraph", "focus_paragraph", "long_p", "quote"})
_ACTION_TYPES = frozenset({"button", "link", "a", "film"})
_LIST_ITEM_TYPES = frozenset({"li"})

_MAX_SUBTITLE = 40
_MAX_CAPTION = 48
_MAX_STAT_TITLE = 120
_MAX_SHOWCASE_ITEMS = 8
_MAX_MISTAKES_ITEMS = 8
_MAX_TEXT_SUBTITLE = 120


# =============================================================================
# [3] 数据结构：槽绑定 + 一次填槽结果
# =============================================================================


@dataclass
class SlotBinding:
    """单槽绑定。

    name     : 槽名（如 title / text_subtitle / imageTextItem-image）
    text/src/href/alt : 文本或媒体属性（渲染时写入 XML）
    sources  : 贡献本槽的块内元素下标（供 validate 算覆盖率 / 查复用）
    """

    name: str
    text: str = ""
    src: str = ""
    href: str = ""
    alt: str = ""
    attrs: dict[str, str] = field(default_factory=dict)
    sources: list[int] = field(default_factory=list)


def _used_from_slots(slots: list[SlotBinding]) -> list[int]:
    """汇总所有槽已占用的元素下标（去重排序）。"""
    return sorted({i for s in slots for i in s.sources})


def _claim(used: set[int], idx: int) -> bool:
    """占用元素；已占用或非法下标则失败。"""
    if idx < 0 or idx in used:
        return False
    used.add(idx)
    return True


@dataclass
class FillResult:
    """一次规则填槽的完整结果（validate / render / reward 都吃这个）。

    mode / card / layout_mode : 与 modes.ModeSpec 对齐
    slots                     : 有序槽列表（渲染顺序大致按此）
    used_element_indices      : 已消耗元素
    missing_required          : 规则自检缺料（如缺 title/数字），供 R_feas
    """

    mode: str
    card: str
    layout_mode: str
    slots: list[SlotBinding]
    used_element_indices: list[int] = field(default_factory=list)
    missing_required: list[str] = field(default_factory=list)


# =============================================================================
# [4] 通用工具：清洗 / 形态判别 / MD 解析 / 块扫描
# =============================================================================


def _clean(text: str, *_args: object, **_kwargs: object) -> str:
    """仅 strip 空白；保留全文，禁止超长截断。"""
    return (text or "").strip()


_clip = _clean


def _is_image_md(text: str) -> bool:
    """是否为 markdown 图片语法（不应塞进正文槽）。"""
    t = (text or "").strip()
    return t.startswith("![") or t.startswith("[![") or bool(_IMG_MD_RE.search(t))


def _parse_md_link(text: str) -> tuple[str, str]:
    """整段为 [label](href) 时返回 (label, href)；否则 (原文, \"\")。"""
    t = (text or "").strip()
    m = _MD_LINK_RE.match(t)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return t, ""


def _parse_md_image(text: str) -> dict[str, str] | None:
    """从段落文本解析 Markdown 图；支持 [![alt](src)](href)。"""
    t = (text or "").strip()
    if not t:
        return None
    m = _MD_LINKED_IMG_RE.search(t)
    if m:
        return {
            "alt": (m.group(1) or "").strip(),
            "src": (m.group(2) or "").strip(),
            "href": (m.group(4) or "").strip(),
        }
    m = _MD_IMG_RE.search(t)
    if m:
        return {
            "alt": (m.group(1) or "").strip(),
            "src": (m.group(2) or "").strip(),
            "href": "",
        }
    return None


def _md_links_to_html(text: str) -> str:
    """正文 [label](href) → <a>，对齐人工 text_text。"""

    def repl(m: re.Match[str]) -> str:
        label, href = m.group(1), m.group(2)
        if label.startswith("!"):
            return m.group(0)
        esc_href = href.replace("&", "&amp;").replace('"', "&quot;")
        return f'<a href="{esc_href}">{label}</a>'

    return _MD_LINK_ANY_RE.sub(repl, text or "")


def _is_allcaps_label(text: str) -> bool:
    """是否像 ALLCAPS 短标签（适合 caption / text_subtitle）。"""
    t = (text or "").strip()
    if not t or _is_image_md(t):
        return False
    compact = _compact(t)
    if _PURE_NUMBER_RE.match(compact) or _DURATION_RE.match(t):
        return False
    if len(t) > _MAX_SUBTITLE:
        return False
    return bool(_ALLCAPS_RE.match(t))


def _is_metric_number(text: str) -> bool:
    """是否为指标数字或时长（适合 targetStatCard.text）。"""
    t = (text or "").strip()
    compact = _compact(t)
    if not compact:
        return False
    if _DURATION_RE.match(t):
        return True
    if _PURE_NUMBER_RE.match(compact) and len(compact) <= 12:
        return True
    return False


def _is_skip_text(text: str) -> bool:
    """空文本或图片 markdown，填槽时跳过。"""
    return not text or _is_image_md(text)


def _looks_like_legend_line(text: str) -> bool:
    """是否像图例行（emoji/符号前缀 + 短标签）。"""
    t = (text or "").strip()
    if not t or len(t) > 48 or _is_image_md(t):
        return False
    if t[0].isalnum() or t[0] in {"$", "\\", "[", "(", "*", "_"}:
        return False
    return True


def _norm_key(text: str) -> str:
    """比较用：小写去空白。"""
    return _compact((text or "").lower())


def _first_heading(elements: list[dict[str, Any]]) -> tuple[int, str]:
    """返回块内第一个标题的 (下标, 文本)；没有则 (-1, 空串)。"""
    for i, el in enumerate(elements):
        if str(el.get("type", "")) in _HEADING:
            return i, _raw_text(el)
    return -1, ""


def _images(elements: list[dict[str, Any]]) -> list[tuple[int, dict[str, Any]]]:
    """收集可填图槽的 (下标, 图片 dict)。

    来源：真实 image/img/image_group，以及段落内 Markdown 图 ![](src)。
    """
    out: list[tuple[int, dict[str, Any]]] = []
    seen_src: set[str] = set()
    for i, el in enumerate(elements):
        t = str(el.get("type", ""))
        if t in {"image", "img"} and str(el.get("src") or "").strip():
            src = str(el.get("src") or "").strip()
            if src not in seen_src:
                seen_src.add(src)
                out.append((i, el))
        elif t == "image_group":
            for im in el.get("images") or []:
                if isinstance(im, dict) and str(im.get("src") or "").strip():
                    src = str(im.get("src") or "").strip()
                    if src not in seen_src:
                        seen_src.add(src)
                        out.append((i, im))
        else:
            parsed = _parse_md_image(_raw_text(el))
            if parsed and parsed.get("src"):
                src = parsed["src"]
                if src not in seen_src:
                    seen_src.add(src)
                    out.append((i, parsed))
    return out


def _iter_content(
    elements: list[dict[str, Any]],
    *,
    skip_indices: set[int] | None = None,
) -> list[tuple[int, str, str]]:
    """返回 (index, etype, text)，跳过空/图片 markdown。"""
    skip = skip_indices or set()
    rows: list[tuple[int, str, str]] = []
    for i, el in enumerate(elements):
        if i in skip:
            continue
        t = str(el.get("type", "") or "")
        if t in {"image", "img", "image_group", "hr"}:
            continue
        text = _raw_text(el)
        if t in _ACTION_TYPES:
            text = str(el.get("label") or text)
        if _is_skip_text(text) and t not in _ACTION_TYPES:
            continue
        rows.append((i, t, text.strip()))
    return rows


# =============================================================================
# [5.1] targetStatCard <- mode=stat_metric
# 人工形态:
#   A) ALLCAPS 顶栏(tager): subtitle=标签, title=主文, text=数字, caption=单位
#   B) 命名指标: title(+href), text=数字, caption=ALLCAPS, subtitle=说明, 可选 preview
# =============================================================================


def _fill_stat(elements: list[dict[str, Any]]) -> FillResult:
    """对齐人工：ALLCAPS 顶栏 / 命名指标(+href) / caption=单位 / subtitle=说明 / preview。"""
    used: set[int] = set()
    hi, heading_raw = _first_heading(elements)
    title_text, title_href = _parse_md_link(heading_raw)
    rows = _iter_content(elements)

    allcaps: list[tuple[int, str]] = []
    numbers: list[tuple[int, str]] = []
    phrases: list[tuple[int, str]] = []
    button_label = ""
    button_href = ""
    button_i = -1

    for i, t, text in rows:
        if t in _ACTION_TYPES and button_i < 0:
            button_label = _clip(text)
            button_href = str(elements[i].get("href") or "")
            button_i = i
            continue
        if t in _HEADING:
            continue
        if _is_metric_number(text):
            numbers.append((i, text))
        elif _is_allcaps_label(text):
            allcaps.append((i, text))
        else:
            phrases.append((i, text))

    subtitle = ""
    title = ""
    number = ""
    caption = ""
    src_sub: list[int] = []
    src_title: list[int] = []
    src_num: list[int] = []
    src_cap: list[int] = []

    heading_is_label = hi >= 0 and _is_allcaps_label(title_text)

    if heading_is_label and _claim(used, hi):
        # tager：subtitle=FOR MAGGIE，title=主文，caption=TOTAL PROBLEMS
        subtitle = title_text
        src_sub = [hi]
        if phrases and _claim(used, phrases[0][0]):
            title = phrases[0][1]
            src_title = [phrases[0][0]]
            phrases = phrases[1:]
        if numbers and _claim(used, numbers[0][0]):
            number = numbers[0][1]
            src_num = [numbers[0][0]]
        remain_caps = [(i, t) for i, t in allcaps if i not in used]
        if remain_caps and _claim(used, remain_caps[0][0]):
            caption = remain_caps[0][1]
            src_cap = [remain_caps[0][0]]
    else:
        # class_is_over / math_final：title(+href)，caption=ALLCAPS，subtitle=说明
        if hi >= 0 and _claim(used, hi):
            title = title_text
            src_title = [hi]
        elif phrases and _claim(used, phrases[0][0]):
            title = phrases[0][1]
            src_title = [phrases[0][0]]
            phrases = phrases[1:]

        title_key = _norm_key(title)
        kept: list[tuple[int, str]] = []
        for i, t in phrases:
            if title_key and _norm_key(t) == title_key:
                _claim(used, i)  # 吃掉同名重复行
                continue
            kept.append((i, t))
        phrases = kept

        if numbers and _claim(used, numbers[0][0]):
            number = numbers[0][1]
            src_num = [numbers[0][0]]

        remain_caps = [(i, t) for i, t in allcaps if i not in used]
        if remain_caps and _claim(used, remain_caps[0][0]):
            caption = remain_caps[0][1]
            src_cap = [remain_caps[0][0]]

        remain_phrases = [(i, t) for i, t in phrases if i not in used]
        if remain_phrases and _claim(used, remain_phrases[0][0]):
            subtitle = remain_phrases[0][1]
            src_sub = [remain_phrases[0][0]]

    slots: list[SlotBinding] = []
    # 槽顺序对齐人工：title → preview → text → caption → subtitle（命名块）
    # ALLCAPS 顶栏块：subtitle → title → text → caption
    pending: list[SlotBinding] = []
    if heading_is_label and subtitle:
        pending.append(SlotBinding("subtitle", text=_clip(subtitle), sources=src_sub))
    if title:
        pending.append(SlotBinding("title", text=_clip(title), href=title_href, sources=src_title))

    imgs = _images(elements)
    if imgs:
        i, im = imgs[0]
        if _claim(used, i):
            pending.append(
                SlotBinding(
                    "preview",
                    src=str(im.get("src") or ""),
                    alt=_clip(str(im.get("alt") or "")),
                    href=str(im.get("href") or ""),
                    sources=[i],
                )
            )

    if number:
        pending.append(SlotBinding("text", text=number.strip(), sources=src_num))
    if caption:
        pending.append(SlotBinding("caption", text=_clip(caption), sources=src_cap))
    if not heading_is_label and subtitle:
        pending.append(SlotBinding("subtitle", text=_clip(subtitle), sources=src_sub))
    if button_label and button_i >= 0 and _claim(used, button_i):
        pending.append(SlotBinding("button", text=button_label, href=button_href, sources=[button_i]))
    slots = pending

    missing = []
    if not title:
        missing.append("title")
    if not number:
        missing.append("text")
    return FillResult(
        "stat_metric",
        "targetStatCard",
        "default",
        slots,
        sorted(used),
        missing,
    )


# =============================================================================
# [5.2] mistakesCard <- mode=mistakes_list
# 顶层 title + 可选 preview；每小节 -> mistakesCardItem_{sev}_{field}
# sev 按掌握度: <40 error / <55 warning / 否则 normal
# =============================================================================


def _parse_mastery(text: str) -> float | None:
    """从文本解析掌握度百分比；失败返回 None。"""
    m = _PERCENT_RE.match(text.strip()) or _MASTER_Y_RE.search(text)
    if not m:
        return None
    try:
        return float(m.group(1))
    except (ValueError, IndexError):
        return None


def _fill_mistakes(elements: list[dict[str, Any]]) -> FillResult:
    """填 mistakesCard：标题 + 可选 preview + 按掌握度分 severity 的条目。"""
    slots: list[SlotBinding] = []
    used: set[int] = set()
    hi, title = _first_heading(elements)
    if hi >= 0 and _claim(used, hi):
        slots.append(SlotBinding("title", text=_clip(title), sources=[hi]))

    imgs = _images(elements)
    if imgs:
        i, im = imgs[0]
        if _claim(used, i):
            slots.append(
                SlotBinding(
                    "preview",
                    src=str(im.get("src") or ""),
                    alt=_clip(str(im.get("alt") or "")),
                    href=str(im.get("href") or ""),
                    sources=[i],
                )
            )

    items: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    for i, el in enumerate(elements):
        if i in used:
            continue
        t = str(el.get("type", ""))
        text = _raw_text(el)
        if t in {"image", "img", "image_group"} or _is_skip_text(text):
            continue
        if t in _HEADING:
            if cur and cur.get("title"):
                items.append(cur)
            cur = {
                "title": text,
                "text": "",
                "caption": "",
                "mastery": 100.0,
                "_title_i": i,
                "_text_i": -1,
                "_cap_i": -1,
            }
            continue
        if cur is None:
            continue
        mastery = _parse_mastery(text)
        if mastery is not None or "mastery" in text.lower():
            if cur["_text_i"] < 0:
                cur["text"] = (
                    text
                    if "mastery" in text.lower()
                    else f"{text} Mastery"
                    if _PERCENT_RE.match(text.strip())
                    else text
                )
                if mastery is not None:
                    cur["mastery"] = mastery
                elif _PERCENT_RE.match(text.strip()):
                    cur["mastery"] = float(_PERCENT_RE.match(text.strip()).group(1))  # type: ignore
                    cur["text"] = f"{text.strip()} Mastery"
                cur["_text_i"] = i
        elif _MISTAKES_RE.search(text):
            if cur["_cap_i"] < 0:
                cur["caption"] = text
                cur["_cap_i"] = i
        elif not cur["text"] and len(_compact(text)) <= 40 and cur["_text_i"] < 0:
            cur["text"] = text
            cur["_text_i"] = i
        elif not cur["caption"] and len(_compact(text)) <= 40 and cur["_cap_i"] < 0:
            cur["caption"] = text
            cur["_cap_i"] = i
    if cur and cur.get("title"):
        items.append(cur)

    items = items[:_MAX_MISTAKES_ITEMS]
    items_sorted = sorted(items, key=lambda x: float(x.get("mastery", 100)))
    for item in items_sorted:
        mval = float(item.get("mastery", 100))
        if mval < 40:
            sev = "error"
        elif mval < 55:
            sev = "warning"
        else:
            sev = "normal"

        ti = int(item.get("_title_i", -1))
        if item.get("title") and _claim(used, ti):
            slots.append(
                SlotBinding(f"mistakesCardItem_{sev}_title", text=_clip(item["title"]), sources=[ti])
            )
        xi = int(item.get("_text_i", -1))
        if item.get("text") and _claim(used, xi):
            slots.append(
                SlotBinding(f"mistakesCardItem_{sev}_text", text=_clip(item["text"]), sources=[xi])
            )
        ci = int(item.get("_cap_i", -1))
        if item.get("caption") and _claim(used, ci):
            slots.append(
                SlotBinding(
                    f"mistakesCardItem_{sev}_caption", text=_clip(item["caption"]), sources=[ci]
                )
            )

    missing = []
    if not title and hi < 0:
        missing.append("title")
    if not items:
        missing.append("mistakesCardItem")
    return FillResult("mistakes_list", "mistakesCard", "with_title", slots, sorted(used), missing)


# =============================================================================
# [5.3] showcaseCard <- showcase_preview | showcase_list
# preview: 仅 title/preview/caption（与中间区互斥）
# list 分支: ①多项li ②标题+单图 ③概念卡无图 ④通用列表/图文
# =============================================================================


def _fill_showcase_preview(elements: list[dict[str, Any]]) -> FillResult:
    """previewMode：仅 title / preview / caption（RL_env 硬互斥）。"""
    slots: list[SlotBinding] = []
    used: set[int] = set()
    hi, title_raw = _first_heading(elements)
    title, title_href = _parse_md_link(title_raw)
    if hi >= 0 and _claim(used, hi):
        slots.append(SlotBinding("title", text=_clip(title), href=title_href, sources=[hi]))

    imgs = _images(elements)
    if imgs:
        i, im = imgs[0]
        if _claim(used, i):
            slots.append(
                SlotBinding(
                    "preview",
                    src=str(im.get("src") or ""),
                    alt=_clip(str(im.get("alt") or "")),
                    href=str(im.get("href") or title_href),
                    sources=[i],
                )
            )

    for i, t, text in _iter_content(elements, skip_indices=set(used)):
        if t in _HEADING or t in _ACTION_TYPES:
            continue
        if _is_allcaps_label(text) or len(_compact(text)) <= _MAX_CAPTION:
            if _claim(used, i):
                slots.append(SlotBinding("caption", text=_clip(text), sources=[i]))
            break

    missing = []
    if not any(s.name == "title" for s in slots):
        missing.append("title")
    if not any(s.name == "preview" for s in slots):
        missing.append("preview")
    return FillResult("showcase_preview", "showcaseCard", "preview", slots, sorted(used), missing)


def _fill_showcase_list(elements: list[dict[str, Any]]) -> FillResult:
    """默认布局：目录 li / 可点大图 imageTextItem / 概念卡 subtitle+title+text。"""
    slots: list[SlotBinding] = []
    used: set[int] = set()
    hi, title_raw = _first_heading(elements)
    title, title_href = _parse_md_link(title_raw)

    lis = [(i, el) for i, el in enumerate(elements) if str(el.get("type", "")) in _LIST_ITEM_TYPES]
    imgs = _images(elements)

    # --- 有序目录：title + 多条 commonListItem（icon=序号）---
    if len(lis) >= 2:
        if hi >= 0 and _claim(used, hi):
            slots.append(SlotBinding("title", text=_clip(title), href=title_href, sources=[hi]))
        for n, (i, el) in enumerate(lis[:_MAX_SHOWCASE_ITEMS], start=1):
            if not _claim(used, i):
                continue
            item_title = _raw_text(el)
            slots.append(SlotBinding("commonListItem-icon", text=str(n), sources=[]))
            slots.append(
                SlotBinding(
                    "commonListItem-title",
                    text=_clip(item_title),
                    href=str(el.get("href") or ""),
                    sources=[i],
                )
            )
        missing = ["title"] if not any(s.name == "title" for s in slots) else []
        return FillResult("showcase_list", "showcaseCard", "default", slots, sorted(used), missing)

    # --- 标题 + 单图（知识图谱）：title + imageTextItem ---
    if hi >= 0 and imgs and len(elements) <= 4:
        if _claim(used, hi):
            slots.append(SlotBinding("title", text=_clip(title), href=title_href, sources=[hi]))
        i, im = imgs[0]
        if _claim(used, i):
            slots.append(
                SlotBinding(
                    "imageTextItem-image",
                    src=str(im.get("src") or ""),
                    alt=_clip(str(im.get("alt") or title)),
                    href=str(im.get("href") or title_href),
                    sources=[i],
                )
            )
        # 吃掉残留短标签
        for i2, t, text in _iter_content(elements, skip_indices=set(used)):
            if t in _HEADING:
                continue
            if len(_compact(text)) <= _MAX_CAPTION and _claim(used, i2):
                if not any(s.name == "subtitle" for s in slots) and _is_allcaps_label(text):
                    slots.append(SlotBinding("subtitle", text=_clip(text), sources=[i2]))
                elif not any(s.name == "caption" for s in slots):
                    slots.append(SlotBinding("caption", text=_clip(text), sources=[i2]))
        missing = ["title"] if not any(s.name == "title" for s in slots) else []
        return FillResult("showcase_list", "showcaseCard", "default", slots, sorted(used), missing)

    # --- 概念卡：ALLCAPS 标签 + 标题 + 正文（可无图）---
    allcaps_i = -1
    allcaps_t = ""
    body_parts: list[tuple[int, str]] = []
    for i, t, text in _iter_content(elements, skip_indices=set(used)):
        if t in _HEADING:
            continue
        if _is_allcaps_label(text) and allcaps_i < 0:
            allcaps_i, allcaps_t = i, text
        else:
            body_parts.append((i, text))

    if hi >= 0 and (allcaps_i >= 0 or body_parts) and not imgs:
        # 次级标题作 title，块首 heading 若 ALLCAPS 则作 subtitle
        if _is_allcaps_label(title) and body_parts:
            if _claim(used, hi):
                slots.append(SlotBinding("subtitle", text=_clip(title), sources=[hi]))
            # 用第一段短句？保持 title 从 allcaps 后的结构
        elif _claim(used, hi):
            slots.append(SlotBinding("title", text=_clip(title), href=title_href, sources=[hi]))
        if allcaps_i >= 0 and _claim(used, allcaps_i):
            if not any(s.name == "subtitle" for s in slots):
                slots.append(SlotBinding("subtitle", text=_clip(allcaps_t), sources=[allcaps_i]))
            elif not any(s.name == "title" for s in slots):
                slots.append(SlotBinding("title", text=_clip(allcaps_t), sources=[allcaps_i]))
        # 若还没有 title，用第一个非标签短语
        if not any(s.name == "title" for s in slots) and body_parts:
            i, text = body_parts[0]
            if len(_compact(text)) <= _MAX_STAT_TITLE and _claim(used, i):
                slots.append(SlotBinding("title", text=_clip(text), sources=[i]))
                body_parts = body_parts[1:]
        text_bits: list[str] = []
        text_src: list[int] = []
        for i, text in body_parts:
            if _claim(used, i):
                text_bits.append(text)
                text_src.append(i)
        if text_bits:
            slots.append(SlotBinding("text", text=_clean("\n\n".join(text_bits)), sources=text_src))
        missing = ["title"] if not any(s.name == "title" for s in slots) else []
        return FillResult("showcase_list", "showcaseCard", "default", slots, sorted(used), missing)

    # --- 通用：原列表/图文条目逻辑 ---
    if hi >= 0 and _claim(used, hi):
        slots.append(SlotBinding("title", text=_clip(title), href=title_href, sources=[hi]))

    item_n = 0
    pending_icon = ""
    pending_icon_i = -1
    pending_text = ""
    pending_text_i = -1

    def _flush_list_item(*, title_text: str, href: str, title_i: int) -> None:
        """把 pending icon/text 与当前标题冲刷成一条 commonListItem。"""
        nonlocal item_n, pending_icon, pending_icon_i, pending_text, pending_text_i
        if pending_icon and pending_icon_i >= 0 and _claim(used, pending_icon_i):
            slots.append(
                SlotBinding("commonListItem-icon", text=pending_icon, sources=[pending_icon_i])
            )
            pending_icon = ""
            pending_icon_i = -1
        slots.append(
            SlotBinding(
                "commonListItem-title",
                text=_clip(title_text),
                href=href,
                sources=[title_i],
            )
        )
        if pending_text and pending_text_i >= 0 and _claim(used, pending_text_i):
            slots.append(
                SlotBinding(
                    "commonListItem-text",
                    text=_clip(pending_text),
                    sources=[pending_text_i],
                )
            )
            pending_text = ""
            pending_text_i = -1
        item_n += 1

    for i, el in enumerate(elements):
        if item_n >= _MAX_SHOWCASE_ITEMS:
            break
        if i in used:
            continue
        t = str(el.get("type", ""))
        text = _raw_text(el)
        if t in {"image", "img"} and str(el.get("src") or "").strip():
            if not _claim(used, i):
                continue
            slots.append(
                SlotBinding(
                    "imageTextItem-image",
                    src=str(el.get("src") or ""),
                    alt=_clip(str(el.get("alt") or "")),
                    href=str(el.get("href") or ""),
                    sources=[i],
                )
            )
            item_n += 1
        elif t == "icon":
            pending_icon = text or ""
            pending_icon_i = i
        elif t in _ACTION_TYPES or t == "film":
            if not _claim(used, i):
                continue
            _flush_list_item(
                title_text=str(el.get("label") or text),
                href=str(el.get("href") or ""),
                title_i=i,
            )
        elif t in _TEXT_TYPES and text and not _is_skip_text(text):
            compact = _compact(text)
            if _is_allcaps_label(text) or (
                len(compact) <= 36 and not any(s.name == "subtitle" for s in slots)
            ):
                if (
                    not any(s.name == "subtitle" for s in slots)
                    and len(compact) <= _MAX_SUBTITLE
                    and _claim(used, i)
                ):
                    slots.append(SlotBinding("subtitle", text=_clip(text), sources=[i]))
                elif not any(s.name == "caption" for s in slots) and _claim(used, i):
                    slots.append(SlotBinding("caption", text=_clip(text), sources=[i]))
            elif item_n > 0 and any(s.name.endswith("-title") for s in slots[-3:]) and _claim(used, i):
                slots.append(SlotBinding("commonListItem-text", text=_clip(text), sources=[i]))
            elif pending_text_i < 0:
                pending_text = text
                pending_text_i = i
            elif item_n < _MAX_SHOWCASE_ITEMS and _claim(used, i):
                slots.append(SlotBinding("commonListItem-title", text=_clip(text), sources=[i]))
                item_n += 1

    if pending_text_i >= 0 and pending_text_i not in used and item_n < _MAX_SHOWCASE_ITEMS:
        if _claim(used, pending_text_i):
            slots.append(
                SlotBinding(
                    "commonListItem-title",
                    text=_clip(pending_text),
                    sources=[pending_text_i],
                )
            )
            item_n += 1

    missing = ["title"] if not any(s.name == "title" for s in slots) else []
    return FillResult("showcase_list", "showcaseCard", "default", slots, sorted(used), missing)


# =============================================================================
# [5.4-5.10] summary / text / table / service / paired / hero / passthrough
# =============================================================================


def _fill_summary(elements: list[dict[str, Any]]) -> FillResult:
    """summaryCard：少元素有图走大图槽；短文案->text；可选 commitWide。

    topImage vs preview：元素少/文案短 -> topImage；多句说明 -> preview。
    """
    slots: list[SlotBinding] = []
    used: set[int] = set()
    hi, title_raw = _first_heading(elements)
    title, title_href = _parse_md_link(title_raw)
    if hi >= 0 and _claim(used, hi):
        slots.append(SlotBinding("title", text=_clip(title), href=title_href, sources=[hi]))

    imgs = _images(elements)
    body_candidates: list[tuple[int, str]] = []
    for i, t, text in _iter_content(elements, skip_indices=set(used)):
        if t in _HEADING:
            continue
        if t in _ACTION_TYPES:
            continue
        body_candidates.append((i, text))

    # 人工习惯：元素少 / 文案短 → topImage；有实质说明句 → preview
    use_top = True
    if body_candidates:
        longest = max(len(_compact(t)) for _, t in body_candidates)
        if longest > 48 or len(body_candidates) >= 2:
            use_top = False

    if imgs:
        i, im = imgs[0]
        if _claim(used, i):
            slot_name = "topImage" if use_top else "preview"
            slots.append(
                SlotBinding(
                    slot_name,
                    src=str(im.get("src") or ""),
                    alt=_clip(str(im.get("alt") or "")),
                    href=str(im.get("href") or ""),
                    sources=[i],
                )
            )

    for i, t, text in _iter_content(elements, skip_indices=set(used)):
        if t in _HEADING:
            continue
        if t in _ACTION_TYPES:
            if _claim(used, i) and not any(s.name in {"commit", "commitWide"} for s in slots):
                slots.append(
                    SlotBinding(
                        "commitWide",
                        text=_clip(text),
                        href=str(elements[i].get("href") or ""),
                        sources=[i],
                    )
                )
            continue

    body_parts: list[str] = []
    body_sources: list[int] = []
    for i, text in body_candidates:
        if i in used:
            continue
        if not _claim(used, i):
            continue
        # ALLCAPS 短标签也可进 text（QUICK REFERENCE CARD）
        body_parts.append(text)
        body_sources.append(i)

    if body_parts:
        joined = "\n\n".join(body_parts)
        # 多句合并时，人工常把「Allowed Inputs」与公式放同一 text
        if len(body_parts) >= 2 and all(len(_compact(p)) <= 80 for p in body_parts):
            joined = " ".join(body_parts)
        slots.append(SlotBinding("text", text=_clean(joined), sources=body_sources))

    # 仅有图+图注、无 heading 时允许缺 title（软）
    missing = []
    if not any(s.name == "title" for s in slots) and not imgs:
        missing.append("title")
    return FillResult("summary_visual", "summaryCard", "default", slots, sorted(used), missing)


def _fill_text(elements: list[dict[str, Any]], mode: str = "text_note") -> FillResult:
    """textCard：页头短说明→text_subtitle；ALLCAPS→subtitle；长文→text_text。

    特殊：第二句若是 ⏱/短注且首句较长 → subtitle=短注、text=长文（CORE DEFINITION）。
    图片无槽可放：不吃，留给 uncovered（选卡不当信号）。
    """
    slots: list[SlotBinding] = []
    used: set[int] = set()
    hi, title_raw = _first_heading(elements)
    title, _ = _parse_md_link(title_raw)
    if hi >= 0 and _claim(used, hi):
        slots.append(SlotBinding("text_title", text=_clip(title), sources=[hi]))

    sub = ""
    body: list[str] = []
    body_sources: list[int] = []
    n_text_elems = sum(
        1
        for i, el in enumerate(elements)
        if i != hi
        and str(el.get("type", "")) in _TEXT_TYPES | _HEADING
        and not _is_skip_text(_raw_text(el))
    )

    for i, el in enumerate(elements):
        if i in used:
            continue
        t = str(el.get("type", ""))
        if t in {"image", "img", "image_group"}:
            continue
        text = _raw_text(el)
        if _is_skip_text(text) and t not in _ACTION_TYPES | {"math", "code"}:
            continue
        if t in _HEADING and not sub:
            if _claim(used, i):
                sub = text
                slots.append(SlotBinding("text_subtitle", text=_clip(sub), sources=[i]))
        elif t in _ACTION_TYPES:
            if any(s.name == "cta" for s in slots):
                continue
            if _claim(used, i):
                slots.append(
                    SlotBinding(
                        "cta",
                        text=_clip(str(el.get("label") or text)),
                        href=str(el.get("href") or ""),
                        sources=[i],
                    )
                )
        elif _is_allcaps_label(text) and not sub and t in _TEXT_TYPES:
            if _claim(used, i):
                sub = text
                slots.append(SlotBinding("text_subtitle", text=_clip(sub), sources=[i]))
        elif t in {"math", "code"} or (text and t in _TEXT_TYPES | _HEADING):
            cleaned = _IMG_MD_RE.sub("", text).strip()
            if not cleaned:
                continue
            # 页头：标题+唯一短/中说明句 → subtitle（Room 401 / Guest List）
            if (
                not sub
                and not body
                and n_text_elems == 1
                and len(elements) <= 3
                and t in _TEXT_TYPES
                and len(_compact(cleaned)) <= 160
            ):
                if _claim(used, i):
                    sub = cleaned
                    slots.append(SlotBinding("text_subtitle", text=_clip(sub), sources=[i]))
                continue
            if (
                not sub
                and not body
                and n_text_elems <= 2
                and len(_compact(cleaned)) <= 72
                and t in _TEXT_TYPES
                and not cleaned.startswith("⏱")
            ):
                if _claim(used, i):
                    sub = cleaned
                    slots.append(SlotBinding("text_subtitle", text=_clip(sub), sources=[i]))
                continue
            if _claim(used, i):
                body.append(_md_links_to_html(cleaned))
                body_sources.append(i)

    # 若第二句是 ⏱/短注、第一句是正文：subtitle=短注，text=长文（人工 CORE DEFINITION）
    if not sub and len(body) >= 2:
        first, last = body[0], body[-1]
        if (
            len(_compact(last)) <= 72
            and (last.startswith("⏱") or _is_allcaps_label(last))
            and len(_compact(first)) > 72
        ):
            note = body.pop()
            note_src = [body_sources.pop()]
            sub = note
            slots.append(SlotBinding("text_subtitle", text=_clip(sub), sources=note_src))

    if body:
        joined = "\n\n".join(body)
        slots.append(SlotBinding("text_text", text=_clean(joined), sources=body_sources))

    missing = ["text_title"] if not any(s.name == "text_title" for s in slots) else []
    layout = "fallback" if mode == "fallback_column" else "default"
    return FillResult(mode, "textCard", layout, slots, sorted(used), missing)


def _fill_table(elements: list[dict[str, Any]]) -> FillResult:
    """填表格卡片：可选 title + table 内容。"""
    slots: list[SlotBinding] = []
    used: set[int] = set()
    hi, title = _first_heading(elements)
    if hi >= 0 and _claim(used, hi):
        slots.append(SlotBinding("title", text=_clip(title), sources=[hi]))
    for i, el in enumerate(elements):
        if str(el.get("type", "")) == "table" and _claim(used, i):
            content = str(el.get("content") or el.get("text") or "| table |")
            slots.append(SlotBinding("table", text=content, sources=[i]))
            break
    missing = []
    if not any(s.name == "table" for s in slots):
        missing.append("table")
    return FillResult("table_block", "[table:commonStyle]", "default", slots, sorted(used), missing)


def _fill_service(elements: list[dict[str, Any]]) -> FillResult:
    """服务行：优先 li→icon 序号+title；否则 icon/heading/desc。

    多 li 应由 showcase_list 承接；此处单卡只完整填第一条。
    有 desc → commonStyleServiceListDesc；仅 icon+title → commonStyleServiceList。
    """
    slots: list[SlotBinding] = []
    used: set[int] = set()
    lis = [(i, el) for i, el in enumerate(elements) if str(el.get("type", "")) in _LIST_ITEM_TYPES]
    if lis:
        # 单卡只吃第一条（多 li 应由 showcase_list 承接）；仍覆盖 heading
        hi, title = _first_heading(elements)
        if hi >= 0:
            _claim(used, hi)
        i, el = lis[0]
        if _claim(used, i):
            slots.append(SlotBinding("icon", text="1", sources=[]))
            slots.append(SlotBinding("title", text=_clip(_raw_text(el)), sources=[i]))
        for j, _el in lis[1:]:
            _claim(used, j)
        missing = ["title"] if not any(s.name == "title" for s in slots) else []
        return FillResult(
            "service_row", "commonStyleServiceList", "default", slots, sorted(used), missing
        )

    for i, el in enumerate(elements):
        if i in used:
            continue
        t = str(el.get("type", ""))
        text = _raw_text(el)
        if t == "icon" and not any(s.name == "icon" for s in slots):
            if _claim(used, i):
                slots.append(SlotBinding("icon", text=text or "1", sources=[i]))
        elif (t in _HEADING or t in _ACTION_TYPES) and not any(s.name == "title" for s in slots):
            if _claim(used, i):
                slots.append(
                    SlotBinding(
                        "title",
                        text=_clip(str(el.get("label") or text)),
                        href=str(el.get("href") or ""),
                        sources=[i],
                    )
                )
        elif (
            text
            and not _is_skip_text(text)
            and not any(s.name == "desc" for s in slots)
            and _claim(used, i)
        ):
            slots.append(SlotBinding("desc", text=_clip(text), sources=[i]))
    missing = ["title"] if not any(s.name == "title" for s in slots) else []
    card = "commonStyleServiceListDesc" if any(s.name == "desc" for s in slots) else "commonStyleServiceList"
    return FillResult("service_row", card, "default", slots, sorted(used), missing)


def _fill_paired(elements: list[dict[str, Any]]) -> FillResult:
    """pairedImageTextCard：一元素一槽；缺料留空并记 missing。"""
    slots: list[SlotBinding] = []
    used: set[int] = set()

    hi, title = _first_heading(elements)
    if hi >= 0 and _claim(used, hi):
        slots.append(SlotBinding("title", text=_clip(title), sources=[hi]))

    texts = [
        (i, text)
        for i, t, text in _iter_content(elements, skip_indices=set(used))
        if t in _TEXT_TYPES
    ]

    if texts:
        i, text = texts[0]
        if _claim(used, i):
            slots.append(SlotBinding("content", text=_clip(text), sources=[i]))
            texts = [(j, t) for j, t in texts[1:] if j != i]

    img_slots = ("primary_image", "secondary_image")
    taken = 0
    group_claimed: set[int] = set()
    for i, im in _images(elements):
        if taken >= 2:
            break
        et = str(elements[i].get("type", ""))
        if et == "image_group":
            if i in group_claimed:
                slots.append(
                    SlotBinding(
                        img_slots[taken],
                        src=str(im.get("src") or ""),
                        alt=str(im.get("alt") or ""),
                        sources=[],
                    )
                )
                taken += 1
                continue
            if not _claim(used, i):
                continue
            group_claimed.add(i)
            slots.append(
                SlotBinding(
                    img_slots[taken],
                    src=str(im.get("src") or ""),
                    alt=str(im.get("alt") or ""),
                    sources=[i],
                )
            )
            taken += 1
            continue
        if not _claim(used, i):
            continue
        slots.append(
            SlotBinding(
                img_slots[taken],
                src=str(im.get("src") or ""),
                alt=str(im.get("alt") or ""),
                sources=[i],
            )
        )
        taken += 1

    side_slots = ("primary_title", "primary_body", "secondary_title", "secondary_body")
    for name in side_slots:
        remain = [(j, t) for j, t in texts if j not in used]
        if not remain:
            break
        i, text = remain[0]
        if _claim(used, i):
            slots.append(SlotBinding(name, text=_clean(text), sources=[i]))
            texts = [(j, t) for j, t in texts if j != i]

    missing = []
    have = {s.name for s in slots}
    if "title" not in have:
        missing.append("title")
    if "primary_image" not in have:
        missing.append("primary_image")
    if "secondary_image" not in have:
        missing.append("secondary_image")
    return FillResult("paired_media", "pairedImageTextCard", "default", slots, sorted(used), missing)


def _fill_hero(elements: list[dict[str, Any]]) -> FillResult:
    """heroCard：标题 + 多行 metrics（图例）；可选封面/CTA。metrics 可重复。"""
    slots: list[SlotBinding] = []
    used: set[int] = set()
    hi, title = _first_heading(elements)
    if hi >= 0 and _claim(used, hi):
        slots.append(SlotBinding("title", text=_clip(title), sources=[hi]))

    imgs = _images(elements)
    if imgs:
        i, im = imgs[0]
        if _claim(used, i):
            slots.append(
                SlotBinding(
                    "cover_image",
                    src=str(im.get("src") or ""),
                    alt=str(im.get("alt") or ""),
                    sources=[i],
                )
            )

    for i, t, text in _iter_content(elements, skip_indices=set(used)):
        if t in _HEADING:
            if not any(s.name == "subtitle" for s in slots) and _claim(used, i):
                slots.append(SlotBinding("subtitle", text=_clip(text), sources=[i]))
            continue
        if t in _ACTION_TYPES:
            name = "cta_primary" if not any(s.name == "cta_primary" for s in slots) else "cta_secondary"
            if name == "cta_secondary" and any(s.name == "cta_secondary" for s in slots):
                continue
            if _claim(used, i):
                slots.append(
                    SlotBinding(
                        name,
                        text=_clip(text),
                        href=str(elements[i].get("href") or ""),
                        sources=[i],
                    )
                )
            continue
        if t in _TEXT_TYPES and (_looks_like_legend_line(text) or len(_compact(text)) <= 48):
            if _claim(used, i):
                slots.append(SlotBinding("metrics", text=_clip(text), sources=[i]))

    missing = ["title"] if not any(s.name == "title" for s in slots) else []
    return FillResult("hero_block", "heroCard", "default", slots, sorted(used), missing)


def _fill_markdown_passthrough(elements: list[dict[str, Any]]) -> FillResult:
    """空白透传：还原块内原始 Markdown，占满全部可覆盖元素。

    不填任何 Slab 组件槽；render 时直接输出原文挂到父 column（layout_mode=bare）。
    用于笔记/引用/多小节+图等硬塞会 uncovered 的块。
    """
    raw = _elements_to_block_text(elements).strip()
    skip = frozenset({"hr", "separator", "blank", "whitespace"})
    sources = [i for i, el in enumerate(elements) if str(el.get("type", "") or "") not in skip]
    slots: list[SlotBinding] = []
    missing: list[str] = []
    if raw:
        slots.append(SlotBinding("markdown", text=raw, sources=sources))
    else:
        missing.append("markdown")
    return FillResult(
        "markdown_passthrough",
        "__rawMarkdown__",
        "bare",
        slots,
        _used_from_slots(slots),
        missing,
    )


# =============================================================================
# [6] 对外入口：按 mode 分派（env / demo / 对比脚本只应调用此函数）
# =============================================================================


def rule_fill(mode: str, elements: list[dict[str, Any]]) -> FillResult:
    """按 mode 分派到对应规则填槽函数。

    映射表见模块 docstring [5]；未知 mode -> textCard fallback。
    注意：本函数不选 mode，只填槽；选 mode 在 modes.rule_select_mode / 策略网络。
    """
    spec = get_mode_spec(mode)
    if mode == "stat_metric":
        return _fill_stat(elements)
    if mode == "mistakes_list":
        return _fill_mistakes(elements)
    if mode == "showcase_preview":
        return _fill_showcase_preview(elements)
    if mode == "showcase_list":
        return _fill_showcase_list(elements)
    if mode == "summary_visual":
        return _fill_summary(elements)
    if mode == "table_block":
        return _fill_table(elements)
    if mode == "service_row":
        return _fill_service(elements)
    if mode == "paired_media":
        return _fill_paired(elements)
    if mode == "hero_block":
        return _fill_hero(elements)
    if mode == "markdown_passthrough":
        return _fill_markdown_passthrough(elements)
    if mode in {"text_note", "fallback_column"}:
        return _fill_text(elements, mode=mode)
    result = _fill_text(elements, mode="fallback_column")
    result.mode = mode
    result.card = spec.card
    return result

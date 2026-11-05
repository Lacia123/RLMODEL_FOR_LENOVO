"""块级结构信号 + 填槽可行性。"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from typing import Any, Mapping

# --- 文本模式正则（用于 extract_block_signals 第一遍扫描）---
_PURE_NUMBER_RE = re.compile(r"^\d{1,6}(?::\d{2}){0,2}(?:\.\d+)?%?$")  # 42 / 85% / 1:30
_DURATION_RE = re.compile(r"^\d{1,2}:\d{2}(?::\d{2})?$")
_ALLCAPS_RE = re.compile(r"^[A-Z][A-Z0-9][A-Z0-9\s\-_/&.]{0,28}$")  # TOTAL QUESTIONS
_METRIC_RE = re.compile(
    r"\d{1,3}(?:\.\d+)?%\s*mastery|\d+\s*mistakes?|\bmastery\b|\bmistakes?\b",
    re.I,
)  # 85% mastery / 3 mistakes
_PERCENT_RE = re.compile(r"^\d{1,3}(?:\.\d+)?%$")  # 独立 85%
# 嵌在 paragraph 里的 Markdown 图（md_cut 常不拆成 image 节点）
_MD_IMG_RE = re.compile(r"!\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_MD_LINKED_IMG_RE = re.compile(
    r"\[!\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)\]\(([^)\s]+)\)"
)
_HEADING = frozenset({f"h{i}" for i in range(1, 7)})
_TEXT = frozenset({"paragraph", "focus_paragraph", "long_p", "quote"})
_LIST = frozenset({"ul", "ol", "li"})
_ACTION = frozenset({"button", "link", "a"})


def _text_has_md_image(text: str) -> bool:
    """段落文本是否含 Markdown 图片语法。"""
    t = (text or "").strip()
    return bool(_MD_IMG_RE.search(t) or _MD_LINKED_IMG_RE.search(t))


def _looks_like_legend_line(text: str) -> bool:
    """是否像图例行（emoji/符号前缀 + 短标签）。"""
    t = (text or "").strip()
    if not t or len(t) > 48:
        return False
    if t[0].isalnum() or t[0] in {"$", "\\", "[", "(", "*"}:
        return False
    return True


def _raw_text(el: Mapping[str, Any]) -> str:
    """从元素字典取出用于信号判断的原始文本。"""
    if str(el.get("type", "")) == "topology":
        return str(el.get("title") or el.get("text") or "").strip()
    return str(el.get("text") or el.get("content") or el.get("label") or "").strip()


def _compact(text: str) -> str:
    """去掉空白与 markdown 强调符号，便于长度/数字匹配。"""
    return re.sub(r"[\s`*_~]+", "", text)


@dataclass(frozen=True, slots=True)
class BlockSignals:
    """块级结构信号与填槽可行性标志。

    由 extract_block_signals 产出，供 obs 编码、action_mask、规则选 mode、奖励 fit 等使用。
    不含文本 embedding，全是可解释的计数/布尔/分桶特征。
    """

    type_counts: dict[str, int]  # 各 md 元素 type 出现次数（原始 Counter）
    n_elements: int  # 块内元素总数
    n_heading: int  # h1–h6 合计
    n_text: int  # paragraph / focus_paragraph / long_p / quote 合计
    n_list: int  # ul / ol 合计
    n_image: int  # image + img + image_group 合计
    n_film: int
    n_button: int  # button / link / a 合计
    n_table: int
    n_chart: int
    n_topology: int
    n_icon: int
    n_code: int
    n_math: int
    n_short_phrase: int  # 压缩后长度 ≤36 的短句数量（常用于 stat 副标签）
    has_long_text: bool  # 含 long_p 或单段压缩后 >180 字
    has_pure_number: bool  # 含纯数字/时长/百分比数字（如 42、85%、1:30）
    has_allcaps_label: bool  # 含 ALLCAPS 英文短标签（如 TOTAL QUESTIONS）
    has_metric_phrase: bool  # 含 mastery/mistakes 等 metric 短语
    has_percent: bool  # 含独立百分比 token（如 85%）
    has_preview_image: bool  # 含有效 src 的图片或 image_group
    text_len_bucket: int  # 块文本长度分桶：0 短 / 1 中 / 2 长
    can_fill_stat: bool  # 启发式：适合 targetStatCard
    can_fill_mistakes: bool  # 启发式：适合 mistakesCard
    can_fill_table: bool  # 含 table 或 chart 元素
    content_risk_long: bool  # 内容偏长，stat/preview 等窄卡易 uncovered
    joined_text_len: int  # 块内全部文本压缩后字符总长

    @property
    def has_media(self) -> bool:
        """块内是否含图片或视频。"""
        return self.n_image > 0 or self.n_film > 0


def extract_block_signals(elements: list[dict[str, Any]]) -> BlockSignals:
    """扫描块内元素，汇总类型计数、文本特征与填槽可行性。

    输入 elements 来自 md_cut 分块后的单个 block（list[dict]）。
    输出 BlockSignals 会被用于：
      - features.build_block_features → RL obs
      - modes.action_mask → 屏蔽明显不可行的 mode
      - modes.rule_select_mode → 规则基线 / 可选伪 gold
      - reward._fit_reward → 与规则 mode 对比

    不做 mode 决策，只做「这块长什么样、像哪种卡」的结构化描述。
    """
    counts: Counter[str] = Counter()
    # --- 第一遍扫描：逐元素累积文本/类型特征 ---
    short_n = 0  # 短句计数（≤36 字，stat 卡 subtitle/caption 候选）
    has_long = False
    has_pure_number = False
    has_allcaps = False
    has_metric = False
    has_percent = False
    has_preview_image = False
    joined_len = 0  # 块内文本总长度（压缩后）

    n_md_image = 0
    n_legend_line = 0
    for el in elements:
        etype = str(el.get("type", "") or "")
        counts[etype] += 1
        text = _raw_text(el)
        compact = _compact(text)  # 去空白/强调，便于数字与长度匹配

        if text:
            joined_len += len(compact)
        # 短句：可能是 stat 顶栏标签、caption 等（纯图 markdown 不计）
        if compact and len(compact) <= 36 and not _text_has_md_image(text):
            short_n += 1
        # 长文：按实际长度判断；long_p 仅在足够长时算长文（避免短 meta 句误触发透传）
        if len(compact) > 180 or (etype == "long_p" and len(compact) > 120):
            has_long = True
        # 纯数字/时长/百分数字（targetStatCard.text 候选）
        if compact and (
            _PURE_NUMBER_RE.match(compact) or (_DURATION_RE.match(text.strip()) if text else False)
        ):
            has_pure_number = True
        # ALLCAPS 标签（stat caption / text_subtitle 候选）
        if (
            text
            and _ALLCAPS_RE.match(text.strip())
            and not _PURE_NUMBER_RE.match(compact)
            and not _text_has_md_image(text)
        ):
            has_allcaps = True
        # mastery / mistakes 等 metric 关键词（mistakesCard 信号）
        if text and _METRIC_RE.search(text):
            has_metric = True
        # 独立百分比 token（如 "85%"）
        if compact and _PERCENT_RE.match(compact):
            has_percent = True
        # 可预览图片：真实 image 节点 + 段落内 Markdown 图
        if etype in {"image", "img"} and str(el.get("src") or "").strip():
            has_preview_image = True
        if etype == "image_group":
            has_preview_image = True
        if text and _text_has_md_image(text):
            has_preview_image = True
            n_md_image += 1
        if text and _looks_like_legend_line(text) and etype in _TEXT:
            n_legend_line += 1

    # --- 第二遍：由 type_counts 聚合常用计数 ---
    n_heading = sum(counts[t] for t in _HEADING)
    n_text = sum(counts[t] for t in _TEXT)
    n_list = sum(counts[t] for t in _LIST)
    n_button = sum(counts[t] for t in _ACTION)
    n_image = (
        counts.get("image", 0)
        + counts.get("img", 0)
        + counts.get("image_group", 0)
        + n_md_image
    )
    # 供 rule_select 使用（写入 type_counts，不改 BlockSignals 字段维）
    counts["_md_image"] = n_md_image
    counts["_legend_line"] = n_legend_line
    counts["_li"] = counts.get("li", 0)

    # --- 填槽可行性启发式（对齐 exam_prep + 人工 mock）---
    mistake_heads = sum(1 for el in elements if str(el.get("type", "")) in _HEADING)
    # mistakesCard：多小节标题 + 掌握度/错题数；或单标题下同时有 % 与 metric 短语
    # 允许配 1 张图（人工 Weak Spots 有 preview）
    can_mistakes = (
        mistake_heads >= 2
        and (has_metric or has_percent)
        and n_image <= 2
        and not has_long
    ) or (n_heading >= 1 and has_metric and has_percent and n_image <= 2)

    # targetStatCard：短块 + 有数字 + (标题+标签) 或 (ALLCAPS+多个短句)
    # 允许段落内配图（人工 math_final 指标卡带 preview）
    can_stat = (
        has_pure_number
        and not has_long
        and len(elements) <= 10
        and n_image <= 1
        and (
            (n_heading >= 1 and (has_allcaps or short_n >= 2))
            or (has_allcaps and short_n >= 2)
        )
    )
    can_table = counts.get("table", 0) > 0 or counts.get("chart", 0) > 0

    # 文本长度分桶 → obs 标量 + content_risk_long（mask 会 ban stat/preview）
    # 嵌图 markdown 本身很长但不算「笔记长文」
    effective_len = max(0, joined_len - n_md_image * 40)
    if effective_len >= 400 or has_long or counts.get("math", 0) >= 2:
        text_bucket = 2  # 长：笔记/公式块
    elif effective_len >= 80:
        text_bucket = 1  # 中
    else:
        text_bucket = 0  # 短：指标/标签块

    content_risk_long = text_bucket >= 2 or (has_long and effective_len > 200)

    return BlockSignals(
        type_counts=dict(counts),
        n_elements=len(elements),
        n_heading=n_heading,
        n_text=n_text,
        n_list=n_list,
        n_image=n_image,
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
        has_pure_number=has_pure_number,
        has_allcaps_label=has_allcaps,
        has_metric_phrase=has_metric,
        has_percent=has_percent,
        has_preview_image=has_preview_image,
        text_len_bucket=text_bucket,
        can_fill_stat=can_stat,
        can_fill_mistakes=can_mistakes,
        can_fill_table=can_table,
        content_risk_long=content_risk_long,
        joined_text_len=joined_len,
    )

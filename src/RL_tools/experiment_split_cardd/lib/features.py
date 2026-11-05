"""
位置 i 上的窗口特征 -> 定长 float 向量（可读、可复现）。
"""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List

# 上下文窗口半径:
# 1 表示 [m1, cur, p1]
# 2 表示 [m2, m1, cur, p1, p2]
CONTEXT_RADIUS = 5

# 与 tools2 常见类型对齐；未见类型归到 __other__
KNOWN_TYPES: List[str] = [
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
    "icon",
    "image",
    "link",
    "button",
    "ul",
    "ol",
    "table",
    "chart",
    "math",
    "__other__",
]


def _type_bucket(t: str) -> str:
    t = (t or "").strip().lower()
    return t if t in KNOWN_TYPES else "__other__"


def _heading_level(t: str) -> int:
    t = (t or "").strip().lower()
    if len(t) == 2 and t[0] == "h" and t[1].isdigit():
        return int(t[1])
    return 0


def _content_len_no_space(el: Dict[str, Any]) -> int:
    c = (el.get("content", "") or "").strip()
    return len(re.sub(r"\s+", "", c))


def _text(el: Dict[str, Any]) -> str:
    return str(el.get("content", "") or "").strip().lower()


def _keyword_hit_count(text: str, words: List[str]) -> int:
    return sum(1 for w in words if w in text)


SEMANTIC_WORDS: Dict[str, List[str]] = {
    # 常见结构语义信号：编号/步骤/章节切换
    "kw_structure": ["第", "步骤", "阶段", "部分", "章节", "总结", "结论", "附录"],
    # 常见建议/推荐语义
    "kw_recommend": ["推荐", "建议", "优点", "亮点", "适合", "首选", "top", "精选"],
    # 常见趋势/分析语义
    "kw_analysis": ["分析", "趋势", "对比", "同比", "环比", "增长", "下降", "原因"],
    # 常见行动/执行语义
    "kw_action": ["计划", "执行", "方案", "策略", "优化", "落地", "推进", "排期"],
}


def feature_names() -> List[str]:
    """返回固定顺序的特征名，需与 build_feature_vector 严格一一对应。"""
    names: List[str] = []
    slots: List[str] = []
    for off in range(-CONTEXT_RADIUS, CONTEXT_RADIUS + 1):
        if off < 0:
            slots.append(f"m{abs(off)}")
        elif off == 0:
            slots.append("0")
        else:
            slots.append(f"p{off}")
    for slot in slots:
        for kt in KNOWN_TYPES:
            names.append(f"type_{slot}_{kt}")
    names.extend(
        [
            "log_len_cur",
            "is_heading_cur",
            "level_cur",
            "is_heading_m1",
            "level_m1",
            "level_drop_from_m1",
            "pos_ratio",
            # 语义特征（当前/前一项）：
            # 1) 关键词命中计数
            "sem_cur_structure_hits",
            "sem_cur_recommend_hits",
            "sem_cur_analysis_hits",
            "sem_cur_action_hits",
            "sem_m1_structure_hits",
            "sem_m1_recommend_hits",
            "sem_m1_analysis_hits",
            "sem_m1_action_hits",
            # 2) 文本形态信号
            "sem_cur_has_percent",
            "sem_cur_has_colon",
            "sem_cur_has_question",
            "sem_cur_has_number",
            "bias",
        ]
    )
    return names


def build_feature_vector(i: int, elements: List[Dict[str, Any]]) -> List[float]:
    """构造位置 i 的局部窗口特征（m1, cur, p1 + 数值特征）。"""
    n = len(elements)
    names = feature_names()
    cur = elements[i] if 0 <= i < n else {}

    def get_elem(pos: int) -> Dict[str, Any]:
        if 0 <= pos < n:
            return elements[pos]
        return {}

    def one_hot(t: str) -> List[float]:
        b = _type_bucket(str(t or ""))
        return [1.0 if b == kt else 0.0 for kt in KNOWN_TYPES]

    vec: List[float] = []
    for off in range(-CONTEXT_RADIUS, CONTEXT_RADIUS + 1):
        e = get_elem(i + off)
        vec.extend(one_hot(e.get("type", "")))

    log_len = math.log1p(_content_len_no_space(cur))
    lv_cur = _heading_level(str(cur.get("type", "")))
    m1 = get_elem(i - 1)
    lv_m1 = _heading_level(str(m1.get("type", "")))
    cur_text = _text(cur)
    m1_text = _text(m1)
    vec.extend(
        [
            log_len,
            1.0 if lv_cur else 0.0,
            float(lv_cur),
            1.0 if lv_m1 else 0.0,
            float(lv_m1),
            float(lv_m1 - lv_cur) if lv_m1 and lv_cur else 0.0,
            float(i) / float(max(n - 1, 1)),
            float(_keyword_hit_count(cur_text, SEMANTIC_WORDS["kw_structure"])),
            float(_keyword_hit_count(cur_text, SEMANTIC_WORDS["kw_recommend"])),
            float(_keyword_hit_count(cur_text, SEMANTIC_WORDS["kw_analysis"])),
            float(_keyword_hit_count(cur_text, SEMANTIC_WORDS["kw_action"])),
            float(_keyword_hit_count(m1_text, SEMANTIC_WORDS["kw_structure"])),
            float(_keyword_hit_count(m1_text, SEMANTIC_WORDS["kw_recommend"])),
            float(_keyword_hit_count(m1_text, SEMANTIC_WORDS["kw_analysis"])),
            float(_keyword_hit_count(m1_text, SEMANTIC_WORDS["kw_action"])),
            1.0 if "%" in cur_text else 0.0,
            1.0 if ("：" in cur_text or ":" in cur_text) else 0.0,
            1.0 if ("?" in cur_text or "？" in cur_text) else 0.0,
            1.0 if re.search(r"\d", cur_text) else 0.0,
            1.0,
        ]
    )
    # 维度保护：防止特征工程调整后训练/推理 silent mismatch。
    if len(vec) != len(names):
        raise RuntimeError("特征维度与 feature_names 不一致")
    return vec

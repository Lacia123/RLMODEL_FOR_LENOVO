"""
文件说明:
- 渲染与回写模块，负责把 Step1/Step2/Step3 的结构化结果重新映射回 Markdown 文本。
- 提供渲染序列构造、group 对齐、标签回填三类能力。

输入:
- 原始 Markdown 文件路径。
- 分组结果、标签分配结果、标准元素序列。

输出:
- `render_seq`、grouped Markdown、带 card 标签的最终 Markdown。

引用说明:
- 直接依赖: `markdown_parser.py`、`grouping.py`。
- 主要被引用: `pipeline.py`、`assignment_rule.py`。
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

from . import markdown_parser
from .grouping import to_json_element


def normalize_expected_token(token):
    t = str(token).strip().lower()
    if "parag" in t:
        return "paragraph"
    return t


def token_match(expected, actual):
    exp = normalize_expected_token(expected)
    act = str(actual).strip().lower()
    if exp == "paragraph":
        return act in {"paragraph", "focus_paragraph", "long_p"}
    return exp == act


def parse_content_to_line(el: Dict[str, Any]) -> str:
    return el.get("markdown", "")


def element_to_raw_text(el: Dict[str, Any]) -> str:
    el_type = str(el.get("type") or "")
    if el_type in {"ul", "ol"}:
        return "\n".join(el.get("items", []) or []).strip()
    if el_type == "image":
        return f"alt:{el.get('alt', '')}, src:{el.get('src', '')}".strip()
    if el_type in {"link", "button"}:
        return f"label:{el.get('label', '')}, href:{el.get('href', '')}".strip()
    if el_type == "chart":
        chart_type = str(el.get("chart_type", "") or "").strip()
        title = str(el.get("title", "") or "").strip()
        content = str(el.get("content", "") or "").strip()
        if chart_type and title:
            head = f"[chart:{chart_type}|{title}]"
        elif chart_type:
            head = f"[chart:{chart_type}]"
        elif title:
            head = f"[chart|{title}]"
        else:
            head = "[chart]"
        return f"{head}\n{content}".strip() if content else head
    return str(el.get("content", "") or "").strip()


def raw_to_markdown_block(raw_el: Dict[str, Any], json_el: Dict[str, Any]) -> str:
    t = json_el.get("type")

    if t in {"paragraph", "focus_paragraph", "quote", "code", "icon"}:
        return (raw_el.get("text", "") or raw_el.get("content", "")).strip()

    if t in {"h1", "h2", "h3", "h4", "h5", "h6"}:
        text = (raw_el.get("text", "") or raw_el.get("content", "")).strip()
        level = int(t[1])
        return f"{'#' * level} {text}".strip()

    if t == "image":
        alt = raw_el.get("alt", "") or ""
        src = raw_el.get("src", "") or ""
        return f"![{alt}]({src})"

    if t in {"link", "button"}:
        label = raw_el.get("label", "") or ""
        href = raw_el.get("href", "") or ""
        return f"[{label}]({href})"

    if t == "ul":
        return "\n".join([f"- {x}" for x in (raw_el.get("items", []) or [])])

    if t == "ol":
        return "\n".join([f"{i + 1}. {x}" for i, x in enumerate(raw_el.get("items", []) or [])])

    if t == "chart":
        chart_type = (raw_el.get("chart_type", "") or "").strip()
        title = (raw_el.get("title", "") or "").strip()
        content = (raw_el.get("content", "") or json_el.get("content", "")).strip()
        header = ""
        if chart_type and title:
            header = f"[chart:{chart_type}|{title}]"
        elif chart_type:
            header = f"[chart:{chart_type}]"
        elif title:
            header = f"[chart|{title}]"
        if header:
            return f"{header}\n{content}".strip()
        return content

    if t in {"table", "math"}:
        return (raw_el.get("content", "") or json_el.get("content", "")).strip()

    return (raw_el.get("text", "") or raw_el.get("content", "") or json_el.get("content", "")).strip()


def build_render_seq(file_path: str) -> List[Dict[str, str]]:
    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read()
    raw_elements = markdown_parser.markdown_to_elements(content)

    seq = []
    for el in raw_elements:
        el_type = el.get("type")
        if el_type in ["br", "newline", "hr"]:
            continue
        el_text = (el.get("text", "") or el.get("content", "")).strip()
        if el_text == "---":
            continue
        json_el = to_json_element(el)
        seq.append({"type": json_el["type"], "markdown": raw_to_markdown_block(el, json_el)})
    return seq


def item_to_pattern(item) -> Tuple[List[str], str | None]:
    def is_card_pack(node):
        return (
            isinstance(node, list)
            and len(node) == 2
            and isinstance(node[0], list)
            and isinstance(node[1], list)
            and len(node[1]) == 1
            and isinstance(node[1][0], str)
        )

    def flatten_pattern(items):
        flat = []
        for it in items:
            if is_card_pack(it):
                flat.extend(it[0])
            elif isinstance(it, str):
                flat.append(it)
            elif isinstance(it, list) and all(isinstance(x, str) for x in it):
                flat.extend(it)
            else:
                flat.append(str(it))
        return flat

    if isinstance(item, str):
        return [item], None
    if is_card_pack(item):
        return item[0], item[1][0]
    if isinstance(item, list):
        return flatten_pattern(item), None
    return [str(item)], None


def find_match_start(seq, start: int, pattern: List[str]) -> int:
    n = len(seq)
    m = len(pattern)
    for s in range(start, min(n, start + 8)):
        if s + m > n:
            break
        ok = True
        for k in range(m):
            if not token_match(pattern[k], seq[s + k]["type"]):
                ok = False
                break
        if ok:
            return s
    return start


def render_grouped_text(seq, grouped_result) -> str:
    lines = []
    p = 0
    for item in grouped_result:
        pattern, card_name = item_to_pattern(item)
        s = find_match_start(seq, p, pattern)
        if s > p:
            for i in range(p, s):
                lines.append(parse_content_to_line(seq[i]))
        p = s
        chunk = []
        for k in range(len(pattern)):
            if p + k < len(seq):
                chunk.append(parse_content_to_line(seq[p + k]))
        p += len(pattern)
        if card_name:
            lines.append(f"<{card_name}>")
            lines.extend(chunk)
            lines.append(f"</{card_name}>")
        elif isinstance(item, list):
            lines.append("<group>")
            lines.extend(chunk)
            lines.append("</group>")
        else:
            lines.extend(chunk)
    while p < len(seq):
        lines.append(parse_content_to_line(seq[p]))
        p += 1
    return "\n".join(lines) + "\n"


def render_with_assignments(seq, grouped_result, assigned_tags) -> str:
    lines = []
    p = 0
    group_idx = 0
    for item in grouped_result:
        pattern, card_name = item_to_pattern(item)
        s = find_match_start(seq, p, pattern)
        if s > p:
            for i in range(p, s):
                lines.append(parse_content_to_line(seq[i]))
        p = s
        chunk = []
        for k in range(len(pattern)):
            if p + k < len(seq):
                chunk.append(parse_content_to_line(seq[p + k]))
        p += len(pattern)
        if card_name:
            lines.append(f"<{card_name}>")
            lines.extend(chunk)
            lines.append(f"</{card_name}>")
        elif isinstance(item, list):
            tag = assigned_tags[group_idx] if group_idx < len(assigned_tags) else None
            if tag:
                lines.append(f"<{tag}>")
                lines.extend(chunk)
                lines.append(f"</{tag}>")
            else:
                lines.append("<group>")
                lines.extend(chunk)
                lines.append("</group>")
            group_idx += 1
        else:
            lines.extend(chunk)
    while p < len(seq):
        lines.append(parse_content_to_line(seq[p]))
        p += 1
    return "\n".join(lines) + "\n"


def render_blocks_json(type_seq, element_seq, grouped_result) -> Dict[str, Any]:
    # 输出结构对齐目标格式: {"blocks": [[[{"type": "...", "raw_text": "..."}]]]}
    seq = [{"type": t} for t in type_seq]
    blocks: List[List[List[Dict[str, str]]]] = []
    p = 0
    for item in grouped_result:
        pattern, card_name = item_to_pattern(item)
        s = find_match_start(seq, p, pattern)
        if s > p:
            p = s
        chunk_items: List[Dict[str, str]] = []
        for k in range(len(pattern)):
            idx = p + k
            if idx >= len(element_seq):
                continue
            el = element_seq[idx] or {}
            chunk_items.append(
                {
                    "type": str(el.get("type") or ""),
                    "raw_text": element_to_raw_text(el),
                }
            )
        p += len(pattern)
        # Step3 的主要分块来源是 grouped_result 中的 list 片段；
        # 同时保留固定 card 包，避免结构信息丢失。
        if isinstance(item, list) or card_name:
            blocks.append([chunk_items])
    return {"blocks": blocks}

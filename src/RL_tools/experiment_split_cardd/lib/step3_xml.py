"""
将 Step3 标注 XML 切成有序 segment，逻辑对齐 assignment_rule.get_group_lib 中的 parse_xml_segments。
"""

from __future__ import annotations

from typing import List, Tuple

from tools2.card_xml import TAG_RE, strip_card_tag_lines, strip_layout_lines


def _normalize_segment_lines(lines: List[str]) -> List[str]:
    out: List[str] = []
    prev_blank = False
    for line in lines:
        s = (line or "").rstrip()
        is_blank = s.strip() == ""
        if is_blank:
            if prev_blank:
                continue
            prev_blank = True
            out.append("")
        else:
            prev_blank = False
            out.append(s)
    while out and out[0] == "":
        out.pop(0)
    while out and out[-1] == "":
        out.pop()
    return out


def _is_card_like(tag_name: str) -> bool:
    lower = (tag_name or "").lower()
    return lower.startswith("card:") or ("card" in lower)


def split_step3_xml_to_tagged_segments(xml_text: str) -> List[Tuple[str, List[str]]]:
    """
    返回 [(tag, lines), ...]。
    tag 为 card 标签名或 "none"；lines 为该区间的原始行（card 内仍含标签行，后续再 strip）。
    """
    lines = strip_layout_lines(xml_text.splitlines())
    segments: List[Tuple[str, List[str]]] = []
    outside_buf: List[str] = []
    inside_buf: List[str] = []
    in_card = False
    card_tag = "none"
    depth = 0

    def flush_outside() -> None:
        nonlocal outside_buf
        cleaned = _normalize_segment_lines(outside_buf)
        if cleaned:
            segments.append(("none", cleaned))
        outside_buf = []

    def flush_inside() -> None:
        nonlocal inside_buf, card_tag
        cleaned = _normalize_segment_lines(inside_buf)
        if cleaned:
            segments.append((card_tag or "none", cleaned))
        inside_buf = []
        card_tag = "none"

    for line in lines:
        tags = TAG_RE.findall(line)
        if not in_card:
            opened = False
            for slash, name in tags:
                if not slash and _is_card_like(name):
                    flush_outside()
                    in_card = True
                    card_tag = name
                    inside_buf = [line]
                    depth = 0
                    for s, _ in tags:
                        depth += -1 if s else 1
                    if depth == 0:
                        flush_inside()
                        in_card = False
                    opened = True
                    break
            if not opened:
                outside_buf.append(line)
        else:
            inside_buf.append(line)
            for s, _ in tags:
                depth += -1 if s else 1
            if depth == 0:
                flush_inside()
                in_card = False
    if in_card and inside_buf:
        flush_inside()
    if outside_buf:
        flush_outside()
    return segments


def segment_to_markdown_lines(tag: str, seg_lines: List[str]) -> List[str]:
    """与 group_lib 一致：card 段去掉标签行；none 段保留。"""
    if tag != "none":
        return strip_card_tag_lines(seg_lines)
    return list(seg_lines)


def segment_to_markdown_text(tag: str, seg_lines: List[str]) -> str:
    lines = segment_to_markdown_lines(tag, seg_lines)
    lines = _normalize_segment_lines(lines)
    return "\n".join(lines).strip()

"""
单文档：segment 序列 -> 拼接 element_seq 与 boundary 标签。
"""

from __future__ import annotations

from typing import Any, Dict, List

from tools2.parser import parse_markdown_text_with_types

from .step3_xml import segment_to_markdown_text, split_step3_xml_to_tagged_segments


def build_document_record(xml_path: str, xml_text: str) -> Dict[str, Any]:
    """
    返回 dict:
    - source_file: 文件名
    - full_markdown: 各 segment markdown 用双换行拼接，供规则基线 parse
    - element_seq, type_seq, boundary: 对齐长度
    """
    # segment 粒度与 Step3 card 边界一致，用于恢复监督标签。
    segs = split_step3_xml_to_tagged_segments(xml_text)
    all_elements: List[Dict] = []
    all_types: List[str] = []
    boundary: List[int] = []
    md_parts: List[str] = []

    for tag, seg_lines in segs:
        md = segment_to_markdown_text(tag, seg_lines)
        if not md:
            continue
        md_parts.append(md)
        types_i, elems_i = parse_markdown_text_with_types(md)
        if not elems_i:
            continue
        n = len(elems_i)
        # 每个 segment 的第一个元素定义为边界起点。
        boundary.extend([1] + [0] * (n - 1))
        all_elements.extend(elems_i)
        all_types.extend(types_i)

    full_md = "\n\n".join(md_parts).strip()
    return {
        "source_file": xml_path.replace("\\", "/").split("/")[-1],
        "full_markdown": full_md,
        "type_seq": all_types,
        "element_seq": all_elements,
        "boundary": boundary,
    }


def assert_alignment(rec: Dict[str, Any]) -> None:
    """校验训练记录的关键字段是否严格对齐。"""
    n = len(rec["element_seq"])
    if len(rec["boundary"]) != n or len(rec["type_seq"]) != n:
        raise ValueError("type_seq / element_seq / boundary 长度不一致")
    if n and rec["boundary"][0] != 1:
        raise ValueError("首元素必须为边界 1")

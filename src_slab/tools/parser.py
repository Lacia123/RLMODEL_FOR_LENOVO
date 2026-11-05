"""
Markdown 解析公共入口。

职责:
- 调用 ``markdown_parser.markdown_to_elements()`` 做语法级拆元素
  （含 focus_paragraph / long_p / button / film 等派生，无二次 normalize）
- 过滤分隔符等噪声元素（如 ``hr``）
- 输出 ``type_seq`` + ``element_seq`` 供下游分块/分组使用

推荐调用::

    from src_slab.tools.parser import parse_markdown_text_with_types

    type_seq, element_seq = parse_markdown_text_with_types(md_text)
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

try:
    from . import markdown_parser
    from .element_types import SKIPPED_PARSE_TYPES
except ImportError:
    # 支持直接运行本文件时的路径回退
    _ROOT = Path(__file__).resolve().parents[2]
    if str(_ROOT) not in sys.path:
        sys.path.insert(0, str(_ROOT))
    from src_slab.tools import markdown_parser
    from src_slab.tools.element_types import SKIPPED_PARSE_TYPES


def _should_skip_raw_element(el: dict[str, Any]) -> bool:
    """过滤不参与元素序列的原始节点。"""
    el_type = str(el.get("type", ""))
    if el_type in SKIPPED_PARSE_TYPES:
        return True
    # 兼容内容为 --- 的 hr 变体
    el_text = (el.get("text", "") or el.get("content", "")).strip()
    return el_text == "---"


def parse_markdown_text_with_types(markdown_text: str) -> tuple[list[str], list[dict[str, Any]]]:
    """
    将 Markdown 文本解析为类型序列与元素序列。

    返回:
        type_seq: 与 element_seq 等长的类型名列表
        element_seq: 解析元素列表（字段约定见 element_types.PARSE_ELEMENT_SPECS）
    """
    raw_elements = markdown_parser.markdown_to_elements(markdown_text)
    element_seq: list[dict[str, Any]] = []
    type_seq: list[str] = []
    for el in raw_elements:
        if _should_skip_raw_element(el):
            continue
        element_seq.append(el)
        type_seq.append(str(el["type"]))
    return type_seq, element_seq


def parse_markdown_text(markdown_text: str) -> list[dict[str, Any]]:
    """仅返回元素序列，不含并行 type_seq。"""
    _, element_seq = parse_markdown_text_with_types(markdown_text)
    return element_seq


def parse_markdown_file_with_types(file_path: str) -> tuple[list[str], list[dict[str, Any]]]:
    """从文件路径读取 Markdown 并解析。"""
    with open(file_path, encoding="utf-8") as f:
        return parse_markdown_text_with_types(f.read())


def parse_markdown_file(file_path: str) -> list[dict[str, Any]]:
    """从文件路径读取 Markdown，仅返回元素序列。"""
    _, element_seq = parse_markdown_file_with_types(file_path)
    return element_seq

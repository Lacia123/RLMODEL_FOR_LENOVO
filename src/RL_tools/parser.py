"""
文件说明:
- Step1/2 上游解析公共层，负责把原始 Markdown 文本直接转换为标准元素序列。
- 与 `grouping.py` 配合，完成分组前的标准化准备，并对外隐藏 raw element 细节。

输入:
- Markdown 文本或 Markdown 文件路径。

输出:
- 标准元素序列（`element_seq`）以及配套类型序列（`type_seq`）。

引用说明:
- 直接依赖: `markdown_parser.py`、`grouping.py`。
- 主要被引用: `pipeline.py`、`assignment_model.py`。
"""

from __future__ import annotations

from typing import Dict, List, Tuple

from . import markdown_parser
from .grouping import to_json_element


def _should_skip_raw_element(el: Dict) -> bool:
    el_type = el.get("type")
    if el_type in ["br", "newline", "hr"]:
        return True
    el_text = (el.get("text", "") or el.get("content", "")).strip()
    return el_text == "---"


def parse_markdown_text_with_types(markdown_text: str) -> Tuple[List[str], List[Dict]]:
    """
    直接接收原始 Markdown 文本，输出:
    - type_seq: 标准元素类型序列
    - element_seq: 标准元素序列（包含自定义元素类型）
    """
    raw_elements = markdown_parser.markdown_to_elements(markdown_text)
    element_seq = []
    type_seq = []
    for el in raw_elements:
        if _should_skip_raw_element(el):
            continue
        json_el = to_json_element(el)
        element_seq.append(json_el)
        type_seq.append(json_el["type"])
    return type_seq, element_seq


def parse_markdown_text(markdown_text: str) -> List[Dict]:
    """
    直接接收原始 Markdown 文本，输出标准元素序列。
    这是 tools2 对外推荐的元素处理入口。
    """
    _, element_seq = parse_markdown_text_with_types(markdown_text)
    return element_seq


def parse_markdown_file_with_types(file_path: str) -> Tuple[List[str], List[Dict]]:
    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read()
    return parse_markdown_text_with_types(content)


def parse_markdown_file(file_path: str) -> List[Dict]:
    """
    从 Markdown 文件路径直接输出标准元素序列。
    """
    _, element_seq = parse_markdown_file_with_types(file_path)
    return element_seq


# 兼容旧命名：供现有 pipeline/模型代码平滑复用
def build_sequences_from_text(markdown_text: str) -> Tuple[List[str], List[Dict]]:
    return parse_markdown_text_with_types(markdown_text)


def build_sequences(file_path: str) -> Tuple[List[str], List[Dict]]:
    return parse_markdown_file_with_types(file_path)

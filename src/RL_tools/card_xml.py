"""
文件说明:
- XML card 解析公共层，负责扫描 `card_xml` 文件、清理布局标签、抽取 card 片段。
- 只处理与 Step3 直接相关的 card 解析与文本规范化逻辑。

输入:
- XML 文本或 XML 目录路径。

输出:
- card 片段列表、规范化文本、遍历后的 XML 文件路径列表。

引用说明:
- 直接依赖: `re`、`runtime.py`。
- 主要被引用: `assignment_rule.py`、`assignment_model.py`。
"""

from __future__ import annotations

import os
import re
from typing import Dict, List

from .runtime import iter_xml_files


TAG_RE = re.compile(r"<\s*(/?)\s*([A-Za-z0-9:_-]+)")
LAYOUT_TAG_RE = re.compile(r"^</?layout:[^>]+>$")
TAG_LINE_RE = re.compile(r"^<[^>]+>$")


def is_card_tag(tag_name: str) -> bool:
    lower = tag_name.lower()
    return lower.startswith("card:") or ("card" in lower)


def strip_layout_lines(lines: List[str]) -> List[str]:
    cleaned = []
    for line in lines:
        check = line.strip()
        if LAYOUT_TAG_RE.match(check):
            continue
        cleaned.append(line.rstrip("\n"))
    return cleaned


def strip_card_tag_lines(lines: List[str]) -> List[str]:
    out = []
    for line in lines:
        s = line.strip()
        if TAG_LINE_RE.match(s):
            continue
        out.append(line)
    return out


def parse_cards(xml_text: str) -> List[Dict[str, List[str]]]:
    lines = strip_layout_lines(xml_text.splitlines())
    cards = []
    current = []
    card_tag = None
    depth = 0
    for line in lines:
        if not line:
            if current:
                current.append(line)
            continue
        tags = TAG_RE.findall(line)
        if not current:
            for slash, name in tags:
                if not slash and is_card_tag(name):
                    current = [line]
                    card_tag = name
                    depth = 0
                    for s, _ in tags:
                        depth += -1 if s else 1
                    if depth == 0:
                        cards.append({"tag": card_tag, "lines": current})
                        current = []
                        card_tag = None
                    break
        else:
            current.append(line)
            for s, _ in tags:
                depth += -1 if s else 1
            if depth == 0 and card_tag:
                cards.append({"tag": card_tag, "lines": current})
                current = []
                card_tag = None
    if current and card_tag:
        cards.append({"tag": card_tag, "lines": current})
    return cards


def normalize_text(text: str) -> str:
    t = re.sub(r"<[^>]+>", " ", text)
    t = re.sub(r"^[#>\-\d\.\s]+", "", t, flags=re.MULTILINE)
    t = re.sub(r"\s+", "", t).lower()
    t = re.sub(r"[^\w\u4e00-\u9fff]+", "", t)
    return t


def load_xml_cards(xml_dir: str):
    cards = []
    for path in sorted(iter_xml_files(xml_dir)):
        with open(path, "r", encoding="utf-8") as f:
            xml_text = f.read()
        cards.extend(parse_cards(xml_text))
    return cards

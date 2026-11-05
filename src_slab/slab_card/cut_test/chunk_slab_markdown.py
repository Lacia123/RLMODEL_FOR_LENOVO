from __future__ import annotations

"""
按固定知识文章模板把 Markdown 分块为 Slab 新组件稿。

目标：
1. 输入是已经遵守固定格式的知识型 Markdown。
2. 先按文章结构分块，不对块内部做元素类型决策。
3. 再调用 tools2 的 card 分类模型，只给每个结构块分配 card_type。
4. 输出为“外层 card 标签 + 原始 Markdown 块内容”的结果。
"""

import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


SECTION_NAMES = {
    "内容概述",
    "核心思路",
    "AI 提炼重点",
    "易错陷阱",
    "知识关联",
    "学习建议",
}

INPUT_MARKDOWN = """
# 傅里叶变换

## 内容概述
傅里叶变换是信号处理与数学分析中的基础工具，用来描述“时间/空间信号如何分解为不同频率成分”。它的核心意义是把复杂信号从原始域转换到频域，从而更容易分析结构与规律。

在工程、图像处理、音频分析和通信系统中都非常重要，因为很多问题在频域下会变得更简单，比如滤波、压缩和特征提取。

## 核心思路
1. 本质是“分解思想”，把一个复杂函数表示为多个不同频率的正弦波叠加，每个频率对应一个权重，这个权重就是频谱信息。

2. 通过积分变换实现域转换：从时域函数 f(t) 变为频域函数 F(ω)，本质是用指数函数作为基函数做投影。

3. 变换后可以更直观分析系统特性，例如滤波器在频域中表现为乘法操作，比时域卷积更简单。

## AI 提炼重点
- 时域到频域转换：将信号从时间结构转为频率结构
- 频谱表示：每个频率成分的强度分布
- 线性分解思想：复杂信号拆解为简单正弦基函数

## 易错陷阱
1. 容易误解为“只是换一种表示方式”，实际上频域信息揭示的是结构本质，而不是简单重写。
2. 混淆时域与频域操作：时域卷积对应频域乘法，但不能直接等同处理。

## 知识关联
傅里叶变换与[[线性代数]]中的基变换思想一致，也与[[微积分]]中的积分变换密切相关。在信号处理、图像压缩（如JPEG）以及通信系统中都会频繁出现。

## 学习建议
建议先理解正弦函数作为“基函数”的意义，再去看傅里叶级数推导过程。可以结合简单信号（方波、三角波）做频谱分析，加深对“分解思想”的理解。
"""

OUTPUT_BASE_NAME = "fourier_transform"


@dataclass
class Block:
    card_type: str
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass
class Section:
    title: str
    level: int
    lines: list[str] = field(default_factory=list)


@dataclass
class StructuredChunk:
    chunk_kind: str
    title: str
    markdown: str


def _strip_heading_prefix(line: str) -> tuple[int, str] | None:
    m = re.match(r"^(#{1,6})\s+(.*)\s*$", line)
    if not m:
        return None
    return len(m.group(1)), m.group(2).strip()


def _split_sections(lines: list[str], level: int) -> list[Section]:
    sections: list[Section] = []
    current: Section | None = None
    for line in lines:
        parsed = _strip_heading_prefix(line)
        if parsed and parsed[0] == level:
            if current is not None:
                sections.append(current)
            current = Section(title=parsed[1], level=level, lines=[])
            continue
        if current is None:
            continue
        current.lines.append(line)
    if current is not None:
        sections.append(current)
    return sections


def _normalize_blank_lines(lines: list[str]) -> list[str]:
    out: list[str] = []
    prev_blank = False
    for line in lines:
        is_blank = not line.strip()
        if is_blank and prev_blank:
            continue
        out.append(line.rstrip("\n"))
        prev_blank = is_blank
    return out


def _section_to_markdown(section: Section) -> str:
    body_lines = _normalize_blank_lines(section.lines)
    lines = [f"{'#' * section.level} {section.title}"]
    if body_lines:
        lines.append("")
        lines.extend(body_lines)
    return "\n".join(lines).strip()


def parse_fixed_article(md_text: str) -> tuple[str, list[Section]]:
    lines = md_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    lines = _normalize_blank_lines(lines)
    h1_sections = _split_sections(lines, 1)
    if not h1_sections:
        raise ValueError("未找到一级标题，请确保输入以 '# 主题' 开头。")
    title = h1_sections[0].title
    sections = _split_sections(h1_sections[0].lines, 2)
    if not sections:
        raise ValueError("未找到二级标题，请确保输入遵守固定模板。")
    existing_names = {s.title for s in sections}
    missing_names = [name for name in SECTION_NAMES if name not in existing_names]
    if missing_names:
        raise ValueError(f"缺少固定模板章节: {', '.join(missing_names)}")
    return title, sections


def plan_chunks(md_text: str) -> list[StructuredChunk]:
    title, sections = parse_fixed_article(md_text)
    chunks: list[StructuredChunk] = [
        StructuredChunk(chunk_kind="title", title=title, markdown=f"# {title}".strip())
    ]
    for section in sections:
        chunks.append(
            StructuredChunk(
                chunk_kind="section",
                title=section.title,
                markdown=_section_to_markdown(section),
            )
        )
    return chunks


def _ensure_workspace_root_in_syspath() -> None:
    cur = Path(__file__).resolve().parent
    while True:
        candidate = cur / "topic_clustering"
        if candidate.is_dir():
            cur_str = str(cur)
            if cur_str not in sys.path:
                sys.path.insert(0, cur_str)
            return
        parent = cur.parent
        if parent == cur:
            fallback = Path(__file__).resolve().parents[7]
            fallback_str = str(fallback)
            if fallback_str not in sys.path:
                sys.path.insert(0, fallback_str)
            return
        cur = parent


def classify_chunks_with_tools2(chunks: list[StructuredChunk]) -> list[Block]:
    _ensure_workspace_root_in_syspath()
    from topic_clustering.rl.env_online_data.rl.tools2.assignment_model import (
        load_or_train_model,
        predict_tags_by_model,
    )
    from topic_clustering.rl.env_online_data.rl.tools2.parser import parse_markdown_text

    model = load_or_train_model()
    group_elements = [parse_markdown_text(chunk.markdown) for chunk in chunks]
    predicted_tags = predict_tags_by_model(group_elements, model)

    blocks: list[Block] = []
    for chunk, tag in zip(chunks, predicted_tags):
        blocks.append(
            Block(
                card_type=tag or "group",
                payload={
                    "markdown": chunk.markdown,
                    "chunk_kind": chunk.chunk_kind,
                    "chunk_title": chunk.title,
                },
            )
        )
    return blocks


def render_slab_markdown(blocks: list[Block]) -> str:
    parts: list[str] = []
    for block in blocks:
        card_type = str(block.card_type).strip() or "group"
        raw_md = str(block.payload.get("markdown", "")).strip()
        parts.append(f"<{card_type}>")
        if raw_md:
            parts.append(raw_md)
        parts.append(f"</{card_type}>")
        parts.append("")
    return "\n".join(parts).rstrip() + "\n"


def blocks_to_jsonable(blocks: list[Block]) -> list[dict[str, Any]]:
    return [{"card_type": b.card_type, **b.payload} for b in blocks]


def build_output_paths(input_path: Path, output_path: Path | None) -> tuple[Path, Path]:
    if output_path is not None:
        slab_path = output_path
        json_path = output_path.with_suffix(output_path.suffix + ".blocks.json")
        return slab_path, json_path
    slab_path = input_path.with_name(f"{input_path.stem}.slab.md")
    json_path = input_path.with_name(f"{input_path.stem}.slab.blocks.json")
    return slab_path, json_path


def main() -> None:
    md_text = INPUT_MARKDOWN.strip()
    chunks = plan_chunks(md_text)
    blocks = classify_chunks_with_tools2(chunks)
    slab_markdown = render_slab_markdown(blocks)

    output_dir = Path(__file__).resolve().parent
    slab_path = output_dir / f"{OUTPUT_BASE_NAME}.slab.md"
    json_path = output_dir / f"{OUTPUT_BASE_NAME}.slab.blocks.json"
    slab_path.parent.mkdir(parents=True, exist_ok=True)

    slab_path.write_text(slab_markdown, encoding="utf-8")
    json_path.write_text(json.dumps(blocks_to_jsonable(blocks), ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"[OK] Slab Markdown: {slab_path}")
    print(f"[OK] Block Plan JSON: {json_path}")


if __name__ == "__main__":
    main()

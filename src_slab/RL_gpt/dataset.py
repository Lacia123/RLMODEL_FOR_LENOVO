"""训练样本构建：Markdown + PSUIP -> gold 动作轨迹。

本模块负责把 `expect` 目录里的监督数据整理成环境可直接消费的 `SampleSpec`。

整体流程：
1. 读取 markdown，并按 `---` 切成 section。
2. 通过现有 `markdowncut()` 与 `extract_block_signals()` 复用项目侧解析能力。
3. 读取目标 PSUIP，并解析出页面模板 + 组件序列。
4. 把 PSUIP 组件对齐回 markdown section。
5. 为每个组件生成 gold `(place, card, mode, fill)` 目标动作。
"""

from __future__ import annotations

from pathlib import Path
import re
from typing import Iterable

from src_slab.RL_card_select_legacy.signals import extract_block_signals
from src_slab.tools.md_cut import markdowncut

from .gold_mapper import build_target_nodes, text_tokens
from .psuip_parser import derive_page_plan, parse_psuip_text
from .schemas import SampleSpec, SourceSection


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip())


def _text_tokens(text: str) -> frozenset[str]:
    return text_tokens(_normalize_text(text))


def _section_text_bundle(elements: Iterable[dict]) -> str:
    parts: list[str] = []
    for element in elements:
        for key in ("text", "content", "label", "title", "subtitle"):
            value = str(element.get(key, "") or "").strip()
            if value:
                parts.append(value)
    return " ".join(parts)


def _split_markdown_sections(markdown_text: str) -> list[str]:
    """按训练数据约定的 `---` 切分 section。"""
    parts = [part.strip() for part in re.split(r"(?m)^\s*---\s*$", markdown_text) if part.strip()]
    return parts if parts else [markdown_text.strip()]


def _build_source_sections(markdown_text: str) -> tuple[SourceSection, ...]:
    """从 markdown 构建 source section。

    这里显式校验 `markdowncut()` 结果与手工 section 切分数量一致，
    避免后续在“section 对齐”阶段静默错位。
    """
    raw_sections = _split_markdown_sections(markdown_text)
    groups = markdowncut(markdown_text, use_separator=True)
    if len(groups) != len(raw_sections):
        raise ValueError("Markdown 切分结果与原始 section 数量不一致")

    sections: list[SourceSection] = []
    for index, (section_text, group) in enumerate(zip(raw_sections, groups)):
        text_bundle = _section_text_bundle(group)
        sections.append(
            SourceSection(
                section_index=index,
                markdown_text=section_text,
                elements=tuple(group),
                signals=extract_block_signals(group),
                text_bundle=text_bundle,
                tokens=_text_tokens(text_bundle or section_text),
            )
        )
    return tuple(sections)


def build_sample(markdown_path: Path, psuip_path: Path) -> SampleSpec:
    """构建单个监督样本。"""
    markdown_text = markdown_path.read_text(encoding="utf-8")
    psuip_text = psuip_path.read_text(encoding="utf-8")
    source_sections = _build_source_sections(markdown_text)
    page_plan = derive_page_plan(parse_psuip_text(psuip_text))
    target_nodes = build_target_nodes(page_plan.components, source_sections)
    return SampleSpec(
        page_id=markdown_path.stem,
        markdown_path=markdown_path,
        psuip_path=psuip_path,
        page_template=page_plan.page_template,
        source_sections=source_sections,
        target_nodes=target_nodes,
    )


def load_samples(expect_dir: str | Path) -> list[SampleSpec]:
    """批量加载 `markdown + psuip` 配对样本。"""
    base = Path(expect_dir)
    markdown_files = sorted(
        path for path in base.glob("*.md")
        if not path.name.endswith(".psuip.md")
    )
    samples: list[SampleSpec] = []
    for markdown_path in markdown_files:
        psuip_path = markdown_path.with_suffix(".psuip.md")
        if not psuip_path.exists():
            continue
        samples.append(build_sample(markdown_path, psuip_path))
    if not samples:
        raise FileNotFoundError(f"未在 {base} 下找到可用的 markdown/psuip 配对样本")
    return samples

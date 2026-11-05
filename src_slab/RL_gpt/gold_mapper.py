"""把解析后的 PSUIP 计划映射成 gold 动作节点。

这个模块专门负责：
- section / component 对齐
- slot -> mode 推断
- component text -> fill 推断

这样 `spec.py` 只保留静态枚举，`dataset.py` 只保留样本读写。
"""

from __future__ import annotations

import re

from .psuip_parser import ParsedComponent
from .schemas import SourceSection, TargetNode

_TOKEN_RE = re.compile(r"[\u4e00-\u9fff]{1,}|[A-Za-z0-9_+\-]+")


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip())


def text_tokens(text: str) -> frozenset[str]:
    return frozenset(token.lower() for token in _TOKEN_RE.findall(normalize_text(text)))


def infer_mode_from_slots(card_type: str, slot_names: set[str]) -> str:
    """根据已出现的 slot 名推断组件 mode。"""
    if card_type == "textCard":
        has_title = "text_title" in slot_names
        has_subtitle = "text_subtitle" in slot_names
        has_text = "text_text" in slot_names
        if has_title and has_subtitle and has_text:
            return "textCard:title_subtitle_text"
        if has_title and has_text:
            return "textCard:title_text"
        if has_title and has_subtitle:
            return "textCard:title_subtitle"
        return "textCard:title_only"

    if card_type == "summaryCard":
        has_bg = "backgroundImage" in slot_names
        has_top = "topImage" in slot_names
        has_preview = "preview" in slot_names
        has_icon = "icon" in slot_names
        has_wide = "commitWide" in slot_names
        if has_bg and has_wide:
            return "summaryCard:with_background_image_wide_button"
        if has_bg:
            return "summaryCard:with_background_image"
        if has_top and has_wide:
            return "summaryCard:with_top_image_wide_button"
        if has_top:
            return "summaryCard:with_top_image"
        if has_preview:
            return "summaryCard:with_preview"
        if has_icon:
            return "summaryCard:with_icon"
        return "summaryCard:default"

    if card_type == "contentDisplayCard":
        if {"tags", "location", "price"} & slot_names:
            return "contentDisplayCard:media_rich_meta"
        if "tags" in slot_names:
            return "contentDisplayCard:media_tags_meta"
        return "contentDisplayCard:media_basic"

    if card_type == "confirmableCard":
        if "tag" in slot_names and "primaryAction" in slot_names:
            return "confirmableCard:tag_title_body_action"
        if "tag" in slot_names:
            return "confirmableCard:tag_title_body"
        if "visual" in slot_names and "primaryAction" in slot_names:
            return "confirmableCard:visual_title_body_action"
        return "confirmableCard:title_body_action"

    if card_type == "pairedImageTextCard":
        return "pairedImageTextCard:with_label" if "label" in slot_names else "pairedImageTextCard:default"

    if card_type == "commonStyleServiceListDesc":
        return (
            "commonStyleServiceListDesc:icon_title_desc"
            if "icon" in slot_names
            else "commonStyleServiceListDesc:title_desc"
        )

    if card_type == "heroCard":
        if "cover_image" in slot_names:
            return "heroCard:with_cover"
        if "cta_primary" in slot_names or "cta_secondary" in slot_names:
            return "heroCard:with_cta"
        if "metrics" in slot_names:
            return "heroCard:with_metrics"
        return "heroCard:default"

    raise KeyError(f"未支持的 card_type: {card_type}")


def infer_fill_from_component(card_type: str, slot_names: set[str], text_bundle: str) -> str:
    """根据组件文本与 slot 语义推断 fill。"""
    text = text_bundle.lower()
    if card_type == "textCard":
        if any(keyword in text for keyword in ("教室", "老师", "10:30", "12:00", "课程", "课堂")):
            return "textCard:course_header"
        if any(keyword in text for keyword in ("图片", "张图片", "images", "cards")):
            return "textCard:count_label"
        if any(keyword in text for keyword in ("高等数学", "定义域", "准入名单", "今日课堂材料")):
            return "textCard:page_header"
        if "text_text" in slot_names:
            return "textCard:body_explanation"
        return "textCard:section_marker"

    if card_type == "summaryCard":
        if any(keyword in text for keyword in ("图片", "查看拍图", "查看笔记")):
            return "summaryCard:media_counter"
        if any(keyword in text for keyword in ("课件", "文件", "资料")):
            return "summaryCard:resource_overview"
        return "summaryCard:concept_summary"

    if card_type == "contentDisplayCard":
        if any(keyword in text for keyword in ("定义域", "√x", "[0, +∞)", "visualizing")):
            return "contentDisplayCard:visual_explainer"
        return "contentDisplayCard:resource_cover_meta"

    if card_type == "confirmableCard":
        return "confirmableCard:actionable_summary" if "primaryAction" in slot_names else "confirmableCard:status_notice"

    if card_type == "pairedImageTextCard":
        if any(keyword in text for keyword in ("知识卡", "卡片", "复数根")):
            return "pairedImageTextCard:paired_knowledge_cards"
        return "pairedImageTextCard:paired_story_cards"

    if card_type == "commonStyleServiceListDesc":
        if any(keyword in text for keyword in ("发送", "创建", "MB", "资料", "笔记")):
            return "commonStyleServiceListDesc:file_row"
        return "commonStyleServiceListDesc:service_row"

    if card_type == "heroCard":
        return "heroCard:hero_metrics" if "metrics" in slot_names else "heroCard:hero_intro"

    raise KeyError(f"未支持的 card_type: {card_type}")


def component_similarity(component: ParsedComponent, section: SourceSection) -> float:
    """计算组件与 section 的相似度。

    当前仍然是启发式匹配，但集中放在这里，后续替换成更强的匹配器时
    不会影响 dataset/env/reward。
    """
    comp_tokens = text_tokens(component.text_bundle)
    if not comp_tokens and not section.tokens:
        return 0.0
    overlap = len(comp_tokens & section.tokens)
    denom = max(len(comp_tokens | section.tokens), 1)
    score = overlap / denom

    text = component.text_bundle
    if component.card == "commonStyleServiceListDesc" and any(word in text for word in ("发送", "创建", "资料", "笔记")):
        score += 0.25
    if component.card == "summaryCard" and any(word in text for word in ("文件", "课件", "图片", "笔记", "定义域")):
        score += 0.20
    if component.card == "textCard" and section.section_index == 0:
        score += 0.30
    if component.card == "confirmableCard" and "摘要" in text:
        score += 0.20
    if component.card == "pairedImageTextCard" and any(word in text for word in ("知识卡", "卡片")):
        score += 0.20
    return score


def align_components_to_sections(
    components: tuple[ParsedComponent, ...],
    sections: tuple[SourceSection, ...],
) -> list[int]:
    """按顺序把 PSUIP 组件对齐到 markdown section。"""
    aligned: list[int] = []
    cursor = 0
    for comp_idx, component in enumerate(components):
        best_section = cursor
        best_score = float("-inf")
        remaining_components = len(components) - comp_idx - 1
        for section_index in range(cursor, len(sections)):
            remaining_sections = len(sections) - section_index - 1
            score = component_similarity(component, sections[section_index])
            score -= max(0, section_index - cursor) * 0.05
            if remaining_sections < min(remaining_components, 1):
                score -= 0.5
            if score > best_score:
                best_score = score
                best_section = section_index
        aligned.append(best_section)
        cursor = best_section
    return aligned


def build_target_nodes(
    plan_components: tuple[ParsedComponent, ...],
    source_sections: tuple[SourceSection, ...],
) -> tuple[TargetNode, ...]:
    """从解析后的组件计划构建 gold 动作节点。"""
    aligned_sections = align_components_to_sections(plan_components, source_sections)
    target_nodes: list[TargetNode] = []
    for component, section_index in zip(plan_components, aligned_sections):
        slot_names = set(component.slot_names)
        target_nodes.append(
            TargetNode(
                node_index=component.component_index,
                source_section_index=section_index,
                place=component.place,
                card=component.card,
                mode=infer_mode_from_slots(component.card, slot_names),
                fill=infer_fill_from_component(component.card, slot_names, component.text_bundle),
                slot_names=component.slot_names,
                text_bundle=component.text_bundle,
            )
        )
    return tuple(target_nodes)

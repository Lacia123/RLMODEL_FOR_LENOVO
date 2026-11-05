"""RL_GPT 规划环境的静态规格定义。

本模块把动作空间拆成 5 个阶段：

- A_page: 选择页面骨架模板
- A_place: 选择当前组件放置到哪个槽位
- A_card: 选择当前组件类型
- A_mode: 选择组件内部布局模式
- A_fill: 选择组件填槽语义模板

训练时使用一个全局离散动作表，配合 phase/action mask 做条件动作选择。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

PHASE_PAGE: Final[int] = 0
PHASE_PLACE: Final[int] = 1
PHASE_CARD: Final[int] = 2
PHASE_MODE: Final[int] = 3
PHASE_FILL: Final[int] = 4

PHASE_NAMES: Final[tuple[str, ...]] = (
    "page",
    "place",
    "card",
    "mode",
    "fill",
)

PAGE_TEMPLATES: Final[tuple[str, ...]] = (
    "single_column",
    "header_plus_2col",
    "header_plus_3col",
    "single_column_with_mid_row",
)

PLACE_SLOTS_BY_TEMPLATE: Final[dict[str, tuple[str, ...]]] = {
    "single_column": ("header", "main_stack", "bottom_stack"),
    "header_plus_2col": ("header", "left_col", "right_col", "bottom_stack"),
    "header_plus_3col": ("header", "left_col", "mid_col", "right_col", "bottom_stack"),
    "single_column_with_mid_row": ("header", "row_left", "row_right", "bottom_stack"),
}

PLACE_SLOTS: Final[tuple[str, ...]] = tuple(
    dict.fromkeys(slot for slots in PLACE_SLOTS_BY_TEMPLATE.values() for slot in slots)
)

SUPPORTED_CARDS: Final[tuple[str, ...]] = (
    "textCard",
    "summaryCard",
    "contentDisplayCard",
    "confirmableCard",
    "pairedImageTextCard",
    "commonStyleServiceListDesc",
    "heroCard",
)

CARD_MODES: Final[dict[str, tuple[str, ...]]] = {
    "textCard": (
        "textCard:title_only",
        "textCard:title_subtitle",
        "textCard:title_text",
        "textCard:title_subtitle_text",
    ),
    "summaryCard": (
        "summaryCard:default",
        "summaryCard:with_icon",
        "summaryCard:with_preview",
        "summaryCard:with_top_image",
        "summaryCard:with_top_image_wide_button",
        "summaryCard:with_background_image",
        "summaryCard:with_background_image_wide_button",
    ),
    "contentDisplayCard": (
        "contentDisplayCard:media_basic",
        "contentDisplayCard:media_tags_meta",
        "contentDisplayCard:media_rich_meta",
    ),
    "confirmableCard": (
        "confirmableCard:tag_title_body",
        "confirmableCard:tag_title_body_action",
        "confirmableCard:visual_title_body_action",
        "confirmableCard:title_body_action",
    ),
    "pairedImageTextCard": (
        "pairedImageTextCard:default",
        "pairedImageTextCard:with_label",
    ),
    "commonStyleServiceListDesc": (
        "commonStyleServiceListDesc:icon_title_desc",
        "commonStyleServiceListDesc:title_desc",
    ),
    "heroCard": (
        "heroCard:default",
        "heroCard:with_cover",
        "heroCard:with_metrics",
        "heroCard:with_cta",
    ),
}

CARD_FILLS: Final[dict[str, tuple[str, ...]]] = {
    "textCard": (
        "textCard:course_header",
        "textCard:page_header",
        "textCard:body_explanation",
        "textCard:section_marker",
        "textCard:count_label",
    ),
    "summaryCard": (
        "summaryCard:resource_overview",
        "summaryCard:media_counter",
        "summaryCard:concept_summary",
    ),
    "contentDisplayCard": (
        "contentDisplayCard:resource_cover_meta",
        "contentDisplayCard:visual_explainer",
    ),
    "confirmableCard": (
        "confirmableCard:actionable_summary",
        "confirmableCard:status_notice",
    ),
    "pairedImageTextCard": (
        "pairedImageTextCard:paired_knowledge_cards",
        "pairedImageTextCard:paired_story_cards",
    ),
    "commonStyleServiceListDesc": (
        "commonStyleServiceListDesc:file_row",
        "commonStyleServiceListDesc:service_row",
    ),
    "heroCard": (
        "heroCard:hero_intro",
        "heroCard:hero_metrics",
    ),
}

PAGE_TEMPLATE_GROUPS: Final[dict[str, str]] = {
    "single_column": "single_column",
    "header_plus_2col": "row_layout",
    "header_plus_3col": "row_layout",
    "single_column_with_mid_row": "row_layout",
}

PLACE_SLOT_GROUPS: Final[dict[str, str]] = {
    "header": "header",
    "main_stack": "stack",
    "bottom_stack": "stack",
    "left_col": "row_slot",
    "mid_col": "row_slot",
    "right_col": "row_slot",
    "row_left": "row_slot",
    "row_right": "row_slot",
}

CARD_GROUPS: Final[dict[str, str]] = {
    "textCard": "textual",
    "heroCard": "textual",
    "summaryCard": "summary_media",
    "contentDisplayCard": "summary_media",
    "confirmableCard": "action_utility",
    "commonStyleServiceListDesc": "action_utility",
    "pairedImageTextCard": "paired_media",
}

ALL_MODE_TOKENS: Final[tuple[str, ...]] = tuple(
    dict.fromkeys(token for values in CARD_MODES.values() for token in values)
)
ALL_FILL_TOKENS: Final[tuple[str, ...]] = tuple(
    dict.fromkeys(token for values in CARD_FILLS.values() for token in values)
)


@dataclass(frozen=True, slots=True)
class ActionSpec:
    action_id: int
    phase: int
    token: str
    label: str


ACTION_SPECS: list[ActionSpec] = []


def _append_actions(phase: int, tokens: tuple[str, ...]) -> None:
    offset = len(ACTION_SPECS)
    for idx, token in enumerate(tokens):
        ACTION_SPECS.append(
            ActionSpec(
                action_id=offset + idx,
                phase=phase,
                token=token,
                label=f"{PHASE_NAMES[phase]}:{token}",
            )
        )


_append_actions(PHASE_PAGE, PAGE_TEMPLATES)
_append_actions(PHASE_PLACE, PLACE_SLOTS)
_append_actions(PHASE_CARD, SUPPORTED_CARDS)
_append_actions(PHASE_MODE, ALL_MODE_TOKENS)
_append_actions(PHASE_FILL, ALL_FILL_TOKENS)

ACTION_ID_BY_PHASE_TOKEN: Final[dict[tuple[int, str], int]] = {
    (spec.phase, spec.token): spec.action_id for spec in ACTION_SPECS
}
ACTION_SPEC_BY_ID: Final[dict[int, ActionSpec]] = {spec.action_id: spec for spec in ACTION_SPECS}

ACTION_DIM: Final[int] = len(ACTION_SPECS)


def action_id(phase: int, token: str) -> int:
    return ACTION_ID_BY_PHASE_TOKEN[(phase, token)]


def action_token(action_idx: int) -> str:
    return ACTION_SPEC_BY_ID[action_idx].token


def valid_place_tokens(page_template: str) -> tuple[str, ...]:
    return PLACE_SLOTS_BY_TEMPLATE[page_template]


def valid_mode_tokens(card_type: str) -> tuple[str, ...]:
    return CARD_MODES[card_type]


def valid_fill_tokens(card_type: str) -> tuple[str, ...]:
    return CARD_FILLS[card_type]


def is_layout_tag(tag: str) -> bool:
    return tag.startswith("layout:")


def phase_one_hot(phase_id: int) -> list[float]:
    return [1.0 if idx == phase_id else 0.0 for idx in range(len(PHASE_NAMES))]

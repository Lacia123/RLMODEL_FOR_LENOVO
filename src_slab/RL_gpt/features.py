"""环境观测特征构建。"""

from __future__ import annotations

from dataclasses import dataclass

from .schemas import SampleSpec, TargetNode
from .spec import PAGE_TEMPLATES, PHASE_NAMES, PLACE_SLOTS, SUPPORTED_CARDS, phase_one_hot


@dataclass(slots=True)
class EnvFeatureState:
    phase_id: int
    current_node_index: int
    chosen_page_template: str | None
    current_card: str | None
    used_slot_counts: dict[str, int]
    used_card_counts: dict[str, int]
    exact_match_count: int
    total_decision_count: int


def _one_hot(items: tuple[str, ...], selected: str | None) -> list[float]:
    return [1.0 if item == selected else 0.0 for item in items]


def _signal_vector(sample: SampleSpec, node: TargetNode | None) -> list[float]:
    if node is None:
        if sample.source_sections:
            signals = sample.source_sections[0].signals
            section_index = 0
        else:
            return [0.0] * 20
    else:
        signals = sample.source_sections[node.source_section_index].signals
        section_index = node.source_section_index

    total_sections = max(len(sample.source_sections), 1)
    return [
        signals.n_elements / 12.0,
        signals.n_heading / 4.0,
        signals.n_text / 8.0,
        signals.n_list / 4.0,
        signals.n_image / 4.0,
        signals.n_film / 2.0,
        signals.n_button / 4.0,
        signals.n_table / 2.0,
        signals.n_chart / 2.0,
        signals.n_icon / 4.0,
        signals.n_code / 2.0,
        signals.n_math / 2.0,
        signals.n_short_phrase / 10.0,
        float(signals.has_long_text),
        float(signals.has_price),
        float(signals.has_rating),
        float(signals.has_location),
        float(signals.has_clickable_image),
        section_index / total_sections,
        total_sections / 10.0,
    ]


def observation_dim() -> int:
    return (
        4   # 全局进度
        + len(PHASE_NAMES)
        + len(PAGE_TEMPLATES)
        + len(SUPPORTED_CARDS)
        + len(PLACE_SLOTS)
        + len(SUPPORTED_CARDS)
        + 20
    )


def build_observation(sample: SampleSpec, state: EnvFeatureState) -> list[float]:
    node = sample.target_nodes[state.current_node_index] if state.current_node_index < len(sample.target_nodes) else None
    total_nodes = max(len(sample.target_nodes), 1)
    global_progress = [
        state.current_node_index / total_nodes,
        len(sample.target_nodes) / 16.0,
        state.exact_match_count / max(state.total_decision_count, 1),
        state.total_decision_count / max(len(sample.target_nodes) * 4 + 1, 1),
    ]

    slot_counts = [
        state.used_slot_counts.get(slot, 0) / max(len(sample.target_nodes), 1)
        for slot in PLACE_SLOTS
    ]
    card_counts = [
        state.used_card_counts.get(card, 0) / max(len(sample.target_nodes), 1)
        for card in SUPPORTED_CARDS
    ]

    return (
        global_progress
        + phase_one_hot(state.phase_id)
        + _one_hot(PAGE_TEMPLATES, state.chosen_page_template)
        + _one_hot(SUPPORTED_CARDS, state.current_card)
        + slot_counts
        + card_counts
        + _signal_vector(sample, node)
    )

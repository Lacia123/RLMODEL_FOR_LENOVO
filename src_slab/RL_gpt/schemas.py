"""RL_gpt 的核心数据结构。

把“样本描述”“目标动作节点”等通用 dataclass 单独抽出来，
避免这些类型散落在 `dataset.py`、`env.py`、`renderer.py` 中形成隐式耦合。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from src_slab.RL_card_select_legacy.signals import BlockSignals


@dataclass(frozen=True, slots=True)
class SourceSection:
    """一个 markdown section 的静态特征。"""

    section_index: int
    markdown_text: str
    elements: tuple[dict, ...]
    signals: BlockSignals
    text_bundle: str
    tokens: frozenset[str]


@dataclass(frozen=True, slots=True)
class TargetNode:
    """一个 gold 监督节点，对应一个组件的四段动作。"""

    node_index: int
    source_section_index: int
    place: str
    card: str
    mode: str
    fill: str
    slot_names: tuple[str, ...]
    text_bundle: str


@dataclass(frozen=True, slots=True)
class SampleSpec:
    """一个页面样本。"""

    page_id: str
    markdown_path: Path
    psuip_path: Path
    page_template: str
    source_sections: tuple[SourceSection, ...]
    target_nodes: tuple[TargetNode, ...]

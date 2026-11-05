"""A_page + A_place + A_card + A_mode + A_fill 的完整训练环境。

这个环境不是自由文本生成器，而是“分阶段页面规划器”。

一个 episode 的执行顺序固定为：
1. 先选页面模板 `A_page`
2. 对每个目标组件依次选择 `A_place -> A_card -> A_mode -> A_fill`
3. 所有目标组件完成后，按整页准确率给终局 bonus
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import random
from typing import Any

from .dataset import load_samples
from .schemas import SampleSpec, TargetNode
from .features import EnvFeatureState, build_observation, observation_dim
from .reward import phase_reward, terminal_bonus
from .spec import (
    ACTION_DIM,
    ACTION_SPEC_BY_ID,
    CARD_FILLS,
    CARD_MODES,
    PAGE_TEMPLATES,
    PHASE_CARD,
    PHASE_FILL,
    PHASE_MODE,
    PHASE_NAMES,
    PHASE_PAGE,
    PHASE_PLACE,
    PLACE_SLOTS,
    SUPPORTED_CARDS,
    action_id,
    action_token,
    valid_fill_tokens,
    valid_mode_tokens,
    valid_place_tokens,
)


@dataclass(slots=True)
class PartialNodeDecision:
    """当前组件尚未完成的局部决策缓存。"""

    place: str | None = None
    card: str | None = None
    mode: str | None = None
    fill: str | None = None


@dataclass(slots=True)
class EpisodeState:
    """一次页面 episode 的运行时状态。"""

    sample: SampleSpec
    phase_id: int = PHASE_PAGE
    node_index: int = 0
    chosen_page_template: str | None = None
    exact_match_count: int = 0
    total_decision_count: int = 0
    used_slot_counts: dict[str, int] = field(default_factory=dict)
    used_card_counts: dict[str, int] = field(default_factory=dict)
    partial_node: PartialNodeDecision = field(default_factory=PartialNodeDecision)
    decisions: list[dict[str, str]] = field(default_factory=list)


class SlabLayoutPlanningEnv:
    """面向 3 页过拟合训练的层级动作环境。"""

    def __init__(
        self,
        expect_dir: str | Path | None = None,
        *,
        seed: int = 7,
    ) -> None:
        base = Path(expect_dir) if expect_dir is not None else Path(__file__).resolve().parents[1] / "expect"
        self.samples = load_samples(base)
        self.random = random.Random(seed)
        self.sample_index_by_id = {sample.page_id: idx for idx, sample in enumerate(self.samples)}
        self.state: EpisodeState | None = None

    @property
    def obs_dim(self) -> int:
        return observation_dim()

    @property
    def action_dim(self) -> int:
        return ACTION_DIM

    def sample_ids(self) -> list[str]:
        return [sample.page_id for sample in self.samples]

    def export_plan(self) -> dict[str, Any]:
        if self.state is None:
            raise RuntimeError("环境尚未 reset")
        return {
            "page_id": self.state.sample.page_id,
            "page_template": self.state.chosen_page_template,
            "decisions": [dict(item) for item in self.state.decisions],
        }

    def _current_target_node(self) -> TargetNode | None:
        if self.state is None:
            return None
        if self.state.node_index >= len(self.state.sample.target_nodes):
            return None
        return self.state.sample.target_nodes[self.state.node_index]

    def _feature_state(self) -> EnvFeatureState:
        if self.state is None:
            raise RuntimeError("环境尚未 reset")
        # observation 不直接读取环境内部所有字段，而是先收敛成稳定的特征快照，
        # 这样后续替换 feature 逻辑时不会污染环境状态管理。
        return EnvFeatureState(
            phase_id=self.state.phase_id,
            current_node_index=self.state.node_index,
            chosen_page_template=self.state.chosen_page_template,
            current_card=self.state.partial_node.card,
            used_slot_counts=self.state.used_slot_counts,
            used_card_counts=self.state.used_card_counts,
            exact_match_count=self.state.exact_match_count,
            total_decision_count=self.state.total_decision_count,
        )

    def _observation(self) -> list[float]:
        if self.state is None:
            raise RuntimeError("环境尚未 reset")
        return build_observation(self.state.sample, self._feature_state())

    def reset(self, sample_id: str | None = None) -> tuple[list[float], dict[str, Any]]:
        if sample_id is None:
            sample = self.random.choice(self.samples)
        else:
            sample = self.samples[self.sample_index_by_id[sample_id]]
        self.state = EpisodeState(sample=sample)
        return self._observation(), self._info()

    def current_phase_name(self) -> str:
        if self.state is None:
            raise RuntimeError("环境尚未 reset")
        return PHASE_NAMES[self.state.phase_id]

    def _gold_token_for_phase(self) -> str:
        """根据当前 phase 返回监督目标 token。"""
        if self.state is None:
            raise RuntimeError("环境尚未 reset")
        if self.state.phase_id == PHASE_PAGE:
            return self.state.sample.page_template
        node = self._current_target_node()
        if node is None:
            raise RuntimeError("当前不存在 target node")
        if self.state.phase_id == PHASE_PLACE:
            return node.place
        if self.state.phase_id == PHASE_CARD:
            return node.card
        if self.state.phase_id == PHASE_MODE:
            return node.mode
        if self.state.phase_id == PHASE_FILL:
            return node.fill
        raise RuntimeError("未知 phase")

    def _valid_action_ids(self) -> list[int]:
        """返回当前 phase 下所有合法动作。

        这里相当于一个显式 action mask 生成器：
        - `page` 只能选页面模板
        - `place` 只能选当前模板支持的槽位
        - `mode/fill` 必须依赖前面已选中的 card
        """
        if self.state is None:
            raise RuntimeError("环境尚未 reset")
        if self.state.phase_id == PHASE_PAGE:
            return [action_id(PHASE_PAGE, token) for token in PAGE_TEMPLATES]

        node = self._current_target_node()
        if node is None:
            return []

        if self.state.phase_id == PHASE_PLACE:
            if self.state.chosen_page_template is None:
                raise RuntimeError("place phase 前必须先选 page template")
            return [action_id(PHASE_PLACE, token) for token in valid_place_tokens(self.state.chosen_page_template)]

        if self.state.phase_id == PHASE_CARD:
            return [action_id(PHASE_CARD, token) for token in SUPPORTED_CARDS]

        if self.state.phase_id == PHASE_MODE:
            card = self.state.partial_node.card
            if card is None:
                raise RuntimeError("mode phase 前必须先选 card")
            return [action_id(PHASE_MODE, token) for token in valid_mode_tokens(card)]

        if self.state.phase_id == PHASE_FILL:
            card = self.state.partial_node.card
            if card is None:
                raise RuntimeError("fill phase 前必须先选 card")
            return [action_id(PHASE_FILL, token) for token in valid_fill_tokens(card)]

        raise RuntimeError("未知 phase")

    def action_mask(self) -> list[float]:
        valid = set(self._valid_action_ids())
        return [1.0 if action_idx in valid else 0.0 for action_idx in range(ACTION_DIM)]

    def _transition_after_decision(self, token: str) -> None:
        """把一个合法动作写入状态机，并推进到下一个 phase。"""
        if self.state is None:
            raise RuntimeError("环境尚未 reset")
        phase = self.state.phase_id

        if phase == PHASE_PAGE:
            self.state.chosen_page_template = token
            self.state.phase_id = PHASE_PLACE
            return

        if phase == PHASE_PLACE:
            self.state.partial_node.place = token
            self.state.used_slot_counts[token] = self.state.used_slot_counts.get(token, 0) + 1
            self.state.phase_id = PHASE_CARD
            return

        if phase == PHASE_CARD:
            self.state.partial_node.card = token
            self.state.used_card_counts[token] = self.state.used_card_counts.get(token, 0) + 1
            self.state.phase_id = PHASE_MODE
            return

        if phase == PHASE_MODE:
            self.state.partial_node.mode = token
            self.state.phase_id = PHASE_FILL
            return

        if phase == PHASE_FILL:
            self.state.partial_node.fill = token
            # 一个节点到 fill 阶段才算真正“落盘”，前面的 place/card/mode
            # 只是临时决策，统一在这里收敛到 decisions。
            self.state.decisions.append(
                {
                    "place": self.state.partial_node.place or "",
                    "card": self.state.partial_node.card or "",
                    "mode": self.state.partial_node.mode or "",
                    "fill": self.state.partial_node.fill or "",
                }
            )
            self.state.partial_node = PartialNodeDecision()
            self.state.node_index += 1
            # 若还有剩余节点，就进入下一个节点的 place；
            # 否则停在 fill，交给 step() 末尾触发终局奖励。
            self.state.phase_id = PHASE_PLACE if self.state.node_index < len(self.state.sample.target_nodes) else PHASE_FILL
            return

        raise RuntimeError("未知 phase")

    def _info(self) -> dict[str, Any]:
        if self.state is None:
            raise RuntimeError("环境尚未 reset")
        node = self._current_target_node()
        gold = self._gold_token_for_phase() if (self.state.phase_id == PHASE_PAGE or node is not None) else None
        return {
            "page_id": self.state.sample.page_id,
            "phase": self.current_phase_name(),
            "node_index": self.state.node_index,
            "chosen_page_template": self.state.chosen_page_template,
            "gold_token": gold,
            "valid_action_ids": self._valid_action_ids() if gold is not None else [],
            "action_mask": self.action_mask() if gold is not None else [0.0] * ACTION_DIM,
            "current_target_node": None if node is None else {
                "source_section_index": node.source_section_index,
                "place": node.place,
                "card": node.card,
                "mode": node.mode,
                "fill": node.fill,
                "text_bundle": node.text_bundle,
            },
            "decision_accuracy": self.state.exact_match_count / max(self.state.total_decision_count, 1),
            "decisions": [dict(item) for item in self.state.decisions],
        }

    def step(self, action_idx: int) -> tuple[list[float], float, bool, bool, dict[str, Any]]:
        """执行一步动作。

        这里的 reward 是“phase 级即时奖励 + episode 末尾 bonus”的组合：
        - 即时奖励反映本次 token 是否接近 gold
        - 终局 bonus 反映整页动作链整体正确率
        """
        if self.state is None:
            raise RuntimeError("环境尚未 reset")
        if action_idx < 0 or action_idx >= ACTION_DIM:
            raise IndexError(f"动作越界: {action_idx}")

        valid_ids = set(self._valid_action_ids())
        if action_idx not in valid_ids:
            valid_tokens = [ACTION_SPEC_BY_ID[idx].label for idx in sorted(valid_ids)]
            raise ValueError(
                f"当前 phase={self.current_phase_name()} 不接受动作 {ACTION_SPEC_BY_ID[action_idx].label}，"
                f"有效动作为: {valid_tokens}"
            )

        phase_id = self.state.phase_id
        token = action_token(action_idx)
        gold = self._gold_token_for_phase()
        reward_detail = phase_reward(phase_id, token, gold)
        self.state.total_decision_count += 1
        if reward_detail.matched:
            self.state.exact_match_count += 1

        self._transition_after_decision(token)

        terminated = False
        reward = reward_detail.reward
        if phase_id == PHASE_FILL and self.state.node_index >= len(self.state.sample.target_nodes):
            terminated = True
            reward += terminal_bonus(
                exact_match_count=self.state.exact_match_count,
                total_decisions=self.state.total_decision_count,
            )

        observation = self._observation()
        info = self._info()
        info.update(
            {
                "predicted_token": token,
                "reward_reason": reward_detail.reason,
                "matched": reward_detail.matched,
            }
        )
        return observation, reward, terminated, False, info

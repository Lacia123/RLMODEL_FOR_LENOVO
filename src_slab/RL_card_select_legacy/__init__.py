"""
Stage A：布局块 → Slab card 类型选择（环境 + PPO 训练）。

典型训练::

    python -m src_slab.RL_card_select_legacy.train --data src_slab/expect --epochs 50 --rule-as-gold

典型推理::

    python -m src_slab.RL_card_select_legacy.infer src_slab/expect/image_copy.md
"""

from .cards import (
    ACTION_DIM,
    CARD_TO_ID,
    CARD_TYPES,
    ID_TO_CARD,
    card_to_id,
    id_to_card,
    is_valid_card,
)
from .composition import page_composition_score, step_composition_score
from .env import CardSelectEnv, make_env
from .features import OBS_DIM, build_observation
from .reward import compute_reward, rule_select_card, score_cards
from .signals import BlockSignals, extract_block_signals

# torch 模型延迟导入，避免无 GPU 环境无法使用 env/reward
def __getattr__(name: str):
    if name == "CardSelectActorCritic":
        from .model import CardSelectActorCritic

        return CardSelectActorCritic
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "ACTION_DIM",
    "OBS_DIM",
    "CARD_TYPES",
    "CARD_TO_ID",
    "ID_TO_CARD",
    "BlockSignals",
    "CardSelectActorCritic",
    "CardSelectEnv",
    "build_observation",
    "card_to_id",
    "compute_reward",
    "extract_block_signals",
    "id_to_card",
    "is_valid_card",
    "make_env",
    "page_composition_score",
    "rule_select_card",
    "score_cards",
    "step_composition_score",
]

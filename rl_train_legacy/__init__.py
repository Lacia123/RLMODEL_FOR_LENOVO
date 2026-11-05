"""自包含 Slab RL 训练包：env / 训练 / tools（解析与分块）。"""

from __future__ import annotations

__all__ = ["CARD_ACTION_LABELS", "DEFAULT_CARD"]


def __getattr__(name: str):
    if name in {"CARD_ACTION_LABELS", "DEFAULT_CARD"}:
        from .env import CARD_ACTION_LABELS, DEFAULT_CARD

        return {"CARD_ACTION_LABELS": CARD_ACTION_LABELS, "DEFAULT_CARD": DEFAULT_CARD}[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

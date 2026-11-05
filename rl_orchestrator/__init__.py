"""
rl_orchestrator：任意 Markdown → 选 mode → 规则填槽 → 本地校验 → PSUIP。

模型只负责 mode（结构消歧）；槽位由规则填充。

用法（仓库根目录）::

    python -m rl_orchestrator.demo_run eeeeee/math_final_dashboard.md
    python -m rl_orchestrator.train --data data/exam_prep --epochs 50
    python -m rl_orchestrator.infer eeeeee/math_final_dashboard.md
"""

from __future__ import annotations

__all__ = ["__version__"]
__version__ = "0.1.0"

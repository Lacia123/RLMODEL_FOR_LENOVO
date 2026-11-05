"""
将 `rl` 目录加入 sys.path，以便 `import tools2.xxx`。

`lib/bootstrap.py` 的 parents：lib -> experiment_split_cardd -> tools2 -> rl
"""

from __future__ import annotations

import sys
from pathlib import Path


def ensure_tools2_importable() -> Path:
    """返回已加入 path 的 rl 根目录。"""
    here = Path(__file__).resolve()
    rl_root = here.parents[3]
    s = str(rl_root)
    if s not in sys.path:
        sys.path.insert(0, s)
    return rl_root

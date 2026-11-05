"""
Stage A 环境冒烟：对 expect/*.md 切块并用规则基线走完整 episode。

用法（仓库根目录）::

    python -m src_slab.RL_card_select_legacy.demo_run
    python -m src_slab.RL_card_select_legacy.demo_run src_slab/expect/image_copy.md
"""

from __future__ import annotations

import sys
from pathlib import Path

from .cards import ACTION_DIM, CARD_TYPES
from .env import CardSelectEnv
from .features import OBS_DIM

_DEFAULT_DIR = Path(__file__).resolve().parents[1] / "expect"


def run_file(path: Path) -> None:
    md = path.read_text(encoding="utf-8")
    env = CardSelectEnv()
    obs = env.reset(md)
    print(f"\n=== {path.name} ===")
    print(f"blocks={env.n_blocks}  obs_dim={len(obs)}/{OBS_DIM}  action_dim={ACTION_DIM}")

    done = False
    total = 0.0
    while not done:
        action = env.rule_action()
        obs, reward, done, info = env.step(action)
        total += reward
        types = ", ".join(info["type_seq"]) or "(empty)"
        print(
            f"  [{info['block_index']}] types=[{types}] "
            f"-> {info['card']}  r={reward:+.3f}  "
            f"local={info.get('local_reward', 0):+.2f} "
            f"step={info.get('step_composition', 0):+.2f} "
            f"page={info.get('page_composition', 0):+.2f}  "
            f"hist={info.get('history')}"
        )
    print(f"  episode_reward={total:+.3f}  cards={info.get('episode_cards')}")


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    if args:
        paths = [Path(a) for a in args]
    else:
        paths = sorted(_DEFAULT_DIR.glob("*.md"))

    if not paths:
        print(f"未找到 Markdown：{_DEFAULT_DIR}")
        print("CARD_TYPES:")
        for i, name in enumerate(CARD_TYPES):
            print(f"  {i:2d}  {name}")
        return

    for path in paths:
        if not path.exists():
            print(f"[跳过] 不存在: {path}")
            continue
        run_file(path)


if __name__ == "__main__":
    main()

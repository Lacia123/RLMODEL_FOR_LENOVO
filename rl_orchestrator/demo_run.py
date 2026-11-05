"""规则基线冒烟：分块 → 选 mode → 填槽 → 校验 → 落盘 PSUIP。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):
    _REPO_ROOT = Path(__file__).resolve().parents[1]
    if str(_REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(_REPO_ROOT))
    __package__ = "rl_orchestrator"

from rl_orchestrator import config
from rl_orchestrator.env import ModeSelectEnv
from rl_orchestrator.render_psuip import assemble_document


def main(argv: list[str] | None = None) -> None:
    """CLI：规则选 mode 冒烟跑通并落盘 PSUIP。"""
    parser = argparse.ArgumentParser(description="rl_orchestrator demo（规则 mode）")
    parser.add_argument(
        "markdown",
        type=Path,
        nargs="?",
        default=Path("eeeeee/math_final_dashboard.md"),
    )
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)

    path = args.markdown
    if not path.is_absolute() and not path.exists():
        alt = Path(__file__).resolve().parents[1] / path
        if alt.exists():
            path = alt

    text = path.read_text(encoding="utf-8")
    env = ModeSelectEnv()
    obs = env.reset(text)
    print(f"file={path} blocks={env.n_blocks} obs_dim={len(obs)}")

    done = False
    while not done:
        action = env.rule_action()
        obs, reward, done, info = env.step(action)
        errs = info.get("hard_errors") or []
        print(
            f"  block={info['block_index']} mode={info['mode']} card={info['card']} "
            f"R={reward:+.3f} ok={info.get('validate_ok')} "
            f"slots={info.get('slots')} errs={errs}"
        )

    psuip = assemble_document(env.fills, modes=env.history)
    out = args.out or (config.OUTPUT_DIR / f"{path.stem}.psuip.md")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(psuip, encoding="utf-8")
    print(f"saved: {out}")
    print("--- psuip preview ---")
    print(psuip[:2000])


if __name__ == "__main__":
    main()

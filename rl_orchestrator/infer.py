"""推理：选 mode + 规则填槽 → 落盘 PSUIP。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):
    _REPO_ROOT = Path(__file__).resolve().parents[1]
    if str(_REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(_REPO_ROOT))
    __package__ = "rl_orchestrator"

import torch

from rl_orchestrator import config
from rl_orchestrator.env import ModeSelectEnv
from rl_orchestrator.model import ModeSelectActorCritic
from rl_orchestrator.render_psuip import assemble_document


def infer_markdown(
    markdown_text: str,
    *,
    ckpt: Path | None = None,
    device: torch.device | None = None,
    deterministic: bool = True,
    use_rule: bool = False,
) -> tuple[str, list[dict]]:
    """整页推理：模型或规则选 mode → 填槽 → 组装 PSUIP，返回 (psuip, infos)。"""
    device = device or config.DEVICE
    env = ModeSelectEnv()
    obs = env.reset(markdown_text)

    model: ModeSelectActorCritic | None = None
    if not use_rule:
        model = ModeSelectActorCritic().to(device)
        ckpt_path = Path(ckpt) if ckpt else None
        if ckpt_path and ckpt_path.exists():
            state = torch.load(ckpt_path, map_location=device, weights_only=False)
            model.load_state_dict(
                state["model"] if isinstance(state, dict) and "model" in state else state
            )
        else:
            use_rule = True
            model = None
        if model is not None:
            model.eval()

    infos: list[dict] = []
    done = False
    while not done:
        if use_rule or model is None:
            action = env.rule_action()
        else:
            mask = env.current_mask()
            obs_t = torch.tensor([obs], dtype=torch.float32, device=device)
            mask_t = torch.tensor([mask], dtype=torch.float32, device=device)
            with torch.no_grad():
                action_t, _, _ = model.act(
                    obs_t, action_mask=mask_t, deterministic=deterministic
                )
            action = int(action_t.item())
        obs, reward, done, info = env.step(action)
        info["reward"] = reward
        infos.append(info)

    psuip = assemble_document(env.fills, modes=env.history)
    return psuip, infos


def main(argv: list[str] | None = None) -> None:
    """CLI：读 Markdown，推理并落盘 *.psuip.md。"""
    parser = argparse.ArgumentParser(description="rl_orchestrator 推理")
    parser.add_argument("markdown", type=Path)
    parser.add_argument(
        "--ckpt", type=Path, default=config.MODEL_DIR / "mode_select_best.pth"
    )
    parser.add_argument("--rule", action="store_true", help="仅用规则选 mode")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)

    md = args.markdown
    if not md.exists():
        alt = Path(__file__).resolve().parents[1] / md
        if alt.exists():
            md = alt

    text = md.read_text(encoding="utf-8")
    use_rule = bool(args.rule) or not args.ckpt.exists()
    psuip, infos = infer_markdown(text, ckpt=args.ckpt, use_rule=use_rule)

    out = args.out or (config.OUTPUT_DIR / f"{md.stem}.psuip.md")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(psuip, encoding="utf-8")

    print(f"blocks={len(infos)} rule={use_rule}")
    for i, info in enumerate(infos, 1):
        print(
            f"  [{i}] mode={info.get('mode')} card={info.get('card')} "
            f"ok={info.get('validate_ok')} slots={info.get('slots')}"
        )
    print(f"saved: {out}")


if __name__ == "__main__":
    main()

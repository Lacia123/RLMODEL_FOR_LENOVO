"""
用训练好的策略对 Markdown 逐块选卡。

用法::

    python -m src_slab.RL_card_select_legacy.infer src_slab/expect/image_copy.md
    python -m src_slab.RL_card_select_legacy.infer src_slab/expect/image_copy.md --ckpt src_slab/RL_card_select_legacy/checkpoints/card_select_best.pth
"""

from __future__ import annotations

import argparse
from pathlib import Path

import torch

from . import config
from .env import CardSelectEnv
from .model import CardSelectActorCritic
from .reward import rule_select_card


def load_model(ckpt_path: Path | None = None, device: torch.device | None = None) -> CardSelectActorCritic:
    device = device or config.DEVICE
    model = CardSelectActorCritic().to(device)
    path = Path(ckpt_path or (config.MODEL_DIR / "card_select_best.pth"))
    if path.exists():
        payload = torch.load(path, map_location=device)
        state = payload["model"] if isinstance(payload, dict) and "model" in payload else payload
        model.load_state_dict(state)
        print(f"[infer] loaded {path}")
    else:
        print(f"[infer] checkpoint 不存在，使用随机初始化: {path}")
    model.eval()
    return model


def infer_markdown(
    markdown_text: str,
    model: CardSelectActorCritic,
    *,
    device: torch.device | None = None,
    deterministic: bool = True,
) -> list[dict]:
    device = device or config.DEVICE
    env = CardSelectEnv()
    obs = env.reset(markdown_text)
    rows: list[dict] = []
    done = False
    while not done:
        obs_t = torch.tensor([obs], dtype=torch.float32, device=device)
        with torch.no_grad():
            action_t, _, _ = model.act(obs_t, deterministic=deterministic)
        action = int(action_t.item())
        rule = rule_select_card(env.blocks[env.block_index])
        next_obs, reward, done, info = env.step(action)
        rows.append(
            {
                "block_index": info["block_index"],
                "type_seq": info["type_seq"],
                "card": info["card"],
                "rule_card": rule,
                "reward": reward,
            }
        )
        obs = next_obs if next_obs is not None else obs
    return rows


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Stage A 选卡推理")
    parser.add_argument("markdown", type=Path)
    parser.add_argument("--ckpt", type=Path, default=None)
    parser.add_argument("--sample", action="store_true", help="采样而非 argmax")
    args = parser.parse_args(argv)

    text = args.markdown.read_text(encoding="utf-8")
    model = load_model(args.ckpt)
    rows = infer_markdown(text, model, deterministic=not args.sample)
    for row in rows:
        types = ", ".join(row["type_seq"]) or "(empty)"
        print(
            f"[{row['block_index']}] [{types}] -> {row['card']} "
            f"(rule={row['rule_card']}, r={row['reward']:+.3f})"
        )


if __name__ == "__main__":
    main()

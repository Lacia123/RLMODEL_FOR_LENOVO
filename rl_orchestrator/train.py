"""PPO 训练入口。"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

if __package__ in (None, ""):
    _REPO_ROOT = Path(__file__).resolve().parents[1]
    if str(_REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(_REPO_ROOT))
    __package__ = "rl_orchestrator"

import numpy as np
import torch

from rl_orchestrator import config
from rl_orchestrator.model import ModeSelectActorCritic
from rl_orchestrator.ppo import ppo_update
from rl_orchestrator.rollout import iter_markdown_files, rollout_files
from rl_orchestrator.tb_logger import TBLogger


def _set_seed(seed: int) -> None:
    """固定 random / numpy / torch 随机种子。"""
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def _sample_files(files: list[Path], k: int) -> list[Path]:
    """每 epoch 无无放回抽样最多 k 篇文档。"""
    if not files:
        return []
    if len(files) <= k:
        return list(files)
    return random.sample(files, k)


def train(
    *,
    data_dir: Path | None = None,
    epochs: int | None = None,
    save_dir: Path | None = None,
    tb: bool | None = None,
    run_name: str | None = None,
) -> Path:
    """PPO 训练主循环：rollout → update → 存 best/last checkpoint，返回 best 路径。"""
    data_dir = Path(data_dir or config.DATA_DIR)
    epochs = int(epochs if epochs is not None else config.EPOCHS)
    save_dir = Path(save_dir or config.MODEL_DIR)
    save_dir.mkdir(parents=True, exist_ok=True)
    use_tb = config.TB_ENABLED if tb is None else bool(tb)

    _set_seed(config.SEED)
    device = config.DEVICE
    files = iter_markdown_files(data_dir)
    if not files:
        raise FileNotFoundError(f"未找到训练 Markdown: {data_dir}")

    model = ModeSelectActorCritic().to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=config.LEARNING_RATE)

    tb_logger: TBLogger | None = None
    if use_tb:
        tb_logger = TBLogger(run_name=run_name)
        tb_logger.log_hparams(
            {
                "lr": config.LEARNING_RATE,
                "epochs": epochs,
                "obs_dim": model.obs_dim,
                "action_dim": model.action_dim,
                "data_dir": str(data_dir),
            }
        )

    history: list[dict[str, float]] = []
    best_reward = float("-inf")
    best_path = save_dir / "mode_select_best.pth"
    t0 = time.time()
    print(f"[train] device={device} docs={len(files)} epochs={epochs} tb={use_tb}")

    try:
        for epoch in range(1, epochs + 1):
            batch_files = _sample_files(files, config.DOCS_PER_EPOCH)
            batch, roll_stats = rollout_files(model, batch_files, device=device)
            metrics = ppo_update(model, optimizer, batch, device=device)
            row = {"epoch": float(epoch), **roll_stats, **metrics}
            history.append(row)

            if tb_logger is not None:
                tb_logger.log_scalars(
                    {
                        "rollout/episode_reward": row.get("mean_episode_reward", 0.0),
                        "rollout/hit_rate": row.get("mean_hit_rate", 0.0),
                        "rollout/validate_ok": row.get("mean_validate_ok", 0.0),
                        "rollout/page_composition": row.get("mean_page_composition", 0.0),
                        "ppo/policy_loss": row.get("policy_loss", 0.0),
                        "ppo/value_loss": row.get("value_loss", 0.0),
                        "ppo/entropy": row.get("entropy", 0.0),
                        "ppo/approx_kl": row.get("approx_kl", 0.0),
                    },
                    step=epoch,
                )

            if epoch % config.LOG_EVERY == 0:
                print(
                    f"epoch={epoch:4d}  "
                    f"ep_reward={row['mean_episode_reward']:+.3f}  "
                    f"ok={row.get('mean_validate_ok', 0):.2f}  "
                    f"hit={row['mean_hit_rate']:.2f}  "
                    f"pi={row['policy_loss']:.4f}  "
                    f"ent={row['entropy']:.3f}"
                )

            if row["mean_episode_reward"] > best_reward:
                best_reward = row["mean_episode_reward"]
                torch.save(
                    {
                        "model": model.state_dict(),
                        "optimizer": optimizer.state_dict(),
                        "epoch": epoch,
                        "best_reward": best_reward,
                        "config": {"obs_dim": model.obs_dim, "action_dim": model.action_dim},
                    },
                    best_path,
                )

            if epoch % config.SAVE_EVERY == 0:
                torch.save(
                    {"model": model.state_dict(), "epoch": epoch},
                    save_dir / f"mode_select_epoch_{epoch}.pth",
                )
    finally:
        if tb_logger is not None:
            tb_logger.close()

    last_path = save_dir / "mode_select_last.pth"
    torch.save({"model": model.state_dict(), "epoch": epochs}, last_path)
    (save_dir / "train_history.json").write_text(
        json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"[train] done in {time.time() - t0:.1f}s  best={best_path}")
    return best_path


def main(argv: list[str] | None = None) -> None:
    """CLI：解析 --data/--epochs 等并启动训练。"""
    parser = argparse.ArgumentParser(description="rl_orchestrator ModeSelect PPO")
    parser.add_argument("--data", type=Path, default=None)
    parser.add_argument("--epochs", type=int, default=None)
    parser.add_argument("--save-dir", type=Path, default=None)
    parser.add_argument("--run-name", type=str, default=None)
    parser.add_argument("--no-tb", action="store_true")
    args = parser.parse_args(argv)
    train(
        data_dir=args.data,
        epochs=args.epochs,
        save_dir=args.save_dir,
        tb=False if args.no_tb else None,
        run_name=args.run_name,
    )


if __name__ == "__main__":
    main()

"""
Stage A PPO 训练入口（含 TensorBoard）。

默认完全读取 ``config.py``（对齐旧 rl_core：改配置再启动）。

用法（仓库根目录）::

    python -m src_slab.RL_card_select_legacy.train
    # 或直接跑本文件（旧习惯）:
    python src_slab/RL_card_select_legacy/train.py

可选覆盖（一般不用）::

    python -m src_slab.RL_card_select_legacy.train --data data/schedule --epochs 50
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

# 支持直接 python src_slab/RL_card_select_legacy/train.py（相对导入在无父包时会失败）
if __package__ in (None, ""):
    _REPO_ROOT = Path(__file__).resolve().parents[2]
    if str(_REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(_REPO_ROOT))
    __package__ = "src_slab.RL_card_select_legacy"

import numpy as np
import torch

from src_slab.RL_card_select_legacy import config
from src_slab.RL_card_select_legacy.model import CardSelectActorCritic
from src_slab.RL_card_select_legacy.ppo import ppo_update
from src_slab.RL_card_select_legacy.rollout import iter_markdown_files, rollout_files
from src_slab.RL_card_select_legacy.tb_logger import TBLogger


def _set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def _sample_files(files: list[Path], k: int) -> list[Path]:
    if not files:
        return []
    if len(files) <= k:
        return list(files)
    return random.sample(files, k)


def _tb_payload(row: dict[str, float]) -> dict[str, float]:
    """整理写入 TensorBoard 的标量（按分组 tag）。"""
    return {
        "rollout/episode_reward": row.get("mean_episode_reward", 0.0),
        "rollout/hit_rate": row.get("mean_hit_rate", 0.0),
        "rollout/local_reward": row.get("mean_local_reward", 0.0),
        "rollout/step_composition": row.get("mean_step_composition", 0.0),
        "rollout/page_composition": row.get("mean_page_composition", 0.0),
        "rollout/n_docs": row.get("n_docs", 0.0),
        "rollout/n_steps": row.get("n_steps", 0.0),
        "ppo/policy_loss": row.get("policy_loss", 0.0),
        "ppo/value_loss": row.get("value_loss", 0.0),
        "ppo/entropy": row.get("entropy", 0.0),
        "ppo/approx_kl": row.get("approx_kl", 0.0),
    }


def train(
    *,
    data_dir: Path | None = None,
    epochs: int | None = None,
    rule_as_gold: bool | None = None,
    save_dir: Path | None = None,
    tb: bool | None = None,
    run_name: str | None = None,
) -> Path:
    data_dir = Path(data_dir or config.DATA_DIR)
    epochs = int(epochs if epochs is not None else config.EPOCHS)
    save_dir = Path(save_dir or config.MODEL_DIR)
    save_dir.mkdir(parents=True, exist_ok=True)
    use_tb = config.TB_ENABLED if tb is None else bool(tb)

    if rule_as_gold is not None:
        config.USE_RULE_AS_GOLD = bool(rule_as_gold)

    _set_seed(config.SEED)
    device = config.DEVICE

    files = iter_markdown_files(data_dir)
    if not files:
        raise FileNotFoundError(f"未找到训练 Markdown: {data_dir}")

    model = CardSelectActorCritic().to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=config.LEARNING_RATE)

    tb_logger: TBLogger | None = None
    if use_tb:
        tb_logger = TBLogger(run_name=run_name)
        tb_logger.log_hparams(
            {
                "lr": config.LEARNING_RATE,
                "gamma": config.GAMMA,
                "gae_lambda": config.GAE_LAMBDA,
                "ppo_epochs": config.PPO_EPOCHS,
                "clip": config.CLIP_EPSILON,
                "ent_coeff": config.ENT_COEFF,
                "docs_per_epoch": config.DOCS_PER_EPOCH,
                "rule_as_gold": config.USE_RULE_AS_GOLD,
                "obs_dim": model.obs_dim,
                "action_dim": model.action_dim,
                "data_dir": str(data_dir),
            }
        )

    history: list[dict[str, float]] = []
    best_reward = float("-inf")
    best_path = save_dir / "card_select_best.pth"
    t0 = time.time()

    print(
        f"[train] device={device} docs={len(files)} "
        f"epochs={epochs} rule_as_gold={config.USE_RULE_AS_GOLD} tb={use_tb}"
    )

    try:
        for epoch in range(1, epochs + 1):
            batch_files = _sample_files(files, config.DOCS_PER_EPOCH)
            batch, roll_stats = rollout_files(
                model, batch_files, device=device, deterministic=False
            )
            metrics = ppo_update(model, optimizer, batch, device=device)

            row = {
                "epoch": float(epoch),
                **roll_stats,
                **metrics,
            }
            history.append(row)

            if tb_logger is not None:
                tb_logger.log_scalars(_tb_payload(row), step=epoch)
                if epoch % max(config.LOG_EVERY, 1) == 0:
                    tb_logger.flush()

            if epoch % config.LOG_EVERY == 0:
                print(
                    f"epoch={epoch:4d}  "
                    f"ep_reward={row['mean_episode_reward']:+.3f}  "
                    f"page={row.get('mean_page_composition', 0):+.3f}  "
                    f"hit={row['mean_hit_rate']:.2f}  "
                    f"pi={row['policy_loss']:.4f}  "
                    f"v={row['value_loss']:.4f}  "
                    f"ent={row['entropy']:.3f}  "
                    f"kl={row['approx_kl']:.4f}"
                )

            if row["mean_episode_reward"] > best_reward:
                best_reward = row["mean_episode_reward"]
                torch.save(
                    {
                        "model": model.state_dict(),
                        "optimizer": optimizer.state_dict(),
                        "epoch": epoch,
                        "best_reward": best_reward,
                        "config": {
                            "obs_dim": model.obs_dim,
                            "action_dim": model.action_dim,
                        },
                    },
                    best_path,
                )
                if tb_logger is not None:
                    tb_logger.log_scalars({"train/best_episode_reward": best_reward}, step=epoch)

            if epoch % config.SAVE_EVERY == 0:
                ckpt = save_dir / f"card_select_epoch_{epoch}.pth"
                torch.save({"model": model.state_dict(), "epoch": epoch}, ckpt)
    finally:
        if tb_logger is not None:
            tb_logger.close()

    last_path = save_dir / "card_select_last.pth"
    torch.save({"model": model.state_dict(), "epoch": epochs}, last_path)
    (save_dir / "train_history.json").write_text(
        json.dumps(history, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"[train] done in {time.time() - t0:.1f}s  best={best_path}")
    if use_tb:
        print(
            f"[tb] 查看曲线: python -m src_slab.RL_card_select_legacy.run_tensorboard"
            + (f" {tb_logger.run_name}" if tb_logger else "")
        )
    return best_path


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Stage A CardSelect PPO 训练")
    parser.add_argument("--data", type=Path, default=None, help="Markdown 语料目录")
    parser.add_argument("--epochs", type=int, default=None)
    parser.add_argument("--save-dir", type=Path, default=None)
    parser.add_argument("--run-name", type=str, default=None, help="TensorBoard run 名")
    parser.add_argument("--no-tb", action="store_true", help="关闭 TensorBoard 记录")
    parser.add_argument(
        "--rule-as-gold",
        action="store_true",
        help="用规则基线作为伪金标（冷启动蒸馏）",
    )
    args = parser.parse_args(argv)
    train(
        data_dir=args.data,
        epochs=args.epochs,
        rule_as_gold=True if args.rule_as_gold else None,
        save_dir=args.save_dir,
        tb=False if args.no_tb else None,
        run_name=args.run_name,
    )


if __name__ == "__main__":
    main()

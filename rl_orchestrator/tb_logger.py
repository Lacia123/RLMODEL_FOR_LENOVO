"""TensorBoard 薄封装。"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

from . import config


class TBLogger:
    """TensorBoard SummaryWriter 薄封装。"""

    def __init__(self, log_dir: Path | str | None = None, run_name: str | None = None) -> None:
        """创建带时间戳的 run 目录并初始化 SummaryWriter。"""
        self.run_name = run_name or datetime.now().strftime("%Y%m%d_%H%M%S")
        base = Path(log_dir or config.TB_LOG_DIR)
        self.log_dir = base / self.run_name
        self.log_dir.mkdir(parents=True, exist_ok=True)
        try:
            from torch.utils.tensorboard import SummaryWriter
        except ImportError as exc:
            raise ImportError("需要 tensorboard：pip install tensorboard") from exc
        self.writer = SummaryWriter(log_dir=str(self.log_dir))
        print(f"[tb] log_dir={self.log_dir}")

    def log_scalars(self, tag_to_value: Mapping[str, float], step: int) -> None:
        """写入一组标量。"""
        for tag, value in tag_to_value.items():
            if value is None:
                continue
            try:
                self.writer.add_scalar(tag, float(value), global_step=step)
            except (TypeError, ValueError):
                continue

    def log_hparams(self, hparams: Mapping[str, Any], metrics: Mapping[str, float] | None = None) -> None:
        """写入超参（非基本类型转 str）。"""
        clean = {}
        for k, v in hparams.items():
            if isinstance(v, (int, float, str, bool)):
                clean[k] = v
            else:
                clean[k] = str(v)
        self.writer.add_hparams(clean, dict(metrics or {"init": 0.0}))

    def flush(self) -> None:
        """刷新磁盘缓冲。"""
        self.writer.flush()

    def close(self) -> None:
        """flush 并关闭 writer。"""
        self.writer.flush()
        self.writer.close()

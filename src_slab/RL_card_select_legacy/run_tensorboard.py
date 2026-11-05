"""
启动 TensorBoard 查看 Stage A 训练曲线。

用法::

    python -m src_slab.RL_card_select_legacy.run_tensorboard
    python src_slab/RL_card_select_legacy/run_tensorboard.py
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

if __package__ in (None, ""):
    _REPO_ROOT = Path(__file__).resolve().parents[2]
    if str(_REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(_REPO_ROOT))
    __package__ = "src_slab.RL_card_select_legacy"

from src_slab.RL_card_select_legacy import config


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    run_name = args[0] if args else os.getenv("TB_RUN", "").strip()

    base = Path(config.TB_LOG_DIR)
    log_dir = base / run_name if run_name else base
    if not log_dir.is_dir():
        print(f"[ERROR] log dir not found: {log_dir}")
        sys.exit(1)

    port = config.TB_PORT
    print(f"TensorBoard log dir : {log_dir}")
    if run_name:
        print(f"TensorBoard run     : {run_name}")
    print(f"TensorBoard port    : {port}")
    print(f"URL                 : http://localhost:{port}")
    print("Press Ctrl+C to stop.\n")

    tb_exe = Path(sys.executable).parent / "Scripts" / "tensorboard.exe"
    cmd = [
        str(tb_exe) if tb_exe.is_file() else "tensorboard",
        "--logdir",
        str(log_dir),
        "--port",
        str(port),
        "--bind_all",
    ]
    proc = subprocess.Popen(cmd, stdout=sys.stdout, stderr=sys.stderr)
    time.sleep(2.5)
    try:
        webbrowser.open(f"http://localhost:{port}")
    except Exception:
        pass
    try:
        proc.wait()
    except KeyboardInterrupt:
        proc.terminate()
        print("\nTensorBoard stopped.")


if __name__ == "__main__":
    main()

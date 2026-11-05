"""启动 TensorBoard。"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

if __package__ in (None, ""):
    _REPO_ROOT = Path(__file__).resolve().parents[1]
    if str(_REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(_REPO_ROOT))
    __package__ = "rl_orchestrator"

from rl_orchestrator import config


def main(argv: list[str] | None = None) -> None:
    """CLI：启动 TensorBoard，指向 log 目录或指定 run。"""
    parser = argparse.ArgumentParser()
    parser.add_argument("run_name", nargs="?", default=None)
    parser.add_argument("--port", type=int, default=config.TB_PORT)
    args = parser.parse_args(argv)
    logdir = config.TB_LOG_DIR
    if args.run_name:
        logdir = logdir / args.run_name
    cmd = [
        sys.executable,
        "-m",
        "tensorboard.main",
        "--logdir",
        str(logdir),
        "--port",
        str(args.port),
    ]
    print(" ".join(cmd))
    subprocess.run(cmd, check=False)


if __name__ == "__main__":
    main()

"""训练与路径配置。"""

from __future__ import annotations

import os
from pathlib import Path

import torch

_ORCH_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _ORCH_DIR.parent

DATA_DIR = Path(
    os.getenv(
        "ORCH_DATA_DIR",
        str(_REPO_ROOT / "data" / "exam_prep"),
    )
)
DATA_SKIP_DIR_NAMES = frozenset({"prompts", "md", "__pycache__"})

MODEL_DIR = _ORCH_DIR / "checkpoints"
MODEL_DIR.mkdir(parents=True, exist_ok=True)

TB_LOG_DIR = _ORCH_DIR / "log" / "tensorboard"
TB_LOG_DIR.mkdir(parents=True, exist_ok=True)
TB_PORT = int(os.getenv("TB_PORT", "6006"))
TB_ENABLED = True

GPU_ID = int(os.getenv("GPU_ID", os.getenv("CUDA_DEVICE", "0")))
if torch.cuda.is_available() and GPU_ID < torch.cuda.device_count():
    DEVICE = torch.device(f"cuda:{GPU_ID}")
else:
    DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

EPOCHS = 200
LEARNING_RATE = 3e-4
GAMMA = 0.95
GAE_LAMBDA = 0.95
PPO_EPOCHS = 4
CLIP_EPSILON = 0.2
ENT_COEFF = 0.02
VALUE_COEFF = 0.5
MAX_GRAD_NORM = 1.0
TARGET_KL = 0.03

DOCS_PER_EPOCH = 32
SAVE_EVERY = 20
LOG_EVERY = 1

# 不做规则自蒸馏；可选 *.modes.txt 金标
USE_RULE_AS_GOLD = False

# 奖励权重
W_FEAS = 1.2
W_COV = 0.8
W_FIT = 0.4
W_STEP_COMP = 0.3
W_PAGE = 1.0
W_GOLD = 1.0

SEED = 42
OUTPUT_DIR = _ORCH_DIR / "output"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# RL_env 渲染服务（markdown → HTML）
RL_ENV_HTML_URL = os.getenv(
    "RL_ENV_HTML_URL",
    os.getenv("MARKDOWN_TO_HTML_URL", "http://localhost:3001/api/markdown-to-html"),
)
RL_ENV_HTML_TIMEOUT = float(os.getenv("RL_ENV_HTML_TIMEOUT", "60"))
RL_ENV_HTML_WIDTH = int(os.getenv("RL_ENV_HTML_WIDTH", "800"))
RL_ENV_HTML_HEIGHT = int(os.getenv("RL_ENV_HTML_HEIGHT", "500"))

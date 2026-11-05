"""
Stage A 训练超参（对齐旧 rl_core：改本文件后直接启动训练）。

启动（仓库根目录）::

    python -m src_slab.RL_card_select_legacy.train
    python -m src_slab.RL_card_select_legacy.run_tensorboard
"""

from __future__ import annotations

import os
from pathlib import Path

import torch

# ---------------------------------------------------------------------------
# 路径（优先改这里，与旧 rl_core.config.DATA_DIR 习惯一致）
# ---------------------------------------------------------------------------

_RL_DIR = Path(__file__).resolve().parent
_SLAB_DIR = _RL_DIR.parent
_REPO_ROOT = _SLAB_DIR.parent

# 数据目录配置约定（对齐旧 rl_core）:
# - ANSWERS_MD_ROOT: 训练数据根目录
# - TRAIN_SUBDIR: 训练子目录，可写相对路径，也可直接写绝对路径
# - DATA_DIR: 训练主入口实际读取的目录（建议只改这项或前两项）
#
# 当前语料布局（均在 ANSWERS_MD_ROOT 下）:
#   schedule/        场景1 今日日程短页
#   session_menu/    场景2 课堂菜单长页
#   knowledge_card/  场景3 知识点概念卡
#   prompts/         生成提示词（.txt，不会被读取）
#   md/              其它笔记样例（默认跳过，不参与训练）
ANSWERS_MD_ROOT = r"C:\songql\songql2\Lenovo_rlmodel\data"
TRAIN_SUBDIR = r"C:\songql\songql2\Lenovo_rlmodel\data"
DATA_DIR = Path(TRAIN_SUBDIR if os.path.isabs(TRAIN_SUBDIR) else os.path.join(ANSWERS_MD_ROOT, TRAIN_SUBDIR))

# rglob 时跳过的目录名（避免把非场景语料扫进训练）
DATA_SKIP_DIR_NAMES = frozenset({"prompts", "md", "__pycache__"})

# 冒烟时改成下面两行即可:
# TRAIN_SUBDIR = r"C:\songql\songql2\Lenovo_rlmodel\src_slab\expect"
# DATA_DIR = Path(TRAIN_SUBDIR)

MODEL_DIR = _RL_DIR / "checkpoints"
MODEL_DIR.mkdir(parents=True, exist_ok=True)

# TensorBoard（对齐旧 env：log/tensorboard + TB_PORT）
TB_LOG_DIR = _RL_DIR / "log" / "tensorboard"
TB_LOG_DIR.mkdir(parents=True, exist_ok=True)
TB_PORT = int(os.getenv("TB_PORT", "6006"))
TB_ENABLED = True

# ---------------------------------------------------------------------------
# 设备（对齐旧 env：GPU_ID / CUDA_DEVICE）
# ---------------------------------------------------------------------------

GPU_ID = int(os.getenv("GPU_ID", os.getenv("CUDA_DEVICE", "0")))
if torch.cuda.is_available() and GPU_ID < torch.cuda.device_count():
    DEVICE = torch.device(f"cuda:{GPU_ID}")
else:
    DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

# ---------------------------------------------------------------------------
# PPO（参考旧 env：clip / GAE / entropy；尺度按选卡任务收紧）
# ---------------------------------------------------------------------------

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

# 每轮从 DATA_DIR 采样的文档数（语料少于该值时用全量）
DOCS_PER_EPOCH = 32
SAVE_EVERY = 20
LOG_EVERY = 1

# True：用规则基线当伪金标（冷启动）；有人工 gold 时再改 False
USE_RULE_AS_GOLD = True

SEED = 42

import os
import torch

# PPO 超参：见 提示词/训练超参数与指标日志.md（随实验更新）
# 依据 20260330_185231 系列测试：回报随 epoch 升，illegal_repeat 已≈0，type_mismatch 在 10k 后平台期
EPOCHS = 200
LEARNING_RATE = 7e-5
GAMMA = 0.95
PPO_EPOCHS = 6
CLIP_EPSILON = 0.12
GAE_LAMBDA = 0.95
ENT_COEFF = 0.027
VALUE_CLIP_EPS = 0.2
PENALTY_COEFF = 1.7
TARGET_KL = 0.2
KL_STOP_MULT = 5.0

# ANSWERS_MD_ROOT = os.path.join(os.path.dirname(__file__), '..', 'answers_md')
# TRAIN_SUBDIR = 'code_epoch_test'
# DATA_DIR = os.path.join(ANSWERS_MD_ROOT, TRAIN_SUBDIR)
# EPOCH_TEST_SUBDIR = 'epoch_test'
# EPOCH_TEST_DIR = os.path.join(ANSWERS_MD_ROOT, EPOCH_TEST_SUBDIR)
# MODEL_SAVE_PATH = os.path.join(os.path.dirname(__file__), 'models')

USE_LOAD_MODEL = False
LOAD_MODEL_PATH = r"C:\songql\songql2\MY_test_lab\topic_clustering\rl\env2\models\20251215_181435\model2_epoch_5.pth"
LOAD_WITH_OPTIMIZER = False


# 数据目录配置约定:
# - ANSWERS_MD_ROOT: 训练数据根目录
# - TRAIN_SUBDIR: 训练子目录，可写相对路径，也可直接写绝对路径
# - DATA_DIR: 训练主入口实际读取的目录（建议只改这项或前两项）
#
# 语料布局（统一训练目录）:
#   data/train_all/
#     expect/           样例
#     schedule/         场景1
#     session_menu/     场景2
#     knowledge_card/   场景3
#   prompts/、md/ 等仍跳过
# src/rl_core 的上两级为仓库根
_REPO_ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))
_PKG_ROOT = os.path.normpath(os.path.dirname(__file__))
ANSWERS_MD_ROOT = os.path.join(_REPO_ROOT, "data")
TRAIN_SUBDIR = os.path.join(ANSWERS_MD_ROOT, "train_all")
DATA_DIR = TRAIN_SUBDIR if os.path.isabs(TRAIN_SUBDIR) else os.path.join(ANSWERS_MD_ROOT, TRAIN_SUBDIR)
DATA_SKIP_DIR_NAMES = frozenset({"prompts", "md", "__pycache__", "temp"})
# 卡片 XML（先验可选；无则靠规则期望标签）
_XML_DIR_DEFAULT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "RL_tools", "card_xml"))
XML_DIR = _XML_DIR_DEFAULT
EPOCH_TEST_SUBDIR = os.path.join(DATA_DIR, "expect")
EPOCH_TEST_DIR = EPOCH_TEST_SUBDIR if os.path.isabs(EPOCH_TEST_SUBDIR) else os.path.join(ANSWERS_MD_ROOT, EPOCH_TEST_SUBDIR)
MODEL_SAVE_PATH = os.path.join(_PKG_ROOT, "Model")




GPU_ID = int(os.getenv("GPU_ID", os.getenv("CUDA_DEVICE", "0")))
if torch.cuda.is_available() and GPU_ID < torch.cuda.device_count():
    DEVICE = torch.device(f"cuda:{GPU_ID}")
else:
    DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")


MAX_WORKERS = 1
TB_PORT = int(os.getenv("TB_PORT", "6006"))

USE_SEMANTIC_FEATURES = False

# 先验调试日志：
# - True: 将每步元素的先验特征命中和 top 标签分数写入 rollout 的 scores 文件
# - False: 关闭该调试信息，减小输出体积
PRIOR_DEBUG_TO_SCORES = True
PRIOR_DEBUG_TOPK = 3

# 调试模式：
# - True: 串行（单线程）执行 rollout，便于排查问题
# - False: 使用多进程并行 rollout
DEBUG_SINGLE_THREAD_TEST = False

# 串行调试时打印每个 group/element/action/reward 细节到终端
DEBUG_VERBOSE_ROLLOUT_STEPS = False

# =====================================================================
# 奖励参数（Slab 新组件）
# =====================================================================

# --- Phase 0: 分级强约束惩罚 ---
HARD_PENALTIES = {
    'illegal_repeat':         -5.5,
    'mutex_violation':        -4.0,
    'type_mismatch_default':  -2.8,
    'type_mismatch_table':    -6.5,
    'type_mismatch_chart':    -5.0,
    'type_mismatch_code':     -3.0,
    'type_mismatch_image':    -3.8,
    'type_mismatch_img':      -3.8,
    'type_mismatch_film':     -2.5,
}

# --- Phase 1: 语义对齐 ---
SEMANTIC_MATCH_REWARD = 2.0
SEMANTIC_MISS_PENALTY = -0.5

# --- Phase 3: 结构分（MULTI_ITEM_CARDS new_item） ---
NEW_ITEM_MATCH_REWARD = 0.9
NEW_ITEM_MISS_PENALTY = -1.0

# --- Phase 4: Episode 级奖励 ---
ENABLE_EPISODE_REWARD = True

MISSING_REQUIRED_LABEL_PENALTY = -3.0
BONUS_LABEL_REWARD = 1.0

REQUIRED_LABELS = {
    'summaryCard': {'title'},
    'pairedImageTextCard': {
        'title', 'content',
        'primary_image', 'primary_title', 'primary_body',
        'secondary_image', 'secondary_title', 'secondary_body',
    },
    'heroCard': {'title'},
    'textCard': {'text_title'},
    'commonStyleServiceListDesc': {'title'},
    '[table:commonStyle]': {'table'},
    'showcaseCard': {'title'},
    'mistakesCard': set(),  # 顶层 title 可选；条目由 mistakesCardItem_* 承载
    'targetStatCard': {'title'},
}

BONUS_LABELS = {
    'summaryCard': {'text', 'commit', 'commitWide', 'topImage', 'preview'},
    'pairedImageTextCard': {'label'},
    'heroCard': {'cta_primary', 'cover_image', 'metrics'},
    'textCard': {'text_text', 'cta', 'text_subtitle'},
    'commonStyleServiceListDesc': {'icon', 'desc'},
    '[table:commonStyle]': {'title'},
    'showcaseCard': {
        'preview', 'button', 'caption',
        'imageTextItem-image', 'imageTextItem-title',
        'commonListItem-title', 'doubleImageItem-image',
    },
    'mistakesCard': {
        'title',
        *(
            f'mistakesCardItem_{sev}_{field}'
            for sev in ('normal', 'warning', 'error')
            for field in ('title', 'caption')
        ),
    },
    'targetStatCard': {'text', 'caption', 'button', 'subtitle'},
}

TYPE_MISMATCH_PENALTY = HARD_PENALTIES['type_mismatch_default']

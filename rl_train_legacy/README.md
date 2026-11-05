# rl_train_legacy（已归档）

> 新开发请使用仓库根目录 **`rl_orchestrator/`**。详见 `README_ARCHIVED.md`。

# rl_train（历史文档）

自包含的 Slab 卡片 RL 训练包（env / PPO / 解析分块），不依赖 `src/`、`src_slab/` 跨目录导入。

## 目录

```
rl_train/
  env.py, reward.py, train.py, rollout.py, ...   # 训练与环境
  tools/                                         # Markdown 解析与 md_cut 分块
  card_xml/                                      # 标签先验 XML 样本
  Model/                                         # 训练产物（运行后生成）
  README.md
```

数据使用包内 `rl_train/data/exam_prep/`（由 `config.DATA_DIR` 指向）。

## 运行（在仓库根 Lenovo_rlmodel）

```bash
# 训练
python -m rl_train.train

# 推理评测
python -m rl_train.test_model

# 极简推理
python -m rl_train.test_model2
```

也可在 `rl_train/` 目录下直接跑脚本（同级导入 `tools` / `env`）。

## 配置

编辑 [`config.py`](config.py)：

| 变量 | 含义 |
|------|------|
| `DATA_DIR` | 训练 Markdown 根目录（默认 `rl_train/data/exam_prep`） |
| `XML_DIR` | 先验 XML（默认本包 `card_xml/`） |
| `MODEL_SAVE_PATH` | 权重保存目录（默认本包 `Model/`） |
| `EPOCHS` 等 | PPO 超参 |

## 透传卡（不走 RL）

`[Topology|title=...]` + `@@@...@@@` 知识图谱会单独成块，`card_type=Topology`：
- `@​@@` 内内容原样保存
- 训练 rollout 跳过该块
- 推理/预览原样写入输出

详见 `tools/md_cut.py` 中 `PASSTHROUGH_CARD_TYPES` / `is_passthrough_card`。

## 与旧路径的关系

`src/rl_core` 与 `src_slab/tools` **暂保留**，本包为复制整理后的独立入口。新实验请优先使用 `rl_train`。

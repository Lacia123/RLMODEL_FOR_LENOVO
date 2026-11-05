# experiment_split_cardd

在 `tools2` 目录下的**独立实验**：从带 `<card:...>` 的 Step3 标注 XML 反推元素级 **group 边界**，训练轻量边界分类器，并与规则 `step2_seq` 做离线对比。

**约束**：除本目录外不修改仓库其他文件；通过 `sys.path` 只读导入 `tools2.*`。各脚本会先执行 `ensure_tools2_importable()` 再导入依赖 `tools2` 的模块，因此可从任意工作目录运行。

## 目录说明

| 路径 | 作用 |
|------|------|
| `configs/default.json` | 默认路径与分组参数 |
| `data/raw/` | 放置输入 XML（可自建软链或拷贝） |
| `data/records/` | `build_dataset.py` 输出的按文档 JSON |
| `models/` | `train_boundary.py` 导出的模型与元数据 |
| `lib/` | 可复用的小模块（XML 切段、特征、规则基线） |
| `scripts/` | 命令行入口 |

## 环境

```bash
cd C:\songql\songql2\MY_test_lab\topic_clustering\rl\env_online_data\rl
pip install -r tools2/experiment_split_cardd/requirements.txt
```

## 用法

1. 将 Step3 标注 XML 放入 `data/raw/`（或 `--xml-dir` 指定目录）。

2. 构建数据集（每篇文档一个 JSON：`element_seq` + `boundary` 对齐标签）：

```bash
python tools2/experiment_split_cardd/scripts/build_dataset.py --xml-dir tools2/experiment_split_cardd/data/raw --out-dir tools2/experiment_split_cardd/data/records
```

3. 训练（逻辑回归 + 固定特征名，输出 `joblib`）：

```bash
python tools2/experiment_split_cardd/scripts/train_boundary.py --records-dir tools2/experiment_split_cardd/data/records --out-prefix tools2/experiment_split_cardd/models/boundary_lr
```

4. 评估：边界 F1 + 与规则 step2 推断的边界对比：

```bash
python tools2/experiment_split_cardd/scripts/eval_compare_rule.py --records-dir tools2/experiment_split_cardd/data/records --model tools2/experiment_split_cardd/models/boundary_lr.joblib
```

## 标签定义

- 按 XML 顺序将文档切成若干 segment（card 内与 card 外 `none` 段与 `get_group_lib` 一致）。
- 每个 segment 内用 `parse_markdown_text_with_types` 得到元素序列；**segment 首元素**在全文中的位置标为边界 `1`，其余为 `0`。

## 模型

首期：**窗口型稀疏特征 + `sklearn.linear_model.LogisticRegression`**（`class_weight="balanced"`）。后续可在本目录替换为更复杂模型，仍不改 `tools2` 其它文件。

设计与代码说明还可参考同目录 [`IMPLEMENTATION.md`](IMPLEMENTATION.md)（与已落盘源码一致，便于查阅）。
模型结构与特征工程的原理说明见 [`PRINCIPLES.md`](PRINCIPLES.md)。

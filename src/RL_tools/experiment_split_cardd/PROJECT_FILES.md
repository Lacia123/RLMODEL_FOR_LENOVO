# 项目文件说明

本文档描述 `experiment_split_cardd` 目录下各文件/目录的职责，方便快速定位代码。

## 根目录

- `README.md`  
  项目入口说明：环境、运行命令、数据约束、输出位置。
- `PRINCIPLES.md`  
  模型与特征工程原理说明（设计动机、训练/评估流程）。
- `IMPLEMENTATION.md`  
  初版实现草案与代码对照文档（用于追溯实现过程）。
- `requirements.txt`  
  实验依赖（`scikit-learn`、`numpy`、`joblib`）。

## 配置与数据

- `configs/default.json`  
  默认参数与目录约定（`len_tol`、`repeat_min_len` 等）。
- `data/raw/`  
  输入 XML 数据目录（Step3 标注数据）。
- `data/records/`  
  `build_dataset.py` 生成的训练样本（每个文档一个 JSON）。
- `models/`  
  训练输出模型目录（`.joblib` + `.meta.json`）。

## 核心库（`lib/`）

- `lib/bootstrap.py`  
  将 `rl` 根目录注入 `sys.path`，确保可只读导入 `tools2.*`。
- `lib/step3_xml.py`  
  按 card 标签切分 XML 为有序 segment，并清洗空行/布局标签。
- `lib/dataset_doc.py`  
  将 segment 转为 `element_seq` 与 `boundary` 对齐标签。
- `lib/features.py`  
  位置级特征工程（前后窗口类型 one-hot + 结构特征）。
- `lib/rule_baseline.py`  
  将规则 `step2_seq` 映射为边界向量，用于与模型比较。

## 脚本入口（`scripts/`）

- `scripts/build_dataset.py`  
  从 `data/raw/*.xml` 构建 `data/records/*.json`。
- `scripts/train_boundary.py`  
  训练逻辑回归边界模型并保存模型与元信息。
- `scripts/eval_compare_rule.py`  
  比较模型与规则基线的边界 F1（默认按验证集文件评估）。

## 记录样本格式（`data/records/*.json`）

每个 JSON 主要字段：

- `source_file`：源 XML 文件名
- `full_markdown`：拼接后的 markdown 文本
- `type_seq`：元素类型序列
- `element_seq`：标准元素序列
- `boundary`：边界标签（与 `element_seq` 等长）

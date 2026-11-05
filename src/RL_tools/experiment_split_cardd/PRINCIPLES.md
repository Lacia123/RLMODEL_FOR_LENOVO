# experiment_split_cardd 实现原理说明

## 1. 项目目标与建模问题

本实验把“分组”问题转成**逐元素二分类**问题：

- 输入：一篇文档的 `element_seq`
- 输出：同长度的 `boundary` 向量
  - `1` 表示该元素是一个新 group 的起点
  - `0` 表示延续前一个 group

这比直接预测整段分组结构更稳定，原因是：

- 标签定义简单，监督信号明确
- 可与规则 Step2 做同维度比较（都可转成边界向量）
- 后续替换模型（RNN/Transformer）时接口不变

---

## 2. 数据来源与标签构建

### 2.1 数据来源

使用带 `<card:...>...</card:...>` 的 Step3 标注 XML 作为监督数据。

### 2.2 切段策略

在 `lib/step3_xml.py` 中，`split_step3_xml_to_tagged_segments()` 按 card 标签把整篇 XML 顺序切成 segment：

- card 内 segment：`tag = card:*`
- card 外 segment：`tag = none`

并做基础清洗：

- 去掉 layout 标签行（复用 `tools2.card_xml.strip_layout_lines`）
- 合并重复空行并去除头尾空行（`_normalize_segment_lines`）
- card segment 在转 markdown 时去掉 card 标签行（`segment_to_markdown_lines`）

### 2.3 元素与标签对齐

在 `lib/dataset_doc.py` 中，`build_document_record()` 对每个 segment：

1. 转成 markdown 文本
2. 调用 `tools2.parser.parse_markdown_text_with_types` 得到 `types_i` 和 `elems_i`
3. 生成边界标签：
   - 当前 segment 第一个元素标 `1`
   - 其余元素标 `0`
4. 将所有 segment 的元素和标签串接成整篇记录

最终每篇文档保存为一个 JSON（`scripts/build_dataset.py`），核心字段：

- `type_seq`
- `element_seq`
- `boundary`
- `source_file`

并通过 `assert_alignment()` 保证三者长度一致、首元素边界为 `1`。

---

## 3. 模型结构

### 3.1 模型选择

首版使用 `sklearn.linear_model.LogisticRegression`（`scripts/train_boundary.py`）：

- 任务：二分类（边界 / 非边界）
- 参数：
  - `solver="lbfgs"`
  - `max_iter=300`
  - `class_weight="balanced"`（处理边界正例稀疏）
  - `C` 可通过命令行调节

### 3.2 为什么选逻辑回归

- 训练快、基线稳定
- 可解释性好（特征贡献可追踪）
- 对中小规模标注数据更稳
- 便于快速验证“边界监督信号”是否有效

---

## 4. 特征工程设计

特征在 `lib/features.py` 中定义，属于“局部窗口 + 结构统计”。

### 4.1 类型 one-hot（主特征）

对三个位置编码：

- 前一个元素 `m1`
- 当前元素 `0`
- 后一个元素 `p1`

每个位置使用相同的类型词表 `KNOWN_TYPES` 做 one-hot，词表包含：

- 标题：`h1`~`h6`
- 文本：`paragraph` / `focus_paragraph` / `long_p` / `quote` / `code`
- 结构：`ul` / `ol` / `table` / `chart` / `math`
- 媒体与交互：`image` / `link` / `button` / `icon`
- 兜底：`__other__`

即模型能直接学习“类型转移模式”，例如：

- `h2 -> paragraph`
- `table -> paragraph`
- `chart -> chart`

### 4.2 数值特征（辅特征）

追加 8 个结构特征：

- `log_len_cur`：当前元素内容长度的 `log1p`
- `is_heading_cur` / `level_cur`：当前是否标题及其等级
- `is_heading_m1` / `level_m1`：前一元素是否标题及其等级
- `level_drop_from_m1`：标题等级变化（用于捕捉章节切换）
- `pos_ratio`：元素在文档中的归一化位置
- `bias`：偏置项常数 1

### 4.3 特征维度

总维度 = `3 * len(KNOWN_TYPES) + 8`  
当前 `KNOWN_TYPES` 长度为 21，因此总维度为 `71`。

`build_feature_vector()` 内有维度校验，防止特征名与向量错位。

---

## 5. 训练流程

`scripts/train_boundary.py` 流程：

1. 读取 `data/records/*.json`
2. 以**文档级**随机切分 train/val（避免同文档泄漏）
3. 展开为位置级样本 `(X, y)`：
   - `X[i] = build_feature_vector(i, elements)`
   - `y[i] = boundary[i]`
4. 训练逻辑回归模型
5. 保存：
   - 模型：`*.joblib`
   - 元信息：`*.meta.json`（特征名、训练文件、验证文件、超参）
6. 打印训练与验证的分类报告及 `boundary F1`

---

## 6. 推理与评估

### 6.1 模型推理

对单文档记录：

1. 对每个元素位置构造特征
2. 调用 `clf.predict(X)` 得到边界预测向量

### 6.2 规则基线

`lib/rule_baseline.py` 将既有 `tools2.grouping.run_grouping_pipeline` 的 `step2_seq` 映射回边界向量：

- 先通过 `rendering.item_to_pattern` + `find_match_start` 找每个 group 起点
- 再转成 `boundary` 向量（起点为 1）

### 6.3 评估方式

`scripts/eval_compare_rule.py` 对每个文档计算：

- `F1(model_boundary, gold_boundary)`
- `F1(rule_boundary, gold_boundary)`

最后输出两个均值，直接衡量模型相对规则的提升。

---

## 7. 工程隔离与可维护性

### 7.1 隔离原则

- 所有新增代码仅在 `experiment_split_cardd` 目录
- 不改 `tools2` 其他模块
- 通过 `ensure_tools2_importable()` 只读复用已有解析与规则逻辑

### 7.2 可扩展点

后续可在不改接口的前提下升级：

- 模型：逻辑回归 -> GBDT / BiLSTM / Transformer token classifier
- 特征：加入更长窗口、段落统计、card pattern 命中特征
- 推理：加入阈值与后处理（最小段长、标题优先断点等）

---

## 8. 当前方案边界与下一步建议

当前标签是“segment 首元素=边界”的弱结构标注，优点是落地快；局限是：

- segment 内部若存在细粒度主题切换，标签不会显式体现
- 线性模型对远距离依赖建模能力有限

建议下一步：

1. 保持当前管线，先积累更多标注文档
2. 增加错误案例分析（过切/欠切）
3. 在同一数据协议下升级序列模型做 A/B 对比

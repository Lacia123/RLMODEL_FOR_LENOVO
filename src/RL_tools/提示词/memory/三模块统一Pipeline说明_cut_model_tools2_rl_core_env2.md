# 三模块统一 Pipeline 说明（`cut_model` + `tools2` + `rl_core(env2)`）

## 1. 目标与边界

本文档用于统一说明三块系统在当前工程中的职责分工与串联关系：

- `cut_model`：行级分块边界学习（实验/可插拔分块模型）
- `tools2`：step1/step2/step2.5/step3 的工程化处理与产物导出
- `rl_core(env2)`：在 step3 卡片块上进行标签策略训练与测试（PPO）

目标是回答三个问题：

1. 数据如何从原始 Markdown 走到可训练样本
2. 两个模型分别做了什么
3. 训练/评测闭环如何落地与产出

---

## 2. 总体架构（一句话）

**`tools2` 负责把原始内容整理成 `md_step3` 卡片块；`rl_core(env2)` 负责在 `md_step3` 上学习“元素 -> 标签动作”的策略；`cut_model` 是可选的学习式分块能力，用于替代或增强规则分块。**

## 2.1 实际组合流程（明确结论）

这里明确区分“当前默认主链路”和“可选增强链路”：

1. **当前默认主链路（工程里实际在跑）**
   - `原始md -> tools2(step1/step2/step2.5/step3) -> rl_core(env2)训练/测试`
   - 说明：当前 `rl_core(env2)` 的 `DATA_DIR/TEST_DATA_DIR` 都直接消费 `tools2/temp/md_step3`。

2. **可选增强链路（你提出的组合）**
   - `原始md -> cut_model -> step3 -> rl_model`
   - 对应到工程可写为：
   - `原始md -> cut_model(学习式切分) -> tools2 step3(卡片标签分配) -> rl_core(env2)`
   - 说明：这条链路在逻辑上成立，适合作为上游分块优化方案；但当前不是默认唯一入口。

3. **结论（避免歧义）**
   - 你说的 `原始md -cut_model -step3 -rlmodel` 是**合理的目标组合**；
   - 目前代码默认仍以 `tools2` 内部分组流程直接产出 `md_step3` 再喂给 `rl_core(env2)`。

---

## 3. 端到端流程（从输入到评测）

### Stage A：原始输入

- 主要输入目录（默认）：`real_data/new_card/md` 或 `real_data/gen_md`
- 输入格式：Markdown 文本

### Stage B：`tools2` 分组与卡片化

由 `tools2/pipeline.py` 编排，核心入口：

- `run_grouping_pipeline(file_path)`：生成分组序列
- `run_model_pipeline(...)`：模型版 step3
- `run_rule_pipeline(...)`：规则版 step3
- `export_step_outputs(...)`：同时导出 step1/2/2.5/3

输出目录（默认在 `tools2/temp`）：

- `md_step1`
- `md_step2`
- `md_step2_5`
- `md_step3`（供 `rl_core(env2)` 使用）

### Stage C：`rl_core(env2)` 训练

训练入口：`rl_core(env2)/train.py`

- 从 `config.py` 的 `DATA_DIR` 读取 `md_step3/*.md`
- 预处理：`preprocess_markdown` / `preprocess_elements`
- 逐 block rollout：`rollout.py::process_file_rollout`
- 模型：`EnhancedTokenActorCriticV7`（PPO，按 card_type 共享骨干+分头）
- 输出：
  - 模型：`models/<run_ts>/model2_epoch_*.pth`
  - 训练日志：`log/tensorboard/<run_ts>`
  - rollout 调试：`Scores_of_each_element_in_a_single_file/*.jsonl.gz`

### Stage D：`rl_core(env2)` 评测

评测入口：`rl_core(env2)/test_model.py`

- 加载 checkpoint
- 读取 `TEST_DATA_DIR`（通常是 `tools2/temp/md_step3`）
- 对每个卡片块执行策略 rollout
- 输出：
  - `summary_*.json`
  - `details_*.json`
  - `per_file_json/*.result.json`
  - `labeled_md/*.labeled.md`
  - `rendered_pages/*.png`（可选）

---

## 4. 三模块职责拆解

## 4.1 `cut_model`（学习式切分）

定位：**学习“哪里应该切块”**，是结构切分层模型。

关键实现：

- 嵌入：`embedder.py` 使用 `SentenceTransformer("all-MiniLM-L6-v2")`，384 维句向量
- 结构特征：`features.py` 提取标题、列表、引用、代码、表格、缩进、长度、图片/图表标记
- 模型：`model.py::ChunkModel`
  - BiLSTM（2 层）编码窗口上下文
  - 拼接结构特征后 MLP 输出 1 维边界得分
- 训练：`train.py` 用 `BCEWithLogitsLoss` 做二分类
- 推理：`infer.py::split_markdown`，按阈值（0.5）切分 block

说明：该模块当前更偏“可插拔实验能力”，可以作为 `tools2` 分块策略的学习增强方向。

## 4.2 `tools2`（工程主流水线）

定位：**从原始 Markdown 到 step3 卡片化结果的主处理链路**。

核心能力：

1. 分组：step1/step2/step2.5
2. 卡片标签分配（step3）：
   - 规则模式（text / weighted）
   - 模型模式（`assignment_model.py`）
3. 全阶段导出与调试

step3 模型细节（`assignment_model.py`）：

- 模型类型：轻量 softmax 线性分类器（`model_type=softmax`）
- 训练数据：从 XML 卡片库构建（`card_xml`）
- 输入特征：group 级统计特征（元素数量、内容长度、URL/数字/字符分布、元素类型计数、table/chart/image marker 等）
- 输出：每个 group 的 card tag
- 模型文件：`linear_model.json`

说明：`tools2` 是当前生产可用的预处理与结构化产物生成层。

## 4.3 `rl_core(env2)`（策略学习与评测）

定位：**在 step3 卡片块内学习元素标签决策策略**。

训练过程：

- 环境：`CardEnv2`
- 状态：`collate_states_v7` + 结构/上下文特征
- 动作：
  - 普通卡：单标签动作
  - `feedListCard`：双动作（`new_item` + `label`）
- 约束：非法动作 mask（`label_status.blocked`）
- 学习：PPO（GAE、clip、entropy、value clip、KL 早停）
- 奖励：`illegal_repeat` / `type_mismatch` 惩罚 + 结构/语义奖励

测试过程：

- 使用与训练一致的预处理与 block 解析逻辑
- 输出全局指标与文件级细节，支持 bad case 定位

---

## 5. 两个“模型”分别做了什么（避免混淆）

当前工程至少有两种模型语义：

1. **`tools2` 的 step3 模型（softmax 线性分类）**
   - 任务：group -> card tag
   - 目标：把分组结果变成卡片标签结构

2. **`rl_core(env2)` 的 PPO 策略模型（EnhancedTokenActorCriticV7）**
   - 任务：element state -> label action（含 feedList 的双头动作）
   - 目标：在给定 card_type 内做细粒度标签决策，减少错配与非法重复

而 `cut_model` 是第三类：**边界切分模型**，主要服务上游分块质量。

---

## 6. 当前默认数据流（按目录）

1. 原始输入：`real_data/.../*.md`
2. `tools2` 导出：`tools2/temp/md_step3/*.md`
3. `rl_core(env2)` 训练读取：`config.py::DATA_DIR -> tools2/temp/md_step3`
4. `rl_core(env2)` 评测读取：`test_model.py::TEST_DATA_DIR -> tools2/temp/md_step3`
5. 评测产物：`rl_core(env2)/model_test/<model_tag>/...`

## 6.1 增强数据流（引入 `cut_model`）

当启用学习式切分时，推荐数据流为：

1. 原始输入：`real_data/.../*.md`
2. `cut_model` 输出切分边界或分块结果
3. `tools2` 基于该切分结果完成 step3 卡片化
4. `rl_core(env2)` 消费 step3 数据训练/评测

注意：启用该链路时，应固定同一评测集对比“默认链路 vs 增强链路”的 `type_mismatch`、`illegal_repeat` 与 `skipped_blocks`。

---

## 7. 推荐运行顺序（实践）

1. 先跑 `tools2/export_steps.py`，检查 step1/2/2.5/3 质量
2. 确认 `md_step3` 后，运行 `rl_core(env2)/train.py`
3. 用 `rl_core(env2)/test_model.py` 固定数据集回归
4. 重点看：
   - `grand_type_mismatch_rate`
   - `grand_illegal_repeat_rate`
   - 长尾文件 `per_file_json`

---

## 8. 风险与注意事项

- `tools2` step3 分配质量直接决定 `rl_core(env2)` 训练样本上限
- `skipped_blocks` 高会导致离线指标与真实覆盖率不一致
- `feedListCard` 对分块边界和 item 结构敏感，建议优先检查其 bad case
- 若引入 `cut_model` 替换上游分块，需先做 step2/step3 一致性回归

---

## 9. 一句话总结（可用于汇报）

**本项目采用“结构化预处理（tools2）+ 策略学习（rl_core/env2）+ 可选学习式切分增强（cut_model）”的三层架构，实现从原始 Markdown 到卡片标签决策的可训练、可评测、可回归闭环。**


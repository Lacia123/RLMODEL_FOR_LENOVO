# rl_orchestrator — 实验思路与流程

## 1. 要解决什么

**输入**：任意 Markdown（笔记、仪表盘、课表、知识卡……）  
**输出**：可在 **RL_env / Slab PSUIP** 组件库内渲染的页面（卡片序列，不是自由排版）

痛点不在「读懂数学题语义」，而在：

- 同一块内容可对应多种合法卡片，结构/布局有歧义；
- 卡片槽位、互斥、layoutMode 约束很硬，乱填会空槽、吞内容、视觉崩坏；
- 整页节奏（连续 stat 成 row、轻重搭配）要到拼完才看得出。

因此本目录做的是：**在封闭组件空间里，学会「每块选哪种可渲染模式」**，再把内容按规定填进槽位，得到可渲染、尽量不丢元素的 PSUIP。

---

## 2. 核心分工（实验假设）

| 角色 | 负责 | 不负责 |
|------|------|--------|
| **模型（RL）** | 每块选 `mode`（≈ card + layout 意图） | 不直接填槽文案 |
| **规则 `fill`** | 按 mode 把元素映射到槽 | 不决定「该不该用这张卡」 |
| **本地 `validate`** | 槽合法 / 互斥 / **元素是否用尽** | 不替代视觉审美 |
| **可选 HTML 检测** | POST RL_env，查填入内容是否真出现在 HTML | 默认不进训练环（太重） |
| **RL_env** | PSUIP → 八要素 → HTML 渲染 | 不替 Lenovo 做 mode 决策 |

**假设**：结构歧义用 RL 学；槽位填充用规则更稳、更可解释。选错 mode → 规则填不完 / 单例槽装不下 → 校验硬失败 → 负奖励，形成可学信号。

旧方案已归档对照：

- `rl_train_legacy/`：偏元素→slot  
- `src_slab/RL_card_select_legacy/`：偏块→card  

---

## 3. 端到端流程

```
Markdown
   │  md_cut 分块
   ▼
[Block₁ … Blockₙ]          ← Episode = 一篇文档
   │
   │  每步 t：
   │    特征 obs（元素直方图 + 可填可行性 + 页上下文）
   │    action_mask（非法 mode 屏蔽）
   │    模型 / 规则 → mode_t
   │         │
   │         ▼
   │    rule_fill(mode, elements) → 槽位 + sources
   │         │
   │         ▼
   │    validate（含 uncovered_elements）
   │         │
   │         ▼
   │    reward（可行性 + 覆盖 + fit + 步/页搭配）
   │
   ▼
assemble_document → PSUIP.md
   │  （可选）POST RL_env /api/markdown-to-html
   ▼
HTML 缺失检测 / 人工看页
```

**一条原则**：卡片吃得下的内容必须尽量用尽；有遗留 = 这张卡对这块不合适（训练硬负信号），而不是填槽悄悄丢掉。

正文槽例外：`text_text` / summary 的 `text` 可吸收多段正文；其它槽一元素不跨槽复用；`textCard.cta` 等单例槽只能一个（多写会被 RL_env 吞掉）。

---

## 4. 动作与状态（训练侧）

### 动作：12 个 mode

| mode | 典型 card |
|------|-----------|
| `stat_metric` | targetStatCard |
| `mistakes_list` | mistakesCard |
| `showcase_preview` / `showcase_list` | showcaseCard |
| `summary_visual` | summaryCard |
| `text_note` / `fallback_column` | textCard |
| `service_row` | commonStyleServiceListDesc |
| `table_block` | [table:commonStyle] |
| `paired_media` | pairedImageTextCard |
| `hero_block` | heroCard |
| `markdown_passthrough` | `__rawMarkdown__`（空白透传，`layout:row` 包原文） |

`action_mask` 按块信号屏蔽明显不可行的 mode；非法动作会落到 fallback 并额外扣分。

### 状态

固定维 obs（无文本 embedding）：元素类型直方图 + 填槽可行性（能否 stat/mistakes/table 等）+ 页进度与上一 mode one-hot。Mask 与 obs 分离，采样时再应用。

### 奖励（每步）

```
R = 1.2·R_feas + 0.8·R_cov + 0.4·R_fit + 0.3·R_step + 1.0·R_page [+ 金标项]
```

- **R_feas**：校验 hard（含 `uncovered_elements` / 重复单例槽）→ −1  
- **R_cov**：元素覆盖率；有遗留则 `coverage−1`  
- **R_fit**：与规则推荐 mode 是否同族  
- **R_step / R_page**：页内搭配（连续 heavy、stat 成组、fallback 过多等）  

可选 `*.modes.txt` 金标；默认 `USE_RULE_AS_GOLD=False`，不以规则自蒸馏为主。

---

## 5. 校验两层

1. **本地（训练默认）**  
   槽名合法、互斥、必填、一元素不跨槽、单例不重复、**可覆盖元素是否用尽**。  
2. **HTML（实验/抽检）**  
   `rl_env_client` POST 渲染 → `html_check` 看已填槽的 text/src/href 是否出现在 HTML。  
   能抓住「PSUIP 写了但渲染吞掉」的问题（例如历史上多写多个 `cta`）。

临时批测脚本在仓库根目录 `temp_test/`（不要放进本包内）：

```bash
python temp_test/run_fill_random.py --illegal --html-check \
  --files data/knowledge_card data/schedule data/session_menu
```

---

## 6. 目录角色

动作空间与各 card 的 PSUIP 示例见 **[CARD_REFERENCE.md](./CARD_REFERENCE.md)**。

| 模块 | 作用 |
|------|------|
| `modes.py` | mode↔card、mask、规则选 mode |
| `CARD_REFERENCE.md` | mode/card 对照与 RL_env 示例说明 |
| `signals.py` / `features.py` | 块信号与 obs |
| `fill.py` | 规则填槽 + sources |
| `schema.py` / `validate.py` | 契约与本地校验 |
| `reward.py` / `composition.py` | 逐步/页级奖励 |
| `env.py` | ModeSelectEnv：分块 episode |
| `model.py` / `ppo.py` / `rollout.py` / `train.py` | PPO 训练 |
| `infer.py` / `demo_run.py` | 推理 / 规则冒烟落盘 |
| `render_psuip.py` | 填槽结果 → PSUIP |
| `rl_env_client.py` / `html_check.py` | 可选渲染与 HTML 检测 |
| `checkpoints/` / `output/` | 权重与样例 PSUIP |

---

## 7. 怎么跑实验

```bash
# 规则基线：分块→选 mode→填槽→校验→PSUIP
python -m rl_orchestrator.demo_run eeeeee/math_final_dashboard.md

# PPO 训练（数据目录下递归 *.md）
python -m rl_orchestrator.train --data data/exam_prep --epochs 50
# 或更大语料
python -m rl_orchestrator.train --data data/train_all --epochs 50

# 用 checkpoint 推理整页
python -m rl_orchestrator.infer eeeeee/math_final_dashboard.md

# TensorBoard
python -m rl_orchestrator.run_tensorboard
```

建议实验顺序：

1. `demo_run` / `temp_test` 把填槽与 uncovered 信号调干净；  
2. 短训冒烟看 reward 与 mode 分布是否合理；  
3. 再加大 `train_all` 等语料；  
4. 抽检 `--html-check` 或人工看 RL_env 页，抓「写了但看不见」类问题。

---

## 8. 明确不做（当前范围）

- 模型 Stage B 端到端填槽（主路径仍是规则填）  
- 训练环每步调用 RL_env / Playwright（太慢；HTML 检测仅离线抽检）  
- 从旧 checkpoint 直接迁移权重（动作空间已变）  
- 开放式 UI / 非组件库布局  

---

## 9. 一句话

**rl_orchestrator = 在 Slab 卡片约束下，用 RL 学「每块用哪张卡」，用规则保证「怎么填、填得完、尽量能渲染」，用校验与可选 HTML 检测把「选错卡 / 假覆盖」变成可训练信号，最终输出整页 PSUIP。**

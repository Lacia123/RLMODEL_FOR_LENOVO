# 问题领域定位

> 你问的是一个非常重要的问题：在开始做之前，先搞清楚自己在哪个领域、跟谁对话。

---

## 你的问题本质

```
输入: 任意 Markdown 文章（多段文本，含标题、段落、列表、表格等）
输出: 一个由组件库中 Card 组成的完整页面（选 Card 类型 + 填充槽位）
约束: 满足 UI/UX 设计原则
方法: 强化学习
```

学术定义：
> **Content-Aware Template-Based Page Composition via Sequence-to-Structured-Layout Generation**
>
> 内容感知的模板式页面编排，通过序列到结构化布局生成实现。

---

## 一级领域：Content-Aware Layout Generation（内容感知布局生成）

这是你所属的**最大领域**，2023-2025 年 CVPR/ICLR/EMNLP 上的热点方向。

| 维基定义 | 你的事例 |
|---------|---------|
| 给定内容（文字、图片等），自动生成视觉上协调、约束合规的布局 | 给定 markdown 文本，自动选 Card + 填槽位 = 生成页面布局 |
| 布局由多模态元素（标题、正文、图片、按钮）组成 | Card 由 icon、title、body、button 等 slot 组成 |
| 目标是提升设计美观度、内容适应性、信息传达效率 | 你的 reward function 的 5 个维度就是针对这些 |

**关键论文**：
- RALF (CVPR 2024 Oral): Retrieval-Augmented Layout Transformer
- PosterLlama (2024): LLM-based content-aware layout
- TextLap (EMNLP 2024): Text-to-Layout Planning with LLMs
- LayoutNUWA (ICLR 2024): LLM 的隐藏布局能力
- PosterO (2025): Layout Trees + LLM for generalized layout generation

---

## 二级子领域：细分定位

### 子领域 1: Template-Based Page Composition（模板式页面编排）

| 要素 | 对应 |
|------|------|
| **Template library**: 预定义的模板集合，每个模板有固定 slot | 你的 16 种 Card 组件，每种有预定义的子元素 slot |
| **Content-to-template matching**: 将内容分配到合适的模板和槽位 | RL 决策 card_type + slot_mapping |
| **组合约束**: 模板之间的兼容性、序列节奏 | 状态转移：前一个 Card 影响下一个的选择 |

**这个子领域是你最精确的定位**。它区别于自由坐标布局生成（如 RALF 预测 x,y,w,h 的 bounding box）——你不是在预测坐标，而是在做**离散的模板选择 + 槽位填充**。

### 子领域 2: Sequence-to-Structured-Layout（序列到结构化布局）

你的输入是**序列**（文章按 `##` 分块的 block 序列），输出也是**序列**（Card 序列）。这比单张海报/广告的布局生成更复杂：

| 单图布局生成 | 你的序列页面编排 |
|------------|----------------|
| 1 个 canvas，N 个元素放上去 | N 个 block，每个 block 选 1 个 Card |
| 没有时序依赖 | 块之间有序列依赖（视觉节奏） |
| 状态空间：坐标 | 状态空间：Card 类型历史 |
| 动作空间：连续坐标 | 动作空间：离散 Card × 槽位映射 |

这就是为什么你的问题天然适合 RL：序列决策有真实的状态转移。

### 子领域 3: Design Composition（设计编排）

LaDeCo (Microsoft Research, 2024) 研究**从多模态元素到设计成品的编排**。你的问题本质相同：

| LaDeCo | 你的问题 |
|--------|---------|
| 输入：多模态元素集合 | 输入：markdown 文本块 |
| 分解：Layer Planning → 逐层组合 | 分解：Block 分块 → 逐块选 Card |
| 层次化：background → midground → foreground | 层次化：banner → 内容 Card → 结束 CTA |

### 子领域 4: Constrained Optimization / Combinatorial RL（约束优化 / 组合强化学习）

你的动作空间不是连续的（不像 RALF 预测坐标），而是**离散组合**的：
- 16 种 Card × 每种 card 的变体组合 = ~100 个有效动作
- 序列长度 N blocks × 100 动作 = 巨大的组合空间
- 有硬约束（比如有表格就必须用 table 组件、无图就不能选含图变体）

这使得你的问题也落在 **Combinatorial Optimization with RL** 和 **Constrained MDP** 的交叉领域。

---

## 搜索论文应该用的关键词组合

### 英文搜索词

```
主关键词:
  "content-aware layout generation"
  "template-based page composition"
  "automatic graphic design composition"
  "document layout generation from markdown"

组合搜索:
  "content-driven template selection" + "layout"
  "structured prediction" + "document formatting"
  "sequence to layout" + "generation"
  "slot filling" + "template-based layout"
  "combinatorial optimization" + "reinforcement learning" + "layout"

方法关键词:
  "hierarchical reinforcement learning" + "document layout"
  "GRPO" + "layout generation"
  "LLM-based layout generation"
  "reward modeling" + "design quality"
  "constrained MDP" + "page composition"
```

### 中文搜索词

```
主关键词:
  内容感知布局生成
  自动化页面编排
  模板式布局生成

组合搜索:
  强化学习 + 页面布局
  序列决策 + 布局生成
  markdown 转页面 + 自动布局
  组件库 + 自动拼装 + 强化学习
```

---

## 你的问题在学术地图上的位置

```
                    ┌─────────────────────────────┐
                    │   Graphic Design Automation │  (自动化平面设计)
                    │   LaDeCo, COLE, Desigen     │
                    └─────────────┬───────────────┘
                                  │
            ┌─────────────────────┼─────────────────────┐
            │                     │                     │
    ┌───────▼───────┐   ┌────────▼────────┐   ┌────────▼────────┐
    │ Layout Gen    │   │ Design Comp.    │   │ Template-Based  │
    │ (坐标预测)     │   │ (元素编排)       │   │ Page Comp.      │ ← 你最精确
    │ RALF, PLay    │   │ LaDeCo, PosterO │   │ CTLS, MuLCO     │    的定位
    └───────────────┘   └─────────────────┘   └────────┬────────┘
                                                       │
                                          ┌────────────┼────────────┐
                                          │            │            │
                                   ┌──────▼──────┐ ┌──▼────────┐ ┌─▼──────────┐
                                   │ Seq-to-     │ │ Constrained│ │ RL for     │
                                   │ Structured  │ │ Combinator-│ │ Design     │
                                   │ Layout      │ │ ial Opt.   │ │ Policy     │
                                   └─────────────┘ └────────────┘ └────────────┘
                                   你做的事：block  你的约束：卡片    你的方法：GRPO
                                   序列→card序列    互斥+兼容规则    + RLVR
```

---

## 应该引用的关键论文（按优先级）

| 优先级 | 论文 | 会议/年份 | 为什么相关 |
|--------|------|----------|-----------|
| ★★★★★ | **LaDeCo** | arXiv Dec 2024 | 最近的元素→设计编排工作，层次化分解思路与你一致 |
| ★★★★★ | **CTLS** | 2013 (经典) | Content-Driven Template-Based Layout，概念上最接近 |
| ★★★★ | **MuLCO** | CIKM 2024 | 多页布局生成的 LLM 方法，处理序列决策 |
| ★★★★ | **TextLap** | EMNLP 2024 | 文本→布局规划，用 LLM 做布局 |
| ★★★★ | **PosterLlama** | 2024 | LLM 做内容感知布局，HTML code 格式 |
| ★★★ | **RALF** | CVPR 2024 Oral | 内容感知布局的 SOTA，retrieval augmentation |
| ★★★ | **COLE** | 2023 | 层次化图形设计生成框架 |
| ★★★ | **PosterO** | 2025 | 布局树 + LLM 的泛化布局生成 |
| ★★ | **LayoutNUWA** | ICLR 2024 | LLM 的隐藏布局能力 |
| ★★ | **Desigen** | CVPR 2024 | 可控设计模板生成 |

### RL 方法论文

| 优先级 | 论文 | 为什么相关 |
|--------|------|-----------|
| ★★★★★ | **DeepSeek-R1 / GRPO** | 你的训练算法 |
| ★★★★ | **WebGen-Agent** | 用截图+GUI Agent 评分作 dense reward |
| ★★★ | **LaySPA** | LLM agent + 空间推理 + hybrid reward |
| ★★★ | **Agent-R1** | LLM Agent 的 MDP 统一框架 + masked policy |

---

## 与最接近的领域的关键差异（你的创新点）

| 维度 | Content-Aware Layout Gen | 你的问题 |
|------|--------------------------|---------|
| **布局表示** | 自由坐标 (x, y, w, h) | 离散模板选择 (card_type, slot_mapping) |
| **动作空间** | 连续值回归 | 离散组合选择 |
| **序列性** | 单页/单图 | 多块序列（有状态转移） |
| **约束类型** | 空间约束（不重叠、边距） | 模板约束（slot 兼容、card 互斥） |
| **评估方式** | FID, Overlap, Alignment | 渲染截图 + 设计规则验证 |
| **RL 适用性** | 不天然（空间布局是回归问题） | 天然（序列决策 + 组合选择 + 延迟奖励） |

**你的创新**：将传统"预测坐标"的布局生成问题重新定义为"在预定义组件库中的序列决策"问题，这更接近真实设计师的工作方式（选模板 → 填内容 → 看整体效果 → 调整）。

---

## 建议的论文标题方向

```
Content-Aware Template-Based Page Composition 
via Reinforcement Learning with Visual Feedback

内容感知的模板式页面编排：
基于强化学习与视觉反馈的方法
```

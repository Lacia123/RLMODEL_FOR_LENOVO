# Card 页面编排 RL 系统设计

> 基于 2025 年 RL 前沿方法（GRPO / RLVR / Visual Feedback / Hierarchical RL）
> 目标：任意 markdown → 组件库中的 Card 序列 → 渲染满意 UI 页面

---

## 0. 2025 RL 前沿与我们问题的映射

| 论文/方法 | 核心洞察 | 对我们系统的启示 |
|-----------|---------|-----------------|
| **GRPO** (DeepSeek, 2024-2025) | 去掉 Critic，用组内相对优势替代 | 不需要训练价值网络，大幅降低资源需求 |
| **RLVR** (DeepSeek-R1) | 用可验证的确定性奖励替代学习奖赏模型 | 渲染截图 → 设计规则检查 → 可程序化验证 |
| **WebGen-Agent** (CUHK, Sep 2025) | 每一步用截图+GUI Agent 评分作为密集信号 | 逐步渲染+评估 → dense reward |
| **LaySPA** (Sep 2025) | LLM agent + 空间推理 + hybrid reward | Card 序列的页面视觉评估 |
| **Text Layout + Visual Feedback** (ICLR 2026) | 简单 outcome reward > 复杂 process reward | 奖励函数应简洁，不要过度设计 |
| **Agent-R1** (Nov 2025) | LLM Agent 的 MDP 统一框架 + masked policy | 动作 masking 处理硬约束 |
| **GTPO** (Dec 2025) | 跳过负梯度更新 + 熵控制的 GRPO 稳定版 | 训练稳定性改进 |
| **MAPO** (Sep 2025) | 混合优势策略优化，自适应优势重加权 | 处理不同难度文章的差异化学习 |

---

## 1. 系统总览

```
                         ┌─────────────┐
                         │  Markdown   │
                         │  输入文章    │
                         └──────┬──────┘
                                │
                         ┌──────▼──────┐
                         │  规则分块器  │  (## 分割，不动)
                         │  plan_chunks│
                         └──────┬──────┘
                                │
                    ┌───────────▼───────────┐
                    │     RL Policy (LLM)   │
                    │   逐 block 生成决策    │
                    │                        │
                    │ Step t:                │
                    │  S_t → (card_type,     │
                    │         slot_mapping)  │
                    │                        │
                    │ 基于: GRPO (no critic)│
                    │       RLVR (可验证)   │
                    │       组内相对优势    │
                    └───────────┬───────────┘
                                │
                    ┌───────────▼───────────┐
                    │   DSL 渲染器          │
                    │   → 截图 API          │
                    │   → PNG 图像          │
                    └───────────┬───────────┘
                                │
                    ┌───────────▼───────────┐
                    │   视觉 & 设计评估      │
                    │   页面级 reward        │
                    │   (可验证+可程序化)    │
                    └───────────────────────┘
```

---

## 2. 为什么是 GRPO 而不是 PPO

### PPO 的问题

```
PPO 需要:
  1. Actor 网络  (策略)
  2. Critic 网络 (价值函数 V(s))  ← 需要额外训练一个网络
  3. GAE 计算   (V 值估计 + TD-error)
  4. KL 约束     (reference model)
```

对于我们的场景，Critic 很难训练好——"页面 Card 序列"的状态空间离散且稀疏，V(s) 估计极不稳定。

### GRPO 的优势

```
GRPO 只需要:
  1. Actor 网络  (策略)
  2. 每个 article 采样 G 个页面变体（G=4~8）
  3. 组内相对优势: A_i = (R_i - mean(R_group)) / std(R_group)
  4. 不需要 Critic、不需要 GAE、不需要 reference model
```

**GRPO 的核心公式**：

```
对每个 article，采样 G 个页面变体:
  page_1: card 序列 → 渲染 → 奖励 R_1
  page_2: card 序列 → 渲染 → 奖励 R_2
  ...
  page_G: card 序列 → 渲染 → 奖励 R_G

组内标准化:
  μ = mean(R_1...R_G),  σ = std(R_1...R_G)
  A_i = (R_i - μ) / σ        ← 相对优势

GRPO loss:
  L = - min( ratio × A_i , clip(ratio, 1-ε, 1+ε) × A_i )
  ratio = π_new(a|s) / π_old(a|s)
```

**为什么适合我们的场景**：
- 每个 article 可以采样 G 个不同的 card 序列，渲染后比较
- 不需要训练 Critic（状态空间太离散）
- 组内比较自动归一化（不同文章难度不同，但组内比较公平）

---

## 3. RLVR：用渲染结果作为可验证奖励

### 奖励来源（全部可程序计算，不需要学习 reward model）

#### 3.1 页面级输出奖励（outcome reward，最终时刻给）

```
R_outcome = 对整页渲染截图的评估:
  1. 内容完整性 (0~1): 所有 block 的文本是否都出现在页面中
  2. 结构有效性 (0~1): Card 是否合法（必选元素不缺）
  3. 布局得分 (0~1): API 返回的 "score" 字段（已有）
  4. 无溢出 (0~1): API 返回的 no overflow 字段（已有）

= mean(以上 4 项)
```

#### 3.2 设计质量规则奖励（可程序验证）

```python
R_design = 以下可验证规则的和 / 规则总数:

规则1 (~R_content_fit):
  每个 block 的 card 类型与内容意图是否匹配
  用关键词检测: promotional→heroCard/layered, list→list cards, 
                table→tableCard, comparison→paired

规则2 (~R_rhythm):
  card_type 多样性: 多样性 = distinct_types / total_blocks
  理想 0.3~0.6 → +1, <0.2 or >0.8 → 0.3

规则3 (~R_progression):
  首块是否为 banner/hero → +1/0
  尾块是否有 CTA → +1/0
  中间是否无 heroCard → +1/0

规则4 (~R_pairwise):
  相邻 card 兼容性（预定义矩阵）
  (heroCard, label) → 严重冲突 → -0.5
  (textCard, listCard) → 和谐 → +0.1

规则5 (~R_hierarchy):
  同级 section 使用相同 card 类型 → +1
  子级 card 比父级"重" → -0.5

规则6 (~R_density):
  视觉重量序列的标准差适中 → +1
  开头连续 3 个轻量 card → -0.5
```

#### 3.3 Step 级密集奖励（每步给，解决稀疏问题）

参考 WebGen-Agent 的 Step-GRPO：

```python
R_step(t) = 0.1 × R_content_fit(block_t, card_t)
           + 0.05 × R_pairwise(card_{t-1}, card_t)
```

这只是 shaping，占最终总奖励的 ~10%，避免主导策略。

### 总奖励

```python
R_total = R_outcome           # 0.30 (页面渲染结果)
        + R_design            # 0.50 (设计规则验证)
        + mean(R_step)        # 0.20 (step 级密集信号)
```

---

## 4. 训练流程：BC 预训练 → GRPO 微调

### Phase 1: 冷启动 — 规则引擎 + Behavior Cloning

```
步骤:
1. 收集 1000 篇各领域 markdown 文章
2. 每篇用规则引擎生成 "golden page" 
   → (block₁, …, blockₙ) → (card₁, …, cardₙ)
3. 用 golden data 做监督学习预训练 Actor

Loss = cross_entropy(predicted_card_logits, golden_card_labels)

训练到收敛 → 得到 "会做合理决策" 的初始策略
```

### Phase 2: GRPO 微调

```
Repeat for each article in training set:

  # Step 1: 采样 G 个页面变体
  for g in range(G):
      page_g = []
      for each block_t in article:
          card_t = sample from π_θ(block_t, history)  # 采样（有探索）
          slot_mapping_t = sample from π_θ(block_t, card_t)
          page_g.append((card_t, slot_mapping_t))
      
      # 渲染页面
      dsl_g = render_to_dsl(page_g)
      screenshot_g = call_render_api(dsl_g)
      
      # 计算奖励
      R_g = R_outcome(screenshot_g) + R_design(page_g) + mean(R_step)
  
  # Step 2: 组内标准化
  μ = mean(R₁...R_G)
  σ = std(R₁...R_G)
  for g in range(G):
      A_g = (R_g - μ) / max(σ, 1e-6)  # 优势

  # Step 3: GRPO 更新 (GTPO 稳定版)
  for each step t in each page_g:
      advantage = A_g  # 轨迹级优势（GTPO 的 trajectory-based）
      
      # 跳过负优势步（GTPO: 只做正向更新）
      if advantage <= 0:
          continue
      
      ratio = π_new(action_t | state_t) / π_old(action_t | state_t)
      clipped = clamp(ratio, 0.8, 1.2)
      loss = -min(ratio * advantage, clipped * advantage)
      
      loss.backward()
  
  optimizer.step()
```

### GTPO 改进点（相比标准 GRPO）

| GRPO 问题 | GTPO 解决 |
|-----------|----------|
| Token/step 级负梯度冲突 | 跳过 negative advantage 的 step（只做正向更新）|
| Policy collapse（策略坍缩）| 熵控制：丢弃高熵 trajectory |
| KL 正则化需要 reference model | GTPO 不需要 KL |

**针对我们场景的适配**：用 trajectory-level advantage（整个 page 的 A_g 分配给所有 step），而不是 per-step advantage。因为我们的奖励是页面级的，中间 step 不好拆。

---

## 5. 动作空间设计：层次化 + Masking

### 动作结构

```
每个 block 的动作:
  a_t = {
      card_type:   从 16 种选 1 种,
      slot_mapping: 文本片段 → card 槽位的映射
  }
```

### 层次化分解（Hierarchical RL）

不是"先选 card 再选 slot"的两步决策，而是**联合生成**：

```
策略输出:
  π(a_t | S_t) = π_card(card_type | S_t) × π_slot(mapping | S_t, card_type)
```

实现方式：Actor 输出两个 head

```
Actor 网络:
  State Encoder (GRU over blocks)
       │
       ├──→ Card Head: Linear(256, 16) → softmax → card_type
       │         │
       │         └──→ 根据选中的 card_type, 激活对应的 Slot Head
       │
       └──→ Slot Head (conditional):
               summaryCard:    Linear(256, 7) → 7 种变体
               heroCard:       Linear(256, 36) → 36 种变体组合
               multiActionCard: Linear(256, 9) → 9 种组合
               ...
```

### 动作 Masking

```python
def compute_action_mask(block_features, position):
    """
    返回 (card_mask, slot_masks_dict)
    card_mask: [16] boolean, 哪些 card 合法
    slot_masks: {card_name: [n_variants] boolean}, 每种 card 下哪些变体合法
    """
    card_mask = torch.ones(16, dtype=bool)
    
    # 硬约束1: 有表格 → 只能用 tableCommonStyle
    if block_features.has_markdown_table:
        card_mask[:] = False
        card_mask[TYPE_TABLE] = True
        return card_mask, None
    
    # 硬约束2: 第一个 block 不能用太轻的
    if position == 0:
        card_mask[TYPE_LABEL] = False
        card_mask[TYPE_LABEL_LINK] = False
    
    # 硬约束3: >6 个列表项 → 只能用列表型
    if block_features.list_item_count > 6:
        card_mask[:] = False
        for t in LIST_TYPES:
            card_mask[t] = True
    
    # 硬约束4: 无图 → mask 图片变体
    if block_features.image_count == 0:
        # 标记哪些 card 的某些变体不可用
        # (不在 card_mask 层面，在 slot_mask 层面处理)
        pass
    
    return card_mask, slot_masks  # slot_masks 针对每种 card 的可用变体
```

---

## 6. 状态编码：序列感知的历史 GRU

### 状态结构

```
S_t = concat([
    BlockEncoder(B_t),           # 128: 当前 block 的 markdown 特征
    PositionEncoding(t, N),      # 32:  位置信息
    HistoryGRU.forward(A_{t-1}), # 256: 前 t-1 步已选 Card 的 GRU 编码
    FutureSummary(B_{t+1:}),     # 64:  剩余 block 的摘要
])
Total: 480 → Linear → 256
```

### History GRU 的增量更新

```python
class HistoryGRU(nn.Module):
    def __init__(self):
        self.embed = nn.Embedding(16, 64)     # Card type embedding
        self.gru = nn.GRU(64, 256, batch_first=True)
        self.hidden = None  # 256, 每个 episode 开始时重置
    
    def update(self, card_type_idx):
        """每次选完一个 Card 后调用"""
        emb = self.embed(card_type_idx).unsqueeze(0).unsqueeze(0)  # [1,1,64]
        _, self.hidden = self.gru(emb, self.hidden)  # hidden: [1,1,256]
        return self.hidden.squeeze()
    
    def reset(self):
        self.hidden = torch.zeros(1, 1, 256)
```

**为什么 GRU 而不是 Transformer**：
- 增量推理：不必每次重新编码整个历史
- 对历史顺序天然敏感
- 参数少，训练快

---

## 7. 端到端训练示例（test1.md）

```
Article: test1.md (7 blocks)
G = 4 (每个 article 采样 4 个变体)

━━ GRPO Episode ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Rollout g=1 (随机探索, temperature=0.8):
  B₁ → heroCard_ex2 (渐变bg)     R_step=0.08
  B₂ → textCard_ex1              R_step=0.09
  B₃ → commonStyleServiceList    R_step=0.10
  B₄ → textCard_ex1              R_step=0.09
  B₅ → pairedImageTextCard       R_step=0.09
  B₆ → textCard_ex1              R_step=0.09
  B₇ → multiActionCard_ex1       R_step=0.10
  R_outcome = 0.92, R_design = 0.85
  R₁ = 0.92×0.3 + 0.85×0.5 + mean(0.64)×0.2 = 0.829

Rollout g=2 (过度保守, temperature=0.8):
  B₁ → summaryCard_ex1   (没选 hero, 保守)  R_step=0.07
  B₂ → textCard_ex1                        R_step=0.09
  B₃ → commonStyleServiceList              R_step=0.10
  B₄ → textCard_ex1                        R_step=0.09
  B₅ → summaryCard_ex1   (没用对面比较)     R_step=0.06
  B₆ → textCard_ex1                        R_step=0.09
  B₇ → confirmableCard_ex2 (没用对面互动)   R_step=0.07
  R_outcome = 0.88, R_design = 0.72
  R₂ = 0.88×0.3 + 0.72×0.5 + mean(0.57)×0.2 = 0.738

Rollout g=3 (激进探索, temperature=0.8):
  B₁ → layeredActionCard (开头用 action card) R_step=0.03
  B₂ → heroCard_ex1     (中间用 hero)        R_step=0.02
  B₃ → label            (列表信息丢失)        R_step=0.01
  B₄ → tableCommonStyle (不是表格)           R_step=0.00
  B₅ → titleCenterCard  (长文塞进居中)       R_step=0.02
  B₆ → textCard_ex1                          R_step=0.09
  B₇ → labelLink        (互动变标签)         R_step=0.01
  R_outcome = 0.55, R_design = 0.30
  R₃ = 0.55×0.3 + 0.30×0.5 + mean(0.18)×0.2 = 0.351

Rollout g=4 (中等探索, temperature=0.8):
  类似 g=1 但 B₅ 换成了 textCard
  R₄ = 0.601

━━ GRPO 组内标准化 ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

R = [0.829, 0.738, 0.351, 0.601]
μ = 0.630, σ = 0.178

A₁ = (0.829 - 0.630) / 0.178 = +1.12  ← 正优势（鼓励）
A₂ = (0.738 - 0.630) / 0.178 = +0.61  ← 正优势（鼓励）
A₃ = (0.351 - 0.630) / 0.178 = -1.57  ← 负优势（压制）
A₄ = (0.601 - 0.630) / 0.178 = -0.16  ← 负优势（压制）

━━ GTPO 更新 ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

g=1 (A=+1.12): 每个 step 的 action 被鼓励
  → heroCard_ex2 ↑↑↑↑ (开头用 hero 很好)
  → textCard_ex1 ↑↑↑ (知识段落用 textCard)
  → pairedImageTextCard ↑↑↑ (对比段落用对比 card)

g=2 (A=+0.61): 每个 step 的 action 被鼓励（但力度小于 g=1）
  → summaryCard_ex1 ↑↑ (还不错，但不如 heroCard)
  → confirmableCard_ex2 ↑ (还行)

g=3 (A=-1.57): GTPO 跳过负优势步
  → 不做更新（避免负梯度冲突破坏好 token）

g=4 (A=-0.16): GTPO 跳过负优势步
  → 不做更新

━━ ▸: 第 1 epoch 后 ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

模型学到的:
  - B₁: heroCard 的概率 ↑, layeredActionCard 的概率 ↓
  - B₃: ServiceList 的概率 ↑, label 的概率 ↓
  - B₅: pairedImageTextCard 的概率 ↑, summaryCard 的概率 ↓
  - B₇: multiActionCard 的概率 ↑, labelLink 的概率 ↓
  - 序列层面: 开头-hero, 中间-交替, 结尾-action 的节奏被强化

━━ 100 epochs 后 ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

模型稳定输出:
  B₁ → heroCard_ex2           (渐变背景, 无封面)
  B₂ → textCard_ex1           (左对齐)
  B₃ → commonStyleServiceList (5项列表)
  B₄ → textCard_ex1           (左对齐)
  B₅ → pairedImageTextCard    (双栏对比)
  B₆ → textCard_ex1           (左对齐)
  B₇ → multiActionCard_ex1    (标准多操作)
  
页面级奖励: 0.83~0.85 (vs golden 0.857)
```

---

## 8. 技术栈选型

| 组件 | 选型 | 理由 |
|------|------|------|
| **RL 算法** | GTPO (GRPO 稳定版) | 无 Critic、无 KL、跳过负梯度、熵控制 |
| **奖励来源** | RLVR (渲染+规则) | 完全可程序化，不需要 reward model |
| **策略网络** | GRU over blocks + 双头输出 | 序列感知、层次化动作 |
| **预训练** | Behavior Cloning | 规则引擎生成 golden data |
| **探索策略** | Temperature annealing (1.0→0.1) | 训练早期多探索，后期收敛 |
| **组大小 G** | 4~8 | 平衡采样多样性和计算开销 |
| **训练框架** | PyTorch + 自建 GRPO trainer | 轻量、可定制 |

---

## 9. 与之前方案的关键差异

| 维度 | 之前的方案 (PPO) | 新方案 (GRPO) |
|------|-----------------|--------------|
| **Critic 网络** | 需要训练 V(s) | 不需要（组内相对优势替代）|
| **Reference Model** | KL 正则化需要 | 不需要（GTPO 熵控制替代）|
| **GAE 计算** | 需要 | 不需要（trajectory-level advantage）|
| **奖励设计** | 复杂：5 维加权 + 每维度子规则 | 简化：outcome(渲染) + design(规则) + step(shaping) |
| **训练稳定性** | Critic 难训练，方差大 | 组内标准化自动归一化，多文章难度差异自动消除 |
| **Action 空间** | 先选 variant index | 联合 card_type + slot_mapping，层次条件化 |
| **视觉闭环** | 无 | 渲染截图 → API 评分 → 反馈回奖励 |

---

## 10. 实现路线图

```
Phase 1 (1-2周): 基础设施
  □ 规则引擎完成 → 生成 golden data (1000 articles)
  □ 状态编码器 (BlockEncoder + Position + GRU + Future)
  □ 动作空间定义 (16 cards × variants)
  □ 渲染 API 集成 (已有)

Phase 2 (1周): BC 预训练
  □ Golden data 训练 Actor
  □ 验证预训练模型准确率 > 70%

Phase 3 (2周): GRPO 微调
  □ 实现 GTPO trainer
  □ G=4, 1000 articles, 5 epochs
  □ 监控: R_page 趋势, reward hacking 检测

Phase 4 (1周): 评估 & 调优
  □ test1.md 等测试文章推理
  □ A/B 对比: 规则引擎 vs RL 模型
  □ 奖励权重调优
```

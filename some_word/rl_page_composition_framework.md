# RL Page Composition 方案

> 目标：输入任意 markdown，输出一个由组件库卡片序列构成的完整页面
> 核心：N 个 block 逐个做 Card 选择，页面级延迟奖励

---

## 1. 为什么这才是真正的 RL

```
Episode: 一篇文章 → N 个 block 的 Card 序列
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Block₁           Block₂           Block₃              Blockₙ
  │                │                │                    │
  ▼    a₁(Card₁)   ▼    a₂(Card₂)   ▼    a₃(Card₃)       ▼    aₙ(Cardₙ)
S₀ ────────────→ S₁ ───────────→ S₂ ───────────→ S₃ ... ──→ Sₙ (终止)
                       R₁(可选)                         └── R_page(页面级延迟奖励)
```

| 为什么是 RL | 论证 |
|------------|------|
| **状态转移** | 选择 Card₁ 后，已使用的 Card 序列变了 → 后续选择受此影响 |
| **延迟奖励** | 单块 Card 好不好看不出，整页拼完才知道节奏/层级对不对 |
| **序列依赖** | 第 5 个 block 选什么 Card，取决于前 4 个选了什么 |
| **组合优化** | N 个 block × 每块 16 种 Card = 16^N，无法穷举 |

对比：单块映射是 `argmax reward(md, card)` — 不需要 RL。多块页面编排是 `argmax reward(整页)` —— 必须 RL。

---

## 2. MDP 形式化定义

### 2.1 Episode = 一篇文章

```
输入 markdown → 分块 → [B₁, B₂, ..., Bₙ]  (N 个有序 block)
每一步 t: 处理 B_t，选择 Card_t
全部完成后: 计算页面级奖励 R_page
```

### 2.2 状态空间 S

**S_t** 是一个向量编码，包含三类信息：

```
S_t = concat([
    current_block_encoding,      # 当前 block B_t 的特征 (128 维)
    position_encoding,           # 位置 t/N, block 类型 (16 维)
    history_encoding,            # 已选 Card 序列的聚合表示 (256 维)
    future_encoding,             # 剩余 block 的摘要 (64 维)
])
总维度 ≈ 464 → 压缩到 256
```

#### A. current_block_encoding（128 维）

对 B_t 提取 markdown 特征（同之前 35 维 raw），经 MLP 编码：

```python
block_raw_features = extract_35_features(B_t.markdown)  # [35]
block_vec = MLP(block_raw_features)                     # [128]
```

#### B. position_encoding（16 维）

| 维度 | 含义 |
|------|------|
| `pos_ratio` | t / N（0~1，开头接近 0，结尾接近 1）|
| `is_first` | 是否是第一个 block |
| `is_last` | 是否是最后一个 block |
| `block_type` | section / title / list / table / paragraph (5 维 one-hot) |
| `block_size_rank` | 当前 block 长度在所有 block 中的百分位 |
| `heading_level` | 是否是 h1/h2/h3... (6 维) |
| + 1 维 reserved |

#### C. history_encoding（256 维）— 关键的状态转移依赖

这就是 **真正的环境状态**：

```python
# 已选 Card 序列
chosen_cards = [card_type(Block₁), card_type(Block₂), ..., card_type(Block_{t-1})]

# 方案1: 用 GRU 增量更新（在线推理友好）
h_t = GRU(card_embedding(card_type_{t-1}), h_{t-1})  # 256 维

# 方案2: 用 Transformer 看全部历史（准确但 O(N²)）
history_vec = Transformer(chosen_card_embeddings)[-1]  # 256 维

# 方案3: 统计特征 + 最近 k 个 Card（简单但信息有限）
history_vec = concat([
    card_type_counts_so_far,          # 16 维（每种 Card 用了多少次）
    last_3_card_embeddings,           # 3 × 64 = 192 维（最近 3 个 Card）
    last_text_heavy_idx,              # 上一个"重内容"Card 距当前多远
])  # 212 维 → 256
```

**推荐方案 1（GRU）**，因为：
- 增量更新，每一步只需要上一步的 hidden + 新 action
- 天然编码了历史顺序和节奏
- 训练和推理一致

#### D. future_encoding（64 维）— 前瞻能力

Agent 需要知道"后面还有什么"来做好节奏规划：

```python
future_vec = concat([
    remaining_blocks_count,           # 还剩多少 block
    remaining_text_length_percentile, # 剩余文字量占比
    has_table_ahead,                  # 后面有没有表格
    has_code_ahead,                   # 后面有没有代码块
    has_long_block_ahead,             # 后面有没有 > 200 chars 的块
    upcoming_heading_levels,          # 后面最大/最小标题级别
    max_text_length_ahead,            # 后面最长文本块
])  # 7 维 → 64
```

### 2.3 状态转移函数 P(s'|s,a)

这是**确定性转移**（环境不是随机黑盒—— markdown 内容固定）：

```python
def transition(S_t, a_t, B_next):
    """
    S_t = (block_vec_t, pos_t, history_hidden_t, future_vec_t)
    a_t = (card_type_t, variant_t)
    
    返回 S_{t+1}
    """
    # 1. 当前 block 被消费
    # 2. history 更新
    history_hidden_{t+1} = GRU(embed(a_t.card_type), history_hidden_t)
    # 3. position 更新
    pos_{t+1} = (t+1) / N
    # 4. block 更新到下一个
    block_vec_{t+1} = encode(B_{t+1})
    # 5. future 更新（扣除 B_{t+1} 后的剩余）
    future_vec_{t+1} = compute_future(B_{t+2:})
    
    return (block_vec_{t+1}, pos_{t+1}, history_hidden_{t+1}, future_vec_{t+1})
```

**转移是确定性的** → 这意味着：不需要探索环境不确定性，可以高效 rollout。环境就是"你这篇文章的内容结构"。

### 2.4 动作空间 A

```
A = { (card_type, variant_index) for each card_type ∈ [16 types] and variant ∈ card_variants }
总大小 ≈ 120（经过有效性 mask）
```

#### 动作 Masking（环境约束）

每一步，并非所有 120 个动作都合法。根据当前 block 特征 mask 掉无效动作：

```python
def action_mask(block_features, position):
    mask = torch.ones(120)  # 1 = allowed, 0 = forbidden
    
    # 规则1: block 没有图片 → mask 掉所有含图片元素的变体
    if block_features.image_count == 0:
        mask[preview_variants] = 0
        mask[top_image_variants] = 0
        mask[cover_image_variants] = 0
    
    # 规则2: block 有 markdown 表格 → 只能选 tableCommonStyle
    if block_features.has_markdown_table:
        mask_non_table = mask.clone()
        mask_non_table[table_variant] = 1
        return mask_non_table  # 硬约束
    
    # 规则3: 第一个 block → 不能选 label/labelLink（太轻量）
    if position == 0:
        mask[label_variants] = 0
        mask[labelLink_variants] = 0
    
    # 规则4: list_item_count > 6 → 只能用列表/网格组件
    if block_features.list_item_count > 6:
        mask_non_list = mask.clone()
        mask_non_list[list_variants] = 1
        return mask_non_list
    
    # 规则5: block 无链接 → mask 所有 CTA/按钮变体
    if block_features.url_count == 0:
        mask[cta_variants] = 0
    
    return mask
```

### 2.5 奖励函数 R_page — 页面级设计质量评分

这是**整个 RL 的核心**。不同于之前单 block 的 reward，这里是 page-level，在 episode 结束时计算。

```
R_page = w₁·R_content_fit  (0.25)   每块内容匹配度求和
       + w₂·R_rhythm       (0.20)   页面视觉节奏
       + w₃·R_progression  (0.20)   页面叙事结构
       + w₄·R_hierarchy    (0.15)   信息层级一致性
       + w₅·R_pairwise     (0.10)   相邻 Card 兼容性
       + w₆·R_density      (0.10)   视觉密度分布
```

#### R_content_fit（每块匹配度）

与之前的单块 reward 一致，但这里是 sum over all blocks 后归一化：

```python
R_content_fit = Σ_t fit_score(block_t, card_t) / N

# fit_score: 0~1
# - 内容意图 vs Card 类型匹配：最高 +0.4
# - 图片数 vs 是否选了图片变体：最高 +0.3
# - 链接数 vs 是否选了 CTA：最高 +0.2
# - 文本长度 vs Card 复杂度：最高 +0.1
```

#### R_rhythm（视觉节奏）— 页面级特有

好页面的 Card 序列应该有**呼吸感**——轻重交替，不单调也不杂乱：

```python
R_rhythm = f_variety(card_sequence) × f_consistency(card_sequence)

# f_variety: Card 类型多样性
# ideal: 3~5 种不同 Card / 共 10 个 block
# 太少(1种) → 0.3, 适中(3-5种) → 1.0, 太多(>7种) → 0.5

# f_consistency: 相同 Card 不要连续出现超过 2 次
# max_consecutive_same_card: 1→1.0, 2→0.9, 3→0.5, 4+→0.1
```

#### R_progression（叙事结构）— 页面级特有

好页面的 Card 序列应该遵循**叙事弧线**：

```
开头: Hero/首屏 (heroCard / bannerImagePanel)     → 引起注意
展开: 信息型 Card (summaryCard / textCard / pairedImageTextCard)  → 传递信息
深度: 列表/表格 (commonStyleList / tableCommonStyle)              → 结构化细节
结尾: 行动型 Card (layeredActionCard / multiActionCard)          → 引导行动
```

```python
R_progression = 以下检查:
    +0.3 if first_card in {heroCard, bannerImagePanel, titleCenterCard}  # 首页正确
    +0.3 if last_card in {layeredActionCard, multiActionCard, summaryCard}  # 尾页有CTA合理
    +0.2 if 中间 block 未使用 heroCard  # heroCard 不应出现在内部
    +0.2 if 中间包含至少一个列表/表格型 card  # 结构化信息
```

#### R_hierarchy（信息层级一致性）

```python
R_hierarchy = 以下检查:
    - 同一级别的 block（同为 h2 section）使用了相同 Card → +0.4
    - 同一级别 block 使用了不同 Card → 检查是否有理由（如文字量差异大）:
      有理由 → +0.2, 无理由 → -0.3
    - 子级 block（h3 under h2）用了比父级"重"的 Card → -0.4（层级倒挂）
```

#### R_pairwise（相邻兼容性）— 人因规则

某些 Card 相邻排列时会冲突：

```python
# 硬冲突：相邻不可接受 → 扣分
HARD_CONFLICTS = {
    (heroCard, label): -0.5,        # 重→轻跳跃太大
    (heroCard, labelLink): -0.5,
    (pairedImageTextCard, label): -0.3,
}

# 软兼容：相邻和谐 → 加分
SOFT_HARMONIES = {
    (summaryCard, textCard): +0.1,       # 摘要→详情 自然过渡
    (textCard, commonStyleList): +0.15,   # 文本→列表 信息结构化
    (summaryCard, summaryCard): +0.05,    # 同类相邻 一致性
    (tableCommonStyle, textCard): +0.1,   # 表格→说明 数据解释
}

R_pairwise = Σ_{t=1}^{N-1} compatibility(card_t, card_{t+1}) / (N-1)
```

#### R_density（视觉密度分布）

检查整页的视觉重量分布：

```python
# 每块 card 的"视觉重量"
def card_visual_weight(card_type, variant):
    weights = {
        heroCard: 1.0,        # 最重
        bannerImagePanel: 0.8,
        pairedImageTextCard: 0.7,
        confirmableCard: 0.6,
        multiActionCard: 0.5,
        layeredActionCard: 0.5,
        summaryCard: 0.4,
        textCard: 0.35,
        textCenterCard: 0.35,
        tableCommonStyle: 0.3,
        commonStyleServiceList: 0.25,
        commonStyleListItemRow: 0.25,
        commonStyleList: 0.25,
        titleCenterCard: 0.15,
        label: 0.1,
        labelLink: 0.1,
    }
    return weights[card_type]

R_density = 以下检查:
    - 重量标准差过大（前半页都是 0.8+，后半页都是 0.2-）→ -0.4
    - 重量交替分布（重-轻-重-轻）→ +0.3  # 阅读节奏好
    - 前 3 块连续重量 <0.3 → -0.2  # 开头太轻，抓不住用户
```

### 2.6 中间奖励（Reward Shaping）

纯页面级奖励太稀疏（N 步才有一次信号）。引入中间奖励加速训练：

```python
R_step = 0.1 × R_content_fit(block_t, card_t)  # 每步给 10% 的匹配度奖励
                                               # 足够提供学习信号，但不主导策略
```

---

## 3. 网络架构

```
                         ┌─────────────────────────────┐
                         │       Block Encoder           │
                         │  markdown → 35 raw features   │
                         │  → MLP → 128 dim block_vec    │
                         └──────────────┬────────────────┘
                                        │
         ┌──────────────────────────────┼──────────────────────────────┐
         │                              ▼                               │
         │  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐          │
         │  │ Position    │  │ History     │  │ Future      │          │
         │  │ Encoder     │  │ GRU         │  │ Encoder     │          │
         │  │ 16 dim      │  │ 256 dim     │  │ 64 dim      │          │
         │  └──────┬──────┘  └──────┬──────┘  └──────┬──────┘          │
         │         │                │                │                 │
         │         └────────────────┼────────────────┘                 │
         │                          ▼                                   │
         │              State Encoder (concat → 464 → Linear → 256)    │
         │                          │                                   │
         │            ┌─────────────┴─────────────┐                    │
         │            ▼                           ▼                    │
         │   ┌────────────────┐          ┌────────────────┐            │
         │   │  Actor Head    │          │  Critic Head   │            │
         │   │  Linear→256    │          │  Linear→256    │            │
         │   │  → CardType    │          │  → V(s)        │            │
         │   │    (16+mask)   │          │    scalar      │            │
         │   │  → Variant     │          └────────────────┘            │
         │   │    (per-card   │                                        │
         │   │     heads)     │                                        │
         │   └────────────────┘                                        │
         └─────────────────────────────────────────────────────────────┘
```

### 关键设计决策

**共用 State Encoder，分 Actor/Critic 双头**——这是 Actor-Critic 标准架构。

**Actor 输出两个 logits**：
```python
card_type_logits = Linear(256, 16)   # 16 种 Card（应用 mask）
# 每种 Card 有其专用的子元素头（参数量小）
element_logits = {
    'summaryCard': Linear(256, N_variants_summary),  # ~24 variant logits
    'heroCard':    Linear(256, N_variants_hero),     # ~36 variant logits
    ...
}
# 最终动作：根据选中的 card_type，取其对应 variant head 的 argmax
```

**Critic 输出一个标量**：
```python
V_s = Linear(256, 1)  # 对当前状态的页面级期望回报估计
```

---

## 4. 训练方案

### 4.1 PPO（Proximal Policy Optimization）

```python
# PPO 伪代码
for episode in training_data:
    blocks = split_markdown(article)  # N 个 block
    
    # ── Rollout: 逐步构建页面 ──
    states, actions, rewards, old_log_probs = [], [], [], []
    history_hidden = zeros(256)
    
    for t, block in enumerate(blocks):
        # 构建状态
        state_t = build_state(block, t, N, history_hidden, blocks[t+1:])
        # 采样动作
        card_logits, element_logits_dict = actor(state_t)
        masked_logits = apply_action_mask(card_logits, block, t)  # 硬约束
        dist = Categorical(logits=masked_logits)
        card_idx = dist.sample()
        
        # 子元素选择
        variant_logits = element_logits_dict[card_type_name(card_idx)]
        variant_dist = Categorical(logits=variant_logits)
        variant = variant_dist.sample()
        
        action = (card_idx, variant)
        
        # 更新 history
        history_hidden = gru(action_embed(action), history_hidden)
        
        # 中间奖励
        step_reward = 0.1 * content_fit_score(block, card_idx)
        
        states.append(state_t); actions.append(action)
        rewards.append(step_reward)
        old_log_probs.append(dist.log_prob(card_idx) + variant_dist.log_prob(variant))
    
    # ── 页面级奖励 ──
    page_reward = compute_page_reward(blocks, actions)  # R_content_fit + R_rhythm + ...
    rewards[-1] += page_reward  # 把页面级奖励加到最后一个 step
    
    # ── 计算 returns 和 advantages ──
    returns = compute_gae(rewards, values, gamma=0.99, lambda_=0.95)
    advantages = returns - values
    
    # ── PPO update ──
    for _ in range(ppo_epochs):
        for batch in minibatch(states, actions, old_log_probs, advantages, returns):
            # Actor loss
            new_log_probs = actor.log_prob(batch.states, batch.actions)
            ratio = exp(new_log_probs - batch.old_log_probs)
            clipped = clip(ratio, 1-ε, 1+ε)
            actor_loss = -min(ratio * advantages, clipped * advantages)
            
            # Critic loss
            values = critic(batch.states)
            critic_loss = mse(values, batch.returns)
            
            # 总损失
            loss = actor_loss + 0.5 * critic_loss - 0.01 * entropy
            
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
```

### 4.2 训练数据

```
不需要人工标注。数据来源：
1. 规则引擎生成"达标"页面作为正样本（Behavior Cloning 预训练）
2. 随机生成"乱序"页面作为负样本（对比学习）
3. RL 自对弈：用当前模型 rollout → 评估 → 更新
```

### 4.3 冷启动：Behavior Cloning 预训练 Actor

```python
# 用规则引擎生成 5000 条好的页面
good_pages = rule_engine.generate(articles_pool)

# 预训练 Actor（监督学习）
for page in good_pages:
    for block_t, correct_card_t in zip(page.blocks, page.cards):
        state = build_state(block_t, ...)
        logits = actor(state)
        loss = cross_entropy(logits, correct_card_t)
        loss.backward()
```

然后 PPO 微调。

---

## 5. 推理流程

```python
def compose_page(markdown_text: str, model: PageComposer) -> str:
    """输入任意 markdown，输出 slab DSL 页面"""
    
    # 1. 分块
    blocks = chunk_markdown(markdown_text)  # → [Block₁ ... Blockₙ]
    
    # 2. 逐步决策
    history_hidden = zeros(256)
    chosen_cards = []
    
    for t, block in enumerate(blocks):
        state = build_state(block, t, len(blocks), history_hidden, blocks[t+1:])
        
        card_logits, element_logits = model.actor(state)
        mask = action_mask(block, t)
        card_logits = card_logits * mask + (1 - mask) * (-1e9)
        
        card_idx = argmax(card_logits)     # 推理时用 argmax（不用采样）
        variant = argmax(element_logits[card_idx])
        
        chosen_cards.append((card_idx, variant))
        history_hidden = gru(embed(card_idx), history_hidden)
    
    # 3. 渲染页面
    page_dsl = render_to_slab_dsl(blocks, chosen_cards)
    return page_dsl
```

---

## 6. 与现有 pipeline 的关系

```
现有代码路径：
  chunk_slab_markdown.py
    markdown → plan_chunks()         # 分块
            → classify_chunks_with_tools2()  # tools2 模型选 card_type
            → render_slab_markdown()          # 输出 DSL

新 RL 模型替换位置：
  markdown → plan_chunks()           # 复用现有分块逻辑
          → RL Page Composer ◄── 替换 classify_chunks_with_tools2()
          → render_slab_markdown()   # 复用现有渲染
```

---

## 7. 总结

| 维度 | 设计 |
|------|------|
| **状态** | 当前 block 特征 + 页面位置 + 已选 Card 历史 (GRU) + 剩余 block 前瞻 |
| **状态转移** | 确定性：消费 block → 更新 history GRU → 移动到下一个 block |
| **动作** | ~120 个 (card, variant)，每步按 block 特征 mask 无效动作 |
| **奖励** | 页面级：内容匹配 + 视觉节奏 + 叙事结构 + 层级一致 + 相邻兼容 + 密度分布 |
| **奖励延迟** | 主要奖励在 episode 结束时计算（中间给 10% 信号做 shaping）|
| **算法** | PPO (Actor-Critic) + Behavior Cloning 预训练 |
| **可导性** | 全部可导。环境转移是确定的，策略网络通过 GAE 梯度传播 |

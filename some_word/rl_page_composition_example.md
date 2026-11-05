# RL Page Composition 完整示例

> Markdown: `data/md/test1.md` — 英语时态与语态学习笔记
> Blocks: 7 个 `##` section，共 34 行

---

## Step 0: 分块 → 提取特征

```
输入: test1.md
分块后 7 个 block:

B₁: ## 内容概述       (text_length=116, code_blocks=0, images=0, urls=0,
                       list_items=0, has_bold=False)
B₂: ## 语言要点       (text_length=190, code_blocks=2(inline), images=0, urls=0,
                       list_items=0)
B₃: ## AI 提炼重点     (text_length=42, code_blocks=0, images=0, urls=0,
                       list_items=5) ← 编号列表
B₄: ## 地道用法       (text_length=170, code_blocks=3(inline), images=0, urls=0,
                       list_items=0)
B₅: ## 知识关联       (text_length=210, code_blocks=2(inline), images=0, urls=0,
                       has_bold=True, paragraphs=3)
B₆: ## 学习建议       (text_length=145, code_blocks=1(inline), images=0, urls=0,
                       list_items=0)
B₇: ## ✍ 互动自测    (text_length=90, has_quote=True, list_items=4(ABCD),
                       is_interactive=True)
```

---

## Step 1: Rule Engine 生成 "Golden Page"（Behavior Cloning 教师信号）

### 规则引擎的 UI/UX 推理过程

```
B₁: "内容概述" — 文章开头，概述段落
    → 规则1: position 0 = 首页锚点 → 推荐 heroCard 或 bannerImagePanel
    → 规则2: text_length=116, 无图 → 不适合 heroCard（heroCard 需要封面或强视觉）
    → 规则3: 含 code 块 → 不加图片变体
    → 决策: bannerImagePanel（以 markdown heading 做 banner）

B₂: "语言要点" — 核心知识点段落
    → 规则1: text_length=190 偏长 → 需要摘要结构
    → 规则2: 有两个 inline code(`have/has done`/`did`)→ 偏技术型内容
    → 规则3: 是知识型内容，不是行动召唤 → 不加 CTA
    → 决策: textCard (左对齐, 带 subtitle=否, 无 CTA)

B₃: "AI 提炼重点" — 5 个编号列表项
    → 规则1: list_item_count=5 → 介于 3~6 之间
    → 规则2: 每项都很短(3~5字) → 不需要长描述空间
    → 规则3: 有 visual 需求 → icon 可以帮助识别每项
    → 决策: commonStyleServiceList（网格平铺, 每项 icon+title）

B₄: "地道用法" — 实例段落
    → 与 B₂ 结构类似：长文+code→知识型
    → 规则: 与同级别 section 保持 Card 一致性
    → B₂ 用了 textCard → B₄ 也用 textCard
    → 决策: textCard (左对齐, 与 B₂ 一致)

B₅: "知识关联" — 3 段加粗标题段落
    → 规则1: paragraphs=3, 每段有 **粗体标题** → 天然适合 pairedItem 结构
    → 规则2: 没有 label 需求（内容分类不明显）
    → 决策: pairedImageTextCard (不带 label)
            primaryItem = 第一段, secondaryItem = 第二段（第三段较弱）

B₆: "学习建议" — 建议段落
    → 规则1: 含引用书名《新概念英语3》等信息
    → 规则2: text_length=145 → 需要一定展示空间
    → 规则3: 无明确 CTA → 不加按钮
    → 决策: textCard (左对齐, 与前两个 textCard 保持一致性)

B₇: "互动自测" — 选择题, 互动型
    → 规则1: 含 ABCD 选项 → is_interactive=True
    → 规则2: 需要用户行动（选择）→ 必须要有 CTA
    → 规则3: 4 个选项 → Hick 定律: 4 选项是临界值, 可接受
    → 规则4: 正文有 quote 型提问 → 需要 description 元素
    → 决策: multiActionCard (标准变体: label="互动自测",
            description=问题文本,
            primaryAction="提交答案",
            secondaryActions=["A: had been analyzing; had", 
                             "B: analyzed; has",
                             "C: was analyzing; having", 
                             "D: has been analyzing; will have"])
```

### Golden Page 结果

```
Block  Card                    Key Decisions
─────  ─────────────────────   ──────────────────────────────────
B₁     bannerImagePanel        无子元素（直接用 ## 标题）
B₂     textCard                左对齐, 无subtitle, 无cta
B₃     commonStyleServiceList  icon+title 网格, 5 项
B₄     textCard                左对齐, 无subtitle, 无cta
B₅     pairedImageTextCard     不带 label, primaryItem+secondaryItem
B₆     textCard                左对齐, 无subtitle, 无cta
B₇     multiActionCard         标准 label+description+4 secondaryActions
```

### Golden Page 的页面级奖励

```python
R_content_fit = Σ fit_score(B_t, card_t) / 7
  B₁: bannerImagePanel 开头 = 0.9
  B₂: textCard 长文 = 0.9
  B₃: ServiceList 列表 = 1.0
  B₄: textCard 实例 = 0.9
  B₅: pairedImageText 对比 = 0.85
  B₆: textCard 建议 = 0.85
  B₇: multiActionCard 互动 = 1.0
  avg = 0.914

R_rhythm:
  Card类型多样性: bannerImagePanel, textCard, ServiceList, pairedImageText, multiAction
  → 5 种不同类型 / 7 blocks → 适中偏高 → f_variety = 0.90
  相同 Card 连续出现: textCard 在 B₂/B₄/B₆ 被中间 block 隔开 → 无连续重复 → f_consistency = 1.0
  R_rhythm = 0.90 × 1.0 = 0.90

R_progression:
  开头: bannerImagePanel ✓ → +0.3
  结尾: multiActionCard ✓ → +0.3
  中间无 heroCard ✓ → +0.2
  中间有列表(ServiceList) ✓ → +0.2
  total = 1.0

R_hierarchy:
  全部是 h2 section → 同级
  其中 B₂/B₄/B₆ 都是 textCard → +0.4 (同结构一致性)
  B₅ 是 pairedImageText (有理由: 对比结构) → +0.2
  B₁ 是 banner(开头有理由) → +0.2
  B₃ 是 ServiceList(列表有理由) → +0.2
  total = 1.0

R_pairwise:
  (bannerImagePanel, textCard)      = +0.15  (banner→正文 自然过渡)
  (textCard, ServiceList)           = +0.20  (文本→列表 信息结构化)
  (ServiceList, textCard)           = +0.10  (列表→文本)
  (textCard, pairedImageTextCard)   = +0.10  (文本→图文对比)
  (pairedImageTextCard, textCard)   = +0.10  (图文→文本)
  (textCard, multiActionCard)       = +0.15  (信息→互动)
  avg = 0.133

R_density:
  视觉重量序列: [0.8, 0.35, 0.25, 0.35, 0.7, 0.35, 0.5]
  开头有 0.8(banner) → 不轻 ✓
  轻重交替: 重→中→轻→中→重→中→中 → 有呼吸感
  无连续轻量 → ✓
  R_density = 0.85

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
R_page = 0.25×0.914 + 0.20×0.90 + 0.20×1.0 
       + 0.15×1.0 + 0.10×0.133 + 0.10×0.85
       = 0.229 + 0.180 + 0.200 + 0.150 + 0.013 + 0.085
       = 0.857 ✅  golden
```

---

## Step 2: 未训练模型的随机 Rollout

模型初始权重随机，第 1 个 rollout 可能输出：

```
Block  模型选了              问题
─────  ────────────────────  ──────────────────────────────
B₁     label (纯标签)        ❌ 开头用 label 太轻 (硬约束没拦住？)
                             实际上 B₁=position 0，mask 已排除 label
                             修正: 选了 summaryCard_ex1 (默认纵向)

B₂     heroCard_ex1           ❌ 中间 block 用 heroCard
B₃     label                  ❌ 5 个列表项只用 1 个 label，信息丢失
B₄     titleCenterCard        ❌ 170 字的文本塞进居中标题格式
B₅     labelLink              ❌ 210 字关联内容用一个标签链接
B₆     tableCommonStyle       ❌ 不是表格内容却用了表格
B₇     confirmableCard_ex1    △ 不坏但不如 multiActionCard 合适

随机序列: [summaryCard, heroCard, label, titleCenterCard, 
           labelLink, tableCommonStyle, confirmableCard]
```

### Rollout 的页面级奖励（对比 Golden）

```python
R_content_fit = avg fit_score:
  B₁: summaryCard(默认) vs 概述 → 0.8  (还行，少了 banner 感)
  B₂: heroCard vs 知识点 → 0.3       (严重不匹配)
  B₃: label vs 5列表项 → 0.1         (列表信息丢失)
  B₄: titleCenterCard vs 实例 → 0.25 (居中布局不合适长文本)
  B₅: labelLink vs 知识关联 → 0.15   (内容信息完全丢失)
  B₆: tableCommonStyle vs 建议 → 0.0  (错误匹配)
  B₇: confirmableCard vs 互动 → 0.7  (还算合理但不是最优)
  avg = 0.329

R_rhythm:
  多样性: 6 种不同类型 / 7 blocks → 太多 → f_variety = 0.4
  连续性: heroCard→label 同类别无连续 → f_consistency = 1.0
  但 label→titleCenterCard→labelLink→tableCommonStyle 
  → 全是 0.1~0.15 的轻量组件连续 → 太弱
  R_rhythm = 0.4 × 1.0 × 0.6(轻组件惩罚) = 0.24

R_progression:
  开头: summaryCard 非 banner → 0.0  (不达预期但可接受)
  结尾: confirmableCard → +0.2       (有确认按钮，还行)
  中间有 heroCard → -0.2             (不应该出现)
  中间无列表/表格 → 0.0               (没有结构化信息)
  total = 0.0

R_hierarchy:
  同级别 7 个 h2: 用了 6 种不同 Card → -0.3
  层级一致 → 0.0
  total = -0.3 → clamp to 0.0

R_pairwise:
  (summaryCard, heroCard)   = -0.2   (摘要→Hero 跳跃)
  (heroCard, label)         = -0.5   (Hero→标签 极端跳跃)
  (label, titleCenterCard)  = -0.1   (两个轻组件)
  (titleCenterCard, labelLink) = -0.1
  (labelLink, tableCommonStyle) = -0.15
  (tableCommonStyle, confirmableCard) = -0.1
  avg = -0.192 → clamp to 0.0

R_density:
  重量序列: [0.4, 1.0, 0.1, 0.15, 0.1, 0.3, 0.6]
  极端波动: heroCard(1.0) 后面紧跟 label(0.1) → 断崖式下跌
  开头不重 → -0.2
  无节奏 → -0.3
  R_density = 0.3

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
R_page_random = 0.25×0.329 + 0.20×0.24 + 0.20×0.0
              + 0.15×0.0 + 0.10×0.0 + 0.10×0.30
              = 0.082 + 0.048 + 0.0 + 0.0 + 0.0 + 0.030
              = 0.160 ❌ 非常差
```

---

## Step 3: PPO 学习一个 Step 的梯度信号

```
Page-Level Return: G = 0.160

每个 step 的 Advantage:
  A_t = G - V_φ(S_t)  (Critic 预测的 baseline)

假设 Critic 预测的 V 值（初始 Critic 也随机）:

Step  Block  Action (random)           R_step    V_pred   Advantage
────  ─────  ────────────────────────  ────────  ───────  ─────────
1     B₁     summaryCard_ex1           0.08      0.15     +0.01
2     B₂     heroCard_ex1              0.03      0.15     +0.01
3     B₃     label                     0.01      0.15     +0.01
4     B₄     titleCenterCard           0.025     0.15     +0.01
5     B₅     labelLink                 0.015     0.15     +0.01
6     B₆     tableCommonStyle          0.0       0.15     +0.01
7     B₇     confirmableCard_ex1       0.07      0.15     +0.01
                                                           +页面级
                                                           G=0.160

注: 初始 Critic 对所有状态预测差不多，所以 advantage 接近均匀。
    随着训练推进，Critic 会学会区分好/坏状态，advantage 信号变清晰。
```

**PPO 梯度方向**（简化，只展示什么被鼓励/抑制）：

```
Actor logits 更新方向:

对于 B₂ (语言要点):  
  heroCard 的 logit → ↓↓↓  (被压制, 因为 B₂ 是中间 block 不该用 heroCard)
  textCard 的 logit → ↑↑↑  (被鼓励, 因为 textCard 更适合知识型长文本)

对于 B₃ (AI提炼 - 5列表):
  label 的 logit   → ↓↓↓  (被压制, 列表信息完全丢失)
  commonStyleServiceList → ↑↑↑ (被鼓励, 适合短列表)

对于 B₆ (学习建议):
  tableCommonStyle → ↓↓↓↓ (被压制, 完全错误)
  textCard         → ↑↑↑   (被鼓励, 与前文一致)
```

---

## Step 4: 训练 100 epochs 后的推理输出

```
Block  RL模型推理结果                  与 Golden 对比
─────  ────────────────────────────    ───────────
B₁     heroCard_ex2 (渐变背景,双CTA)   △ 模型学了"开头要 hero/banner"
       → badge="学习笔记"                Golden: bannerImagePanel
       → title="英语时态与语态"          偏离: heroCard 更重, 但有理由
       → subtitle=内容概述头部文本
       → cta_primary="开始学习"

B₂     textCard_ex1 (左对齐,无副Title)  ✅ 与 Golden 完全一致

B₃     commonStyleServiceList          ✅ 与 Golden 完全一致
       → 5 项: icon+title

B₄     textCard_ex1 (左对齐,无副Title)  ✅ 与 Golden 完全一致

B₅     pairedImageTextCard (不带label)  ✅ 与 Golden 完全一致
       → primaryItem=现在完成进行时
       → secondaryItem=虚拟语气

B₆     textCard_ex1 (左对齐,无副Title)  ✅ 与 Golden 完全一致

B₇     multiActionCard_ex1              ✅ 与 Golden 完全一致
       → label="互动自测"
       → primaryAction="提交答案"
       → 4 个 secondaryAction
```

**模型学会了什么（涌现行为）**：

1. **position=0 要选 banner 型 Card**——但根据具体内容（无封面图），heroCard_ex2（渐变背景）比 heroCard_ex1（封面图）更合适
2. **长文本知识段落 → textCard**——5 个 block 中有 3 个正确选了 textCard
3. **列表内容 → 列表型组件**——B₃ 的 5 项列表正确映射到 commonStyleServiceList
4. **对比结构 → pairedImageTextCard**——B₅ 的"知识关联"用双栏对比
5. **互动内容 → multiActionCard**——B₇ 的 ABCD 选择题正确映射到多操作卡片
6. **同级别 section 保持 Card 一致性**——textCard × 3（其中 3 个被 ServiceList 和 pairedImageTextCard 隔离，不连续）

### 页面级奖励对比

```
              Golden    Random    Trained
R_content_fit  0.914     0.329    0.886
R_rhythm       0.900     0.240    0.850
R_progression  1.000     0.000    0.900
R_hierarchy    1.000     0.000    1.000
R_pairwise     0.133     0.000    0.117
R_density      0.850     0.300    0.800

R_page_total   0.857     0.160    0.825  ← 从 0.16 提升到 0.83
```

---

## Step 5: 完整的训练循环（伪代码）

```python
# ━━━ 预处理 ━━━
articles = load_all_md_files()  # 1000篇教育类文章
blocks_list = [split_into_blocks(a) for a in articles]

# ━━━ Phase 1: 规则引擎生成 Golden Pages (5000 条) ━━━
golden_data = []
for blocks in blocks_list[:500]:
    golden_cards = rule_engine.compose(blocks)
    golden_data.append((blocks, golden_cards))

# ━━━ Phase 2: Behavior Cloning 预训练 (10 epochs) ━━━
for epoch in range(10):
    for blocks, golden_cards in golden_data:
        history_hidden = zeros(256)
        for t, (block, correct_card) in enumerate(zip(blocks, golden_cards)):
            state = build_state(block, t, len(blocks), history_hidden, blocks[t+1:])
            card_logits = model.actor(state)
            loss = cross_entropy(card_logits, correct_card.card_type)
            loss.backward()
            # 更新 history
            history_hidden = gru(embed(correct_card), history_hidden)
        optimizer.step()
        optimizer.zero_grad()

# ━━━ Phase 3: PPO 微调 (2000 episodes) ━━━
for episode in range(2000):
    blocks = random.choice(blocks_list)
    
    # Rollout
    history_hidden = zeros(256)
    states, actions, rewards, log_probs, values = [], [], [], [], []
    
    for t, block in enumerate(blocks):
        state = build_state(block, t, len(blocks), history_hidden, blocks[t+1:])
        card_logits = model.actor(state)
        mask = action_mask(block, t)  # 硬约束
        card_logits = card_logits * mask + (1-mask) * (-1e9)
        
        dist = Categorical(logits=card_logits)
        card_idx = dist.sample()
        log_prob = dist.log_prob(card_idx)
        
        value = model.critic(state)
        step_reward = 0.1 * content_fit_score(block, card_idx)  # 中间奖励
        
        states.append(state); actions.append(card_idx)
        rewards.append(step_reward); log_probs.append(log_prob)
        values.append(value)
        
        history_hidden = gru(model.embed(card_idx), history_hidden)
    
    # 页面级奖励
    page_reward = compute_page_reward(blocks, actions)
    rewards[-1] += page_reward  # 加到最后一个 step
    
    # GAE
    returns = compute_gae(rewards, values, gamma=0.99, lam=0.95)
    advantages = [ret - val for ret, val in zip(returns, values)]
    
    # PPO Update
    for _ in range(4):  # PPO epochs per episode
        for t, (s, a, old_lp, adv, ret) in enumerate(
            zip(states, actions, log_probs, advantages, returns)):
            
            new_lp = model.actor.log_prob(s, a)
            ratio = exp(new_lp - old_lp)
            clipped = clamp(ratio, 0.8, 1.2)
            
            actor_loss = -min(ratio * adv, clipped * adv)
            critic_loss = mse(model.critic(s), ret)
            loss = actor_loss + 0.5 * critic_loss - 0.01 * entropy(new_lp)
            
            loss.backward()
    
    optimizer.step()
    optimizer.zero_grad()
    
    if episode % 100 == 0:
        print(f"Episode {episode}: avg R_page = {avg_page_reward:.3f}")
```

---

## 关键洞察

| 洞察 | 说明 |
|------|------|
| **RL 真正发挥作用的地方** | B₁ 选 heroCard_ex2 而不是 bannerImagePanel ——— 模型自己发现渐变背景 heroCard 比 bannerImagePanel 对无图片文章更合适。这不是规则引擎教的 |
| **Critic 学的什么** | 学会了预测"看完 B₁~B₆ 的 Card 序列后，剩余页面值多少钱"——它知道如果开头太轻（label），后面补救也难 |
| **History GRU 的关键作用** | B₂/B₄/B₆ 三个都选 textCard 但不连续——GRU 的 hidden state 间断了"textCard→textCard 的节奏"，模型学会了用其他 Card 穿插 |
| **为什么需要 RL 而不是规则** | 规则引擎给了 0.857，模型给了 0.825。但规则引擎的 0.857 是硬编码的——给一篇"量子物理综述"它也按同样模式套。RL 模型会因内容语义不同而自适应节奏 |

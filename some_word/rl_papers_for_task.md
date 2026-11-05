# 强化学习解决任务：与你工作相关的论文

> 不套 Layout Generation 学术圈，直接从 RL 方法论切入。以下每篇论文都映射到你的具体场景。

---

## 1. 最核心：GRPO（训练算法）

### DeepSeek-R1 (Nature 2025)
- **论文**: [DeepSeek-R1: Incentivizing Reasoning Capability in LLMs via Reinforcement Learning](https://arxiv.org/abs/2501.12948)
- **做什么**: 不需要 Critic（价值网络），每道题采样 G 个答案，组内归一化得到相对优势，做 clipped policy update
- **对你的意义**: 
  - 你的场景：同一篇文章采样 G 个不同的 page 变体，渲染后比谁好
  - 不需要训练 V(s)（之前 PPO 方案的最大痛点）
  - 公式直接可用: `A_i = (R_i - mean_of_group) / std_of_group`

### DeepSeek-V3.2 (2025)
- **论文**: [DeepSeek-V3.2: Pushing the Frontier of Open LLMs](https://arxiv.org/abs/2512.02556)
- **做什么**: 把 reasoning、agent、alignment 三个 RL stage 合并成一个，证明 GRPO 可以在多类任务上同时训练
- **对你的意义**: 你的 reward 也是多维的（内容匹配 + 设计质量 + 布局得分），不需要分阶段训

---

## 2. 与你最像：视觉反馈 + Step 级 RL

### WebGen-Agent (ICLR 2026)
- **论文**: [WebGen-Agent: Enhancing Interactive Website Generation with Multi-Level Feedback and Step-Level RL](https://arxiv.org/abs/2509.22644)
- **做什么**: 
  - 任务：自然语言指令 → 生成网页代码 → 截图 → VLM 评分 + GUI 测试 → 反馈
  - **Step-GRPO**: 每步的截图分 + 功能分作为 dense reward（不像 DeepSeek-R1 只有结果奖励）
  - 还有 backtracking 机制：如果当前步太差，回退到之前最好的步重来
- **对你的意义**:
  ```
  你的 Step-GRPO:
    step t (选 block_t 的 card): 渲染截图 → API 返回 score → R_step(t)
    最后: R_final = mean(R_step) + R_design(全页) + R_outcome(全页渲染)
    
  关键洞察:
    每步的渲染得分给 dense signal
    全页的序列评价给 sparse signal  
    两者结合 → 训练更稳定
  ```

---

## 3. 可验证奖励（RLVR）

### RLVR 通用框架
- **核心论文**: 
  - [RLVR Explained](https://www.promptfoo.dev/blog/rlvr-explained/) (Promptfoo, Oct 2025) — 系统总结
  - [DEPO: Data-Efficient RLVR](https://arxiv.org/abs/2509.01321) — 只用 20% 数据达到 GRPO 全量效果
- **核心思想**:
  ```
  不需要人标注偏好，不需要训练 reward model
  只需要: def verifier(output) → 0.0 or 1.0 (或连续分数)
  ```
- **对你的意义**:
  ```python
  def page_verifier(markdown, card_sequence, rendered_screenshot):
      score = 0
      score += 0.3 * check_content_completeness(markdown, card_sequence)
      score += 0.2 * check_no_overflow(rendered_screenshot)    # API 返回
      score += 0.2 * check_layout_quality(rendered_screenshot)  # API 返回
      score += 0.3 * check_design_rules(card_sequence)
      return score  # 0~1
  ```
  这个 verifier 就是你的环境。不需要模拟、不需要噪声模型、完全是确定性的。

### DEPO 的启示
- 数据筛选比数据量重要：用 20% 高质量样本 + GRPO = 100% 数据的效果
- 你的场景：不是所有 markdown 都值得训练，选"内容丰富、结构多样"的文章
- 训练时动态跳过"奖励已经很高、没有探索价值"的样本

---

## 4. 组合序列决策 + Action Masking

### Physics-Aware Combinatorial Assembly (arXiv 2024)
- **论文**: [Physics-Aware Combinatorial Assembly Sequence Planning using Data-free Action Masking](https://arxiv.org/abs/2408.10162)
- **做什么**: 
  - 任务：给定目标形状，逐块摆放乐高积木（离散动作空间，组合爆炸）
  - 核心：**action mask** 实时过滤不合法动作（违反物理约束的摆放位置直接 mask 掉）
  - 效果：250+ 结构，100% 成功率
- **对你的意义**:
  ```python
  # 你的 action mask
  def compute_mask(block_t, history):
      mask = ones(16)  # 16 种 card
      
      if block_t.has_table:
          mask[:] = 0; mask[TYPE_TABLE] = 1  # 有表格 → 只能用 table
      
      if block_t.image_count == 0:
          mask[card_variants_need_image] = 0  # 无图 → mask 需要图的变体
      
      if position == 0:
          mask[TYPE_LABEL] = 0               # 首块不能用 label
      
      if history.has(heroCard) and position == 1:
          mask[TYPE_HERO] = 0                # 不能连续两个 hero
      
      return mask
  ```
  Mask 不是惩罚（负 reward），而是**让动作直接不可选**。这比惩罚高效得多——agent 根本不会在无效动作上浪费计算。

### AMPPO-DR (IEEE TITS 2024)
- **论文**: [Action Masking-Based PPO with Dual-Ring Phase Structure](https://ieeexplore.ieee.org/document/10803913)
- **做什么**: 交通信号控制，实时 mask 不合法的信号灯切换
- **启示**: mask 是处理硬约束的标准做法，不是 trick

---

## 5. 强化学习解决 LLM 推理任务：综述

### Survey of RL for Large Reasoning Models (Sep 2025)
- **论文**: [A Survey of Reinforcement Learning for Large Reasoning Models](https://arxiv.org/abs/2509.08827)
- **做什么**: 全面总结 2024-2025 年 RL 在 LLM 上的应用
- **对你最相关的章节**:
  - §3.1 Reward Design: verifiable, generative, dense, unsupervised, shaping
  - §3.2 Policy Optimization: critic-based vs critic-free (GRPO)
  - §3.3 Sampling Strategy: dynamic + structured sampling
  - §6.2 Agentic Tasks: RL for agent-based decision making

---

## 6. 论文速查表：哪篇论文解决你的什么问题

| 你的问题 | 对应论文 | 核心方法 |
|---------|---------|---------|
| 不需要 Critic 怎么训练？ | DeepSeek-R1 §Methods | GRPO: 组内相对优势替代 V(s) |
| 怎么把渲染截图变成 reward？ | WebGen-Agent §Step-GRPO | 每步截图 score → dense reward |
| reward 怎么设计才不 hack？ | RLVR + DEPO | 可验证规则 + 数据筛选 |
| card 互斥约束怎么处理？ | Combinatorial Assembly | Action mask，不是 penalty |
| 整个训练流程怎么搭？ | DeepSeek-V3.2 §3 | BC 预训练 → 单阶段 GRPO |
| 算法细节怎么看？ | RL for LRMs Survey §3 | Reward + Policy + Sampling 全景 |

---

## 7. 实战：你的训练 pipeline 逐步对照论文

```
Phase 1: BC 预训练
  ├── 规则引擎生成 golden data: (markdown → card_sequence)
  ├── 监督学习 Actor: cross_entropy on golden labels
  └── 参考: DeepSeek-R1 cold-start SFT

Phase 2: GRPO 微调
  │
  ├── 每篇文章采样 G=4 个页面变体
  │   参考: GRPO §Methods, recommend G ∈ [4, 16]
  │
  ├── 每个变体: 逐 block 选 card + 填 slot
  │   action_mask 实时过滤不合法动作
  │   参考: Combinatorial Assembly §Action Masking
  │
  ├── 渲染每个变体 → 截图 → API 评分
  │   R_step(t) = screenshot_score(block_t)
  │   参考: WebGen-Agent §Step-GRPO
  │
  ├── 页面级总奖励
  │   R_total = 0.3 × outcome + 0.5 × design_rules + 0.2 × mean(R_step)
  │   参考: RLVR §Programmatic Verifiers
  │
  ├── 组内标准化: A_i = (R_i - μ_group) / σ_group
  │   参考: GRPO §Group Relative Advantage
  │
  └── 更新: 跳过 A_i < 0 的轨迹（GTPO 稳定版）
      参考: GTPO §Skip Negative Steps
```

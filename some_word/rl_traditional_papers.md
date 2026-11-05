# RL 解决传统问题：近年论文速查（非 LLM）

> 聚焦 RL 方法论如何建模和解决实际问题。每篇附问题→MDP→收益的映射，方便对照你的场景。

---

## 1. 芯片设计 / 序列放置（最像你的问题）

### AlphaChip (Google DeepMind, Nature 2021 + Addendum 2024)
- **论文**: [A Graph Placement Methodology for Fast Chip Design](https://www.nature.com/articles/s41586-021-03544-w)
- **任务**: 芯片 floorplanning——把数百个电路模块放到芯片上
- **RL 建模**:
  ```
  状态: 当前已放置的模块 + 剩余待放置模块
  动作: 下一步放哪个模块、放在哪里
  转移: 放置一个模块 → 芯片占用状态更新
  奖励: 最终布局的线长、面积、拥塞度
  ```
- **关键设计**: 
  - Edge-GNN 编码模块间连线关系
  - 逐模块放置（不是一次性全部），所以有序列状态转移
  - 预训练：先在历史芯片上训练，再迁移到新芯片
- **与你工作的相似性**: 序列放置问题 + 离散动作 + 图约束。你选 card 序列，它放模块序列。

### Analog IC Floorplanning with GNN + RL (DATE 2025)
- **论文**: [Effective Analog ICs Floorplanning with Relational GNN and RL](https://arxiv.org/abs/2411.15212)
- **关键**: 用 Relational GCN 编码电路拓扑约束 + RL 学放置策略
- **启示**: 你的 Card 之间也有约束关系（heroCard 后不能接 label），可以类比为"Card 拓扑图"用 GNN 编码

---

## 2. 组合优化 / 路径规划（序列决策范式）

### RRNCO: Real-World VRP (2025)
- **论文**: [Neural Combinatorial Optimization for Real-World Routing](https://arxiv.org/abs/2503.16159)
- **任务**: 100 个城市的真实车辆路径规划（非欧氏距离，非对称矩阵）
- **RL 建模**:
  ```
  状态: 当前车辆位置 + 剩余未访问客户
  动作: 下一步访问哪个客户
  奖励: 路径总距离的负值（越短越好）
  训练: REINFORCE + POMO baseline
  ```
- **启示**: 离散序列决策 + 真实约束 + 用 RL 学 heuristic。你的 block 序列→card 序列完全同范式。

### VRP Survey (2025)
- **论文**: [Reinforcement Learning for the Vehicle Routing Problem: Methodologies, Applications and Research Outlook](https://orca.cardiff.ac.uk/id/eprint/181585/)
- **覆盖**: 129 篇 RL+VRP 论文的系统综述
- **价值**: 了解 RL 在离散序列决策问题上的方法论全景

---

## 3. 推荐系统 / Slate 优化（组合动作空间）

### LRF: YouTube 排序优化 (RecSys 2024)
- **论文**: [Learned Ranking Function: From Short-term Behavior to Long-term User Satisfaction](https://arxiv.org/abs/2408.06512)
- **任务**: 给定 N 个候选视频的多任务预测分（CTR、完播率等），输出最优 slate
- **核心问题**: 组合动作空间巨大（N 选 K 的 slate），但用户的点击行为有级联结构（cascade model）→ 可以把组合 Q 值分解为 item-wise Q 值
- **与你工作的相似性**: 
  - 你有 16 种 card，需要先选类型再选变体 → 也是组合动作
  - LRF 的解法：不是为每种 slate 组合学 Q，而是利用 slate 内在结构做分解
  - 你的对应：不是为每种 (card, variant) 组合学 policy，而是用双头网络分解

### 京东搜索流量调控 (CIKM 2024)
- **论文**: [MODRL-TA: Multi-Objective DRL for Traffic Allocation in E-Commerce Search](https://arxiv.org/abs/2407.15476)
- **任务**: 搜索后链路的商品位置调整，平衡 CTR/转化率/GMV
- **多目标处理**: 每个目标一个独立 Q-network → 用交叉熵方法动态融合 → 解决目标权重随时间变化的难题
- **冷启动**: 渐进式数据增强：离线模拟 → 混合 → 全部真实数据
- **启示**: 你的 reward 也是多维的（内容拟合 + 设计质量 + 布局分数），可以参考多目标 Q-learning + 动态融合

### Slate Recommendation (RecSys 2023, UCD)
- **论文**: [Scalable Deep Q-Learning for Session-Based Slate Recommendation](https://doi.org/10.1145/3604915.3608843)
- **核心**: Actor-based policy 避免对每个 candidate 计算 Q 值，推理速度提升 4x
- **启示**: 你的 16 种 card 如果用 value-based 方法需要逐 card 算 Q，actor-based 直接输出 policy 更快

---

## 4. 资源调度（多约束、动态环境）

### 车联网边缘计算综述 (IEEE TITS 2025)
- **论文**: [DRL-Based Task Scheduling and Resource Allocation for VEC: A Survey](https://ieeexplore.ieee.org/document/11173255)
- **覆盖**: 任务调度 + 资源分配 + DRL 算法的综合综述
- **启示**: 调度问题的标准 MDP 建模模板

### 无人机边缘计算 (Sensors 2025)
- **论文**: [Energy-Efficient Multi-Agent DRL Task Offloading for UAV Edge Computing](https://pmc.ncbi.nlm.nih.gov/articles/PMC12158246/)
- **方法**: MATD3（Multi-Agent TD3），多个 UAV 协同决策
- **启示**: 如果你的页面有多个独立 section 需要不同 agent 分别决策

### 数据中心流量调度 (Future Internet 2024)
- **论文**: [Multi-Agent DRL-Based Fine-Grained Traffic Scheduling in DCN](https://mdpi.com/futureinternet/futureinternet-16-00119)
- **方法**: 多 agent 协同 + INT 实时采集网络状态 → 动态选最优路径
- **启示**: 实时状态反馈 + 多 agent 决策的范式

---

## 5. 网络路由 / 拥塞控制（标准序贯决策）

### SDN 路由优化 DQN-OLSR (KSII 2024)
- **论文**: [Routing Optimization Algorithm under DRL in SDN](https://itiis.org/digital-library/manuscript/file/101747)
- **方法**: DQN + OLSR 协议融合，感知链路状态、动态选路
- **结果**: 吞吐量比纯 DQN 高 21.9%

### NDN 拥塞控制 Q-Learning (Electronics 2024)
- **论文**: [Receiver-Driven NDN Congestion Control Based on RL](https://mdpi.com/electronics/electronics-13-04609)
- **方法**: Q-Learning 动态调整 cwnd，根据 RTT、发送/接收时间等多维度状态
- **启示**: 最简单的 Q-Learning 在精确建模的状态空间下也能解决实际问题

---

## 6. 论文方法论速查

| 你的问题 | 参考哪个方向 | 哪篇论文 | 具体借鉴 |
|---------|------------|---------|---------|
| 序列决策 + 离散动作 | 组合优化 | RRNCO (VRP, 2025) | REINFORCE + POMO baseline |
| 组合动作空间分解 | 推荐系统 | LRF (RecSys 2024) | Slate Q 分解为 item-wise |
| 多目标 reward 融合 | 电商搜索 | MODRL-TA (CIKM 2024) | 多 Q + 动态权重融合 |
| 约束/拓扑感知 | 芯片设计 | AlphaChip (Nature 2021) | GNN 编码约束 + 逐元素放置 |
| 冷启动 + 在线迁移 | 电商搜索 | MODRL-TA | 离线模拟→混合→真实 |
| 状态历史编码 | 序列决策 | VRP 系列 | Attention over visited nodes |
| 双头分层动作 | 芯片+推荐 | AlphaChip + SlateQ | 先选类型再选变体 |

---

## 7. 阅读优先级建议

1. **AlphaChip** — 看它的"逐元素放置"范式，你的"逐 block 选 card"同构
2. **LRF (YouTube)** — 看它的 slate 组合动作分解，你的 card+slot 同构
3. **RRNCO (VRP)** — 看它的序列决策 + 真实约束建模
4. **MODRL-TA (京东)** — 看它的多目标 RL + 冷启动处理

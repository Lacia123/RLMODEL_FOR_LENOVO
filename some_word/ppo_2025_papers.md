# 2025 年 PPO 解决传统问题论文速查

> 聚焦传统 RL 范式的 PPO 应用，不含 LLM 推理/对齐。每篇标注领域 + 与你问题的可比性。

---

## 1. 组合优化与制造调度（最像你的序列决策）

### 1.1 Atomic-PPO: 电动出租车调度 (Feb 2025)
- **论文**: [Atomic Proximal Policy Optimization for Electric Robo-Taxi Dispatch and Charger Allocation](https://arxiv.org/abs/2502.13392)
- **领域**: 网约车调度 / 组合序列决策
- **问题**: N 辆车每步需要同时决定匹配、重定位、充电，动作空间随 N 指数爆炸
- **核心方法**:
  ```
  Atomic Action Decomposition:
    不是对每辆车独立输出 action（动作空间爆炸）
    而是把所有车的调度分解为"原子动作序列"
    每步只选一辆车的一个原子动作 → 立即更新状态 → 再选下一辆
    状态转移被显式建模（第 k 辆车的调度会改变第 k+1 辆车的可用状态）
  ```
- **结果**: 超越了 DQN、SAC、TD3 等 baseline
- **对你的启示**: 
  - 你的 block 序列 → Card 序列也是逐块决策
  - 每个 block 选完 Card 后 → 状态更新（已用 Card 历史变化）
  - Atomic 分解思想：不是一次性输出 7 个 block 的 card，而是逐块做，每步后状态转移

### 1.2 IPPO: 动态作业车间调度 (Apr 2025)
- **论文**: [Dynamic Job Shop Scheduling Under Multiple Order Disturbances Using DRL](https://journals.sagepub.com/doi/10.1177/00368504251334281)
- **领域**: 制造调度 / 动态环境
- **问题**: 订单随机到达/取消/改期，每台机器实时决定加工哪个工件
- **核心方法**:
  ```
  状态: 5 通道 2D 图像（机器状态、工件等待队列、剩余时间等）
  动作: 选哪台机器 + 处理哪个工件
  算法: IPPO（Independent PPO）→ 多 agent, 每个机器一个 agent
  ```
- **结果**: 72 种场景下超越 dispatching rules 和 DQN
- **对你的启示**: 
  - 状态用 multi-channel 编码（你的 block 特征也可以多通道）
  - IPPO 的多 agent 框架 → 如果未来每个 section 有独立 agent

### 1.3 PPO 求解柔性作业车间调度 (2025)
- **论文**: 董海, 鲁婷婷. [基于 DRL-PPO 求解柔性作业车间调度问题](https://www.arocmag.cn/abs/2024.11.0530). 计算机应用研究, 2025, 42(9).
- **领域**: 制造调度 / MDP 建模
- **问题**: 工件有多个可选机器（柔性），动态环境
- **核心设计**:
  - 状态: 机器状态、工件队列、已完成任务
  - 动作: 给工件选机器
  - 奖励: 最小化 makespan + tardiness
  - **离线训练 + 在线应用的两阶段框架**（与你直接对应）
- **结果**: 大规模实例下 makespan 降低 23.6%
- **对你的启示**: 两阶段框架（BC 冷启动 → PPO 微调）已被验证可行

### 1.4 PPO 求解普通作业车间调度 (IEEE IEEM 2024)
- **论文**: [Job Shop Scheduling Problem Using Proximal Policy Optimization](https://ieeexplore.ieee.org/document/10406397)
- **领域**: 经典 NP-hard 组合优化
- **核心**: reward scaling 技术加速收敛、离散事件仿真环境
- **结果**: PPO 超越 dispatching rules 和遗传规划超启发式

---

## 2. 无人机 / 机器人（多 agent + 复杂状态）

### 2.1 MAHPPO-AM: 无人机群通信控制 (Sep 2025)
- **论文**: [Integrated Communication and Control for Energy-Efficient UAV Swarms: A MARL Approach](https://arxiv.org/abs/2509.23905)
- **领域**: 多 agent / 混合动作空间 / 能量管理
- **问题**: 每个 UAV 选 3D 轨迹 + 资源分配，非凸 MDP
- **核心设计**:
  ```
  混合动作空间（你的场景也是混合的）:
    连续: 3D 轨迹坐标
    离散: 用户关联、beamforming 模式
    
  解法: MAHPPO-AM（多 agent hybrid PPO + action masking）
  
  Action Masking 细节:
    碰撞约束 → mask 导致碰撞的位置
    覆盖约束 → mask 无法覆盖用户的位置
    能量约束 → mask 超出能量预算的动作
  ```
- **结果**: 公平性指数 0.99，能耗降 25%
- **对你的启示**:
  - **Hybrid Action Space 处理**（你也是混合：card 离散 + 槽位可能连续）
  - **Action Masking 规范化**：硬约束用 mask，不起作用域用 reward penalty

### 2.2 GAT+EPS-PPO: 完全去中心化无人机任务卸载 (Aug 2025)
- **论文**: [Energy Efficient Task Offloading in UAV-Enabled MEC Using a Fully Decentralized DRL Approach](https://arxiv.org/abs/2508.06863)
- **领域**: 去中心化多 agent
- **核心**: GAT 做本地信息扩散 + parameter sharing PPO
- **结果**: 仅用局部通信即可超越 MADDPG
- **对你的启示**: 如果未来有多页协同编排（多个 agent 各负责一页）

### 2.3 Multi-UAV PPO: 改进 PPO 的路径规划 (Sep 2025)
- **论文**: [Outdoor Multi-UAV Collaborative Task Planning System Based on Multi-Agent and Improved PPO Algorithm](https://dl.acm.org/doi/10.1145/3760269.3760299)
- **领域**: 多 agent 任务分配
- **核心**: 结构化奖励函数 + 联合策略共享机制
- **对你的启示**: 策略共享 + 独立探索的范式

---

## 3. 供应链与库存管理（延迟奖励 + 长 horizon MDP）

### 3.1 PPO 制药库存管理 — EJOR (Jan 2025)
- **论文**: [Classical and DRL Inventory Control Policies for Pharmaceutical Supply Chains with Perishability and Non-Stationarity](https://arxiv.org/abs/2501.10895)
- **领域**: 库存控制 / 易腐品 / 非平稳需求
- **问题**: 药品有保质期、产出不确定、需求非平稳，需要决定何时订多少货
- **MDP 建模**:
  ```
  状态: 当前库存量、保质期分布、需求预测
  动作: 订货量（连续动作）
  转移: 需求消耗 + 过期报废 → 库存状态变化
  奖励: -(持有成本 + 过期损失 + 缺货损失)
  ```
- **核心发现**: PPO 在某些场景下并不比经典策略（order-up-to policy）强
  - 在复杂多变场景（高 lost sales cost）→ PPO 最优
  - 在稳定场景 → 经典策略就够了
- **对你的启示**: 
  - RL 的价值在于处理复杂约束和非平稳性（不是简单场景的过拟合）
  - 你的场景：复杂文章（多 block、多模态元素）→ RL 优势才会体现
  - **长 horizon 的 credit assignment** 是核心难点

### 3.2 PPO 全渠道零售补货+履约 (IJPR 2025)
- **论文**: [Inventory Replenishment and Fulfilment Decisions for an Omnichannel Retailer: A RL-Based Method](https://www.tandfonline.com/doi/10.1080/00207543.2025.2520596)
- **领域**: 供应链决策 / 组合动作空间
- **核心**: 用 PPO 的 clip 机制处理容量约束 —— mask 掉违反容量约束的动作
- **对你的启示**: clip + mask 双重约束保护

---

## 4. 医疗调度（多目标 + 可解释性）

### 4.1 MARL + PPO: 手术室实时调度 (Dec 2025)
- **论文**: [Multi-Agent Reinforcement Learning for Intraday Operating Rooms Scheduling under Uncertainty](https://arxiv.org/abs/2512.04918)
- **领域**: 医疗资源调度 / 紧急 vs 常规
- **问题**: 6 个手术室、8 种手术类型、随机紧急插队，平衡吞吐量+延误+加班
- **核心设计**:
  ```
  每个手术室一个 agent（共享 policy）
  动作: 下一台手术安排什么类型、什么时候开始
  奖励: -(延误² + 加班 + 未完成 penalty)
  训练: CTDE（集中训练、分散执行）+ PPO
  ```
- **结果**: 超越 6 个 rule-based heuristic
- **可解释性分析**: policy 学到了优先级急诊 > 聚类同类手术（减少 setup）> 推迟低价值择期
- **对你的启示**:
  - 多目标奖励的统一：不同惩罚项用加权和，但需要调权重
  - Policy 的可解释性分析值得借鉴（你也能分析 model 选的 card 是否有规律）

---

## 5. PPO 综述：2025 年方法论全景

### 5.1 PPO Variants 综述 (Informatica 2026, 提交 Oct 2025)
- **论文**: [A Unified Taxonomy and Empirical Review of Recent PPO Variants and Their Real-World Applications](https://www.informatica.si/index.php/informatica/article/view/12663)
- **覆盖**: 32 篇 2023-2025 论文，15+ PPO 变体
- **关键数据**:
  - PPO 比 baseline 提升 **15-44%**（跨指标）
  - 安全约束满足率 +15%
  - Sim-to-real transfer 成功率 +23%
- **分类维度**（与你相关的）:
  1. **Safety-aware PPO**: 关键安全约束保护（你的 card 互斥约束）
  2. **Multi-agent PPO**: CTDE 训练模式
  3. **Exploration-oriented PPO**: 防止收敛到次优（你需要：虽然规则引擎有 golden，但要探索更好的）
- **直接地址**: [pdf](https://www.informatica.si/index.php/informatica/article/download/12663/6710)

---

## 6. 论文阅读优先级

| 优先级 | 论文 | 为什么必须读 |
|--------|------|------------|
| ★★★★★ | **Atomic-PPO (出租车调度)** | 逐步决策 + 状态转移 = 你的 block→card 序列的同构问题 |
| ★★★★★ | **MAHPPO-AM (无人机群)** | Hybrid action 处理 + action mask 规范化 |
| ★★★★ | **PPO 制药库存 (EJOR)** | 长 horizon + 延迟奖励 + 复杂约束的 MDP 建模 |
| ★★★★ | **PPO Variants 综述** | 了解 2025 年 PPO 变体全景 |
| ★★★★ | **DRL-PPO 柔性车间** | 离线+在线两阶段框架 |
| ★★★ | **手术室调度 (MARL)** | 多目标奖励设计 + 可解释性 |
| ★★★ | **IPPO 作业车间** | Multi-channel 状态编码 |

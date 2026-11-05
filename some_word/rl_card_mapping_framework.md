# Card 映射 RL 决策框架

> 输入：markdown 文本块 → RL Agent 决策 → 输出：Card 类型 + 子元素组合
> 核心目标：将 UI/UX 领域知识编码为 RL 的状态空间、动作空间和奖励函数

---

## 1. 问题建模

将 Card 映射问题建模为 **分层马尔可夫决策过程 (Hierarchical MDP)**：

```
Episode: 一个 markdown 块
Step 1: 选择 Card 大类 (16 选 1)
Step 2: 选择该 Card 的变体（子元素组合）
终止: 输出完整的 Card DSL
```

**为什么用分层？** 因为 16 种组件对应完全不同的动作空间（不同子元素集合），平铺会导致动作空间过大且大量无效动作。

---

## 2. 状态空间 S：Markdown 特征向量

RL 模型的第一要务：从 markdown 中提取 UI/UX 语义特征，构建状态表示。

### 2.1 特征维度设计（共 7 大类 35 维）

#### A. 结构特征（5 维）

| 维度 | 计算方式 | UI/UX 含义 |
|------|---------|-----------|
| `heading_count` | `##` 和 `###` 的数量 | 内容是否需要分区展示 |
| `max_heading_level` | 最大标题级别 | 层级深度 → 是否需要嵌套容器 |
| `paragraph_count` | 独立段落数 | 信息块数量 |
| `list_item_count` | `- ` 或 `1. ` 开头的行数 | 是否需要列表型组件 |
| `table_row_count` | 表格数据行数 | 是否需要表格组件 |

#### B. 语义特征（6 维）

| 维度 | 计算方式 | UI/UX 含义 |
|------|---------|-----------|
| `text_length` | 总字符数 | 认知负荷基线 |
| `avg_paragraph_length` | 平均段落长度 | 信息密度 |
| `has_numbered_list` | 是否存在 `1. 2.` 编号列表 | 流程/步骤型内容特征 |
| `has_code_block` | 是否包含 ` ``` ` 代码块 | 技术内容标记 |
| `has_markdown_table` | 是否包含 `|` 表格 | 结构化数据标记 |
| `sentence_type_ratio` | 陈述句/疑问句/祈使句比例 | 内容意图（告知/询问/命令） |

#### C. 内容意图特征（5 维）— 最关键的 UI/UX 映射

| 维度 | 检测规则 | 对应的 Card 倾向 |
|------|---------|-----------------|
| `is_promotional` | 含"立即/限时/优惠/折扣/错过"等词 | heroCard / layeredActionCard |
| `is_notification` | 含"通知/提醒/更新/变更"等词 | summaryCard / textCard |
| `is_comparison` | 含"对比/差异/vs/区别"等词，或双图片 | pairedImageTextCard |
| `is_action_required` | 含"确认/提交/审批/开启/关闭"等词 | confirmableCard / layeredActionCard |
| `is_data_driven` | 含数字百分比/统计/表格 | tableCommonStyle / textCard |

#### D. 视觉资源特征（4 维）

| 维度 | 计算方式 | UI/UX 含义 |
|------|---------|-----------|
| `image_count` | markdown 中 `![]()` 的数量 | 是否需要图像展示空间 |
| `has_external_images` | 图片 URL 是否外部链接 | 是否需要封面/预览等图片元素 |
| `icon_indicators` | 是否含 emoji/特殊符号 | 是否需要 icon 元素 |
| `rich_text_ratio` | 加粗/斜体/链接占比 | 文本装饰丰富度 |

#### E. 交互需求特征（5 维）— 决定是否需要按钮/CTA

| 维度 | 计算方式 | UI/UX 含义 |
|------|---------|-----------|
| `url_count` | markdown 中 `http` 链接数 | 潜在 CTA 目标 |
| `cta_candidate_count` | 含动作词（下载/注册/订阅等）的句子数 | 需要几个按钮 |
| `has_primary_url` | 是否有唯一突出的链接 | 是否需要 primaryAction |
| `has_secondary_urls` | 是否有多个次级链接 | 是否需要 secondaryAction |
| `interaction_complexity` | url_count + cta_candidate_count 的组合 | 是否需要 multiActionCard |

#### F. 上下文特征（5 维）— 从 pipeline 上游传来

| 维度 | 来源 | UI/UX 含义 |
|------|------|-----------|
| `chunk_kind` | 分块类型（title/section/footer） | 在页面中的角色 |
| `position_in_page` | 块在整体文章的位置（索引/总数） | 是否需要 heroCard（首屏）或 titleCenterCard（章节分隔） |
| `has_adjacent_list` | 相邻块是否为列表型 | 是否应保持组件一致性 |
| `content_domain` | 领域标签（技术/商业/教育） | 决定视觉风格倾向 |
| `previous_card_type` | 前一个块的 card 类型 | 是否需要组件和谐（不要混搭太多） |

#### G. UI/UX 设计质量特征（5 维）— 从美学规则提取

| 维度 | 含义 |
|------|------|
| `visual_weight_score` | 基于文字量/图片量计算，过高→需要 visual 元素平衡 |
| `information_hierarchy_depth` | 标题层数 + 段落层数，指导卡片层级设计 |
| `scan_pattern_friendly` | 内容是否适合 F 型/Z 型扫描 |
| `touch_target_requirement` | 是否需要大触控区域（移动端适配） |
| `readability_score` | 基于句子平均长度，过长→文本卡片，适中→摘要卡片 |

### 2.2 状态编码建议

```python
# 总计 35 维特征 → 可压缩到 128 维 embedding
state_dim = 128
# 使用 MLP encoder 或 Transformer encoder
# 输入: [35 维原始特征] → Linear(35, 64) → ReLU → Linear(64, 128)
```

---

## 3. 动作空间 A：分层动作定义

### 3.1 第一层：Card 大类选择（16 个离散动作）

```
A1 = {
    summaryCard, pairedImageTextCard, multiActionCard, 
    layeredActionCard, confirmableCard, heroCard,
    titleCenterCard, label, labelLink, bannerImagePanel,
    textCard, textCenterCard, commonStyleListItemRow,
    commonStyleList, commonStyleServiceList, tableCommonStyle
}
```

### 3.2 第二层：子元素组合选择（每个 Card 不同）

以下是每个 Card 的第二层动作空间，**只列出可选的二进制决策**（必选元素不涉及 RL 决策）：

#### summaryCard — 子元素决策（4 个二进制 + 1 个互斥组）

| 决策 ID | 含义 | 决策类型 |
|---------|------|---------|
| `has_icon` | 是否加 icon | binary |
| `has_preview` | 是否加预览图 | binary |
| `has_top_image` | 是否加顶部图片 | binary |
| `has_background_image` | 是否用背景图 | binary |
| `button_type` | 小按钮 commit / 宽按钮 commitWide / 无按钮 | 3 选 1 |

**UI/UX 约束（硬约束）**：
- `has_top_image` 与 `has_background_image` 互斥（二选一）
- 如果 `image_count == 0`，`has_preview`、`has_top_image`、`has_background_image` 必须为 False
- 如果 `cta_candidate_count == 0`，`button_type` 限于"无按钮"

#### pairedImageTextCard — 子元素决策（1 个二进制）

| 决策 ID | 含义 |
|---------|------|
| `has_label` | 是否带分类标签 |

**约束**：需要至少 2 个图片资源 → 否则不应选择此 Card

#### multiActionCard — 子元素决策（2 个二进制）

| 决策 ID | 含义 |
|---------|------|
| `has_label` | 用 label 还是 title |
| `secondary_action_count` | 次按钮数量（0~3） |

**约束**：`secondary_action_count` ≤ `has_secondary_urls` 实际数量

#### layeredActionCard — 子元素决策（3 个二进制 + 1 个互斥组）

| 决策 ID | 含义 | 决策类型 |
|---------|------|---------|
| `head_decorator` | icon / badge / 无 | 3 选 1 |
| `has_title_accent` | 是否有强调标题 | binary |
| `has_secondary_action` | 是否有次按钮 | binary |

**UI/UX 规则**：
- 如果 `is_promotional` 为 True → `head_decorator` 优先 badge（"限时活动"）
- 如果内容偏品牌/功能 → `head_decorator` 优先 icon
- `has_title_accent` 仅在 title 可以被自然拆分为两句时使用

#### confirmableCard — 子元素决策（3 个互斥组）

| 决策 ID | 含义 | 决策类型 |
|---------|------|---------|
| `top_left` | visual / tag / 无 | 3 选 1 |
| `top_right` | cornerIcon / cornerIconAction / 无 | 3 选 1 |
| `has_body` | 是否有正文 | binary |
| `has_primary_action` | 是否有底部按钮 | binary |

**约束**：`has_primary_action == False` 时，应至少有 `has_body` 或 `top_right == cornerIconAction`

#### heroCard — 子元素决策（4 个二进制 + 2 个计数）

| 决策 ID | 含义 |
|---------|------|
| `has_cover_image` | 是否有封面图 |
| `has_badge` | 是否有徽标 |
| `metrics_count` | metrics 条数（0~4） |
| `command_count` | command 条数（0~2） |
| `has_cta_primary` | 是否有主 CTA |
| `has_cta_secondary` | 是否有次 CTA |

**UI/UX 约束**：
- `has_cover_image` 仅当 `image_count > 0` 且 `position_in_page` 为首页时
- `command_count > 0` 仅当 `has_code_block` 为 True
- `has_cta_primary` 优先于 `has_cta_secondary`（不能有次 CTA 无主 CTA）
- 如果 `is_action_required == False`，可能需要无 CTA 变体（纯展示）

#### textCard / textCenterCard — 子元素决策（1 个选择题）

| 决策 ID | 含义 | 决策类型 |
|---------|------|---------|
| `layout` | textCard（左对齐）/ textCenterCard（居中） | binary |
| `has_subtitle` | 是否有副标题 | binary |
| `has_cta` | 是否有按钮 | binary |

**UI/UX 规则**：
- `textCenterCard` 适合简短金句式内容 → `text_length < 100` 时优先
- `textCard` 适合信息型内容 → `text_length >= 100` 时优先
- 居中 + 长文本 → 可读性严重下降 → 应被惩罚

#### 列表/网格类组件 — 子元素决策

| 组件 | 关键决策 |
|------|---------|
| commonStyleListItemRow | 用于网格平铺（flexWrap），适合 3~6 项 |
| commonStyleList | 用于单列纵向列表，适合 3~10 项 |
| commonStyleServiceList | 图标上+文字下，视觉强调 icon |
| commonStyleServiceListDesc | 图标左+文字右+有描述，信息丰富 |
| commonStyleServiceListCompact | 图标左+文字右+紧凑，空间有限时 |

**选型规则**（基于 `list_item_count`）：
- `list_item_count` 2~3 → 可能不用列表组件，用 pairedImageTextCard
- `list_item_count` 3~6 → ServiceList 或 ListItemRow
- `list_item_count` > 6 → commonStyleList（单列，可滚动）
- 每项有较长描述 → ServiceListDesc
- 空间受限 → ServiceListCompact

#### tableCommonStyle — 无子元素决策

仅当 `table_row_count > 0` 时选择此 Card。

---

## 4. 奖励函数 R：UI/UX 规则编码

奖励函数是整个 RL 系统的核心 —— **将设计质量量化为数值信号**。

### 4.1 奖励结构

```
R_total = w1 * R_content_fit     # 内容匹配度（权重 0.30）
        + w2 * R_info_hierarchy  # 信息层级合理度（权重 0.25）
        + w3 * R_cognitive_load  # 认知负荷适度（权重 0.20）
        + w4 * R_visual_balance  # 视觉平衡度（权重 0.15）
        + w5 * R_action_fit      # 行动引导合适度（权重 0.10）
```

### 4.2 R_content_fit：内容匹配度（0~1 范围，下同）

检测 Card 选择与内容意图是否匹配：

| 规则 | 条件 | 奖励 |
|------|------|------|
| 促销内容 → heroCard/layeredActionCard | `is_promotional == True` and card in {heroCard, layeredActionCard} | +0.8 |
| 促销内容 → 纯文本卡 | `is_promotional == True` and card in {titleCenterCard, label} | -0.6 |
| 列表内容 → 列表型组件 | `list_item_count > 3` and card in list_cards | +0.7 |
| 列表内容 → 非列表组件 | `list_item_count > 3` and card not in list_cards | -0.5 |
| 表格内容 → tableCommonStyle | `has_markdown_table` and card == tableCommonStyle | +1.0 |
| 表格内容 → 其他 Card | `has_markdown_table` and card != tableCommonStyle | -0.8 |
| 代码内容 → heroCard(command) | `has_code_block` and card == heroCard and has_command | +0.5 |
| 通知内容 → summaryCard/textCard | `is_notification` and card in {summaryCard, textCard} | +0.6 |
| 对比内容 → pairedImageTextCard | `is_comparison` and card == pairedImageTextCard | +0.9 |
| section 标题 → titleCenterCard | `chunk_kind == "title"` and card == titleCenterCard | +0.8 |
| 首块 → heroCard 加分 | `position_in_page == 0` and card == heroCard | +0.4 |
| 首块 → label 必罚 | `position_in_page == 0` and card in {label, labelLink} | -0.9 |

### 4.3 R_info_hierarchy：信息层级合理度

检测信息的视觉层级组织是否合理：

| 规则 | 条件 | 奖励/惩罚 |
|------|------|----------|
| 多级标题 → 需要多级结构 | `max_heading_level >= 3` and card 支持层级嵌套 | +0.5 |
| 多级标题 → 扁平 Card 惩罚 | `max_heading_level >= 3` and card in {label, titleCenterCard} | -0.4 |
| 长文 → 需要摘要结构 | `text_length > 300` and card == summaryCard | +0.6 |
| 长文 → 简单标签惩罚 | `text_length > 300` and card in {label, labelLink} | -0.7 |
| 短文本 → 简单组件加分 | `text_length < 50` and card in {label, titleCenterCard} | +0.5 |
| 短文本 → heroCard 惩罚 | `text_length < 50` and card == heroCard | -0.6 |
| title 有 tooltip → summaryCard | `title` 有 title 属性 → summaryCard +0.3 | +0.3 |

### 4.4 R_cognitive_load：认知负荷适度

检测是否给用户信息过载或信息不足：

| 规则 | 条件 | 奖励/惩罚 |
|------|------|----------|
| 元素数适度（3~6） | `element_count` in [3, 6] | +0.5 |
| 元素过多（>7） | `element_count > 7` | -0.3 per extra |
| 元素过少（<2） | `element_count < 2` and text_length > 100 | -0.4 |
| Hick 定律：选项适中 | `action_count` in [1, 3] | +0.4 |
| Hick 定律：选项过多 | `action_count > 4` | -0.3 per extra |
| 按钮/文字平衡 | `has_button` and `text_length > 50` | +0.3 |
| 纯图片无文字 | `has_image` and `text_length == 0` | -0.2 |
| 纯大段文字无图片 | `text_length > 500` and no image elements | -0.3 |

### 4.5 R_visual_balance：视觉平衡度

检测视觉元素的分布是否和谐：

| 规则 | 条件 | 奖励/惩罚 |
|------|------|----------|
| 有图片 + 有文字 → 平衡 | `has_image_element` and `has_text_element` | +0.5 |
| topImage + icon 冗余 | `has_top_image` and `has_icon` both True | -0.2（视觉竞争） |
| backgroundImage 无文字对比 | `has_background_image` and text is short | -0.3（对比度风险） |
| 预览图尺寸合理 | `has_preview` and card == summaryCard | +0.2 |
| 封面图在 heroCard | `has_cover_image` and card == heroCard | +0.3 |
| 图标装饰 + 有内容 | `has_icon` and text_length > 20 | +0.2 |
| 图标装饰 + 无内容 | `has_icon` and text_length < 20 | -0.3（空洞） |

### 4.6 R_action_fit：行动引导合适度

检测 CTA/按钮是否与内容意图匹配：

| 规则 | 条件 | 奖励/惩罚 |
|------|------|----------|
| 有链接 → 有 CTA | `url_count > 0` and has button/CTA | +0.5 |
| 无链接 → 有 CTA | `url_count == 0` and has button/CTA | -0.6（死按钮） |
| 有链接 → 无 CTA | `url_count > 0` and no button/CTA | -0.3（废链接） |
| 主次按钮层级正确 | primaryAction 视觉 > secondaryAction | +0.2 |
| confirmableCard 有确认按钮 | card == confirmableCard and has_primary_action | +0.4 |
| multiActionCard 有主按钮 | card == multiActionCard and has_primary_action | +0.5（必选） |
| 无 primaryAction 的 multiActionCard | card == multiActionCard and no primaryAction | -1.0（无效） |

### 4.7 硬约束惩罚（直接罚到最低）

以下情况直接给 -10.0 惩罚（确保模型永远不会选择）：

| 硬约束 | 条件 |
|--------|------|
| 组件缺必选元素 | `summaryCard` 缺 title 或 text |
| 互斥元素同时选 | `topImage` 和 `backgroundImage` 同时为 True |
| 无图片却选图片元素 | `image_count == 0` 但选了 preview/topImage/cover |
| CTA 层级错误 | `has_cta_secondary=True` 但 `has_cta_primary=False` |
| 列表内容用非列表 | `list_item_count > 6` 用非列表型组件 |

---

## 5. RL 算法选择

### 推荐：PPO + 分层动作 Mask

- **PPO**（Proximal Policy Optimization）：稳定，适合离散+连续混合动作，对奖励缩放的鲁棒性好
- **动作 Masking**：在第二层决策时，根据第一层选择的 Card，mask 掉该 Card 不存在的子元素动作

### 网络结构

```
输入: 35 维特征向量
  ↓
State Encoder: Linear(35, 64) → ReLU → Linear(64, 128)
  ↓
共享层: Linear(128, 128) → ReLU
  ↓                    ↓
Actor Head            Critic Head
  ↓                    ↓
Level 1: 16 维 softmax    V(s) 标量值
  ↓ (选 Card 后)
Level 2: 该 Card 对应的子元素决策（多个独立 head，每个带 mask）
```

### 训练流程

```
1. 收集标注数据（或人工标注 500~1000 条 markdown→card 对）
2. 用标注数据做 Behavior Cloning 预训练 Actor
3. 用 UI/UX 奖励函数做 RL 微调（PPO）
4. 引入人工反馈 RLHF 调优
```

---

## 6. 特征提取器：Markdown → State Vector

### 6.1 关键实现要点

```python
# 意图分类关键词库
PROMOTIONAL_KW = ["限时", "优惠", "折扣", "立减", "秒杀", "错过", "抢购", "特价"]
NOTIFICATION_KW = ["通知", "提醒", "更新", "变更", "公告", "维护", "升级"]
COMPARISON_KW = ["对比", "差异", "vs", "区别", "优劣", "比较"]
ACTION_REQUIRED_KW = ["确认", "提交", "审批", "开启", "关闭", "同意", "拒绝"]

# 结构特征
heading_count = len(re.findall(r'^#{2,3}\s', md, re.MULTILINE))
list_item_count = len(re.findall(r'^\s*[-*]\s|^\s*\d+\.\s', md, re.MULTILINE))
paragraph_count = len(re.findall(r'\n\n+', md)) + 1

# 图像检测
image_count = len(re.findall(r'!\[.*?\]\(.*?\)', md))

# URL 计数
url_count = len(re.findall(r'https?://[^\s<>"]+', md))
```

---

## 7. 与现有 Pipeline 的集成

现有 `chunk_slab_markdown.py` 的流程：

```
Markdown → plan_chunks() → classify_chunks_with_tools2() → render_slab_markdown()
```

RL 模型替换 `classify_chunks_with_tools2()` 部分：

```python
def classify_chunks_with_rl(chunks: list[StructuredChunk], rl_model) -> list[Block]:
    """替换 tools2 的 assignment_model，用 RL 做 card+element 联合决策"""
    blocks = []
    for i, chunk in enumerate(chunks):
        # 构建上下文
        context = {
            "chunk_index": i,
            "total_chunks": len(chunks),
            "previous_card_type": blocks[-1].card_type if blocks else None,
        }
        # 提取状态特征
        state = extract_state_features(chunk.markdown, context)
        # RL 推理
        action = rl_model.predict(state)  # (card_type, element_config)
        # 渲染
        blocks.append(Block(
            card_type=action.card_type,
            payload={
                "markdown": chunk.markdown,
                "elements": action.element_config,  # 子元素决策
                ...
            }
        ))
    return blocks
```

---

## 8. 冷启动方案

如果没有足够标注数据：

| 阶段 | 方法 | 数据量需求 |
|------|------|-----------|
| Phase 1 | 基于规则的启发式映射（用上文所有 UI/UX 规则写成 if-else 规则引擎） | 0 条 |
| Phase 2 | 规则引擎生成伪标签 → 训练监督模型 | 自动生成 |
| Phase 3 | 用 UI/UX 奖励函数做 RL 微调 | 0 条（纯 RL） |
| Phase 4 | 引入少量人工标注 + RLHF | 200~500 条 |

---

## 9. 附录：完整动作-变体映射表

| Card 大类 | 变体数 | 子元素决策自由度 |
|-----------|--------|-----------------|
| summaryCard | 7 | 5 个决策点（2³ × 3 ≈ 24 组合，但大量无效）|
| pairedImageTextCard | 2 | 1 个决策点 |
| multiActionCard | 3 | 2 个决策点 |
| layeredActionCard | 5 | 3 个决策点 |
| confirmableCard | 4 | 4 个决策点（3×3×2×2 = 36 组合）|
| heroCard | 4 | 6 个决策点 |
| titleCenterCard | 1 | 0 个决策点 |
| label / labelLink | 2 | 1 个决策点 |
| bannerImagePanel | 1 | 0 个决策点 |
| textCard / textCenterCard | 3 | 3 个决策点 |
| 列表组件系 | 5 | 选型决策 |
| tableCommonStyle | 1 | 0 个决策点 |

**有效动作总数**（扣除无效组合后）：约 **80~120 个有效动作**，适合离散动作 RL 处理。

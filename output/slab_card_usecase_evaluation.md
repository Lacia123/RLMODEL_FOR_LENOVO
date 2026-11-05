# Slab 组件人因与 UI 设计评估报告

> 评估维度：Nielsen 可用性启发式、Fitts 定律、Hick 定律、Gestalt 原则、认知负荷、视觉层级、扫描模式、信息气味

---

## 1. summaryCard — 摘要卡片（7 个变体）

| # | 变体 | 结构特征 | 人因/UI 评估 | 推荐使用场景 |
|---|------|---------|-------------|-------------|
| 1 | **默认纵向** | title + commit + text | **认知负荷最低**。纵向线性布局符合 F 型扫描模式，用户自上而下依次获取标题→摘要→操作入口。信息层级清晰，无需左右扫视。但纯文本缺乏视觉锚点，信息气味偏弱。 | 消息列表项、通知中心、任务摘要流。适合信息密集型界面中需要快速扫描的场景。 |
| 2 | **带图标** | icon + title + commit + text | **视觉区分度提升**。图标提供语义预取（semantic priming），用户无需阅读即可通过图形符号识别卡片类型。Gestalt 相似性原则——同类型卡片使用统一图标降低辨识成本。图标同时增加了图-底对比度。 | 多渠道通知（邮件/日程/审批），或需要在列表中按类型快速过滤的场景。 |
| 3 | **横向布局 + 预览** | title + commit + text + preview（右） | **双通道信息编码**。文字（左）+ 图片（右）分别激活语义和视觉通道，符合双重编码理论。横向布局利用人眼水平视野优势。但预览图在右侧需注意图片不应过大（不超过卡片 1/3），否则削弱文字可读性。 | 文档/报告摘要、设计稿预览、AI 生成结果展示。文字需要解释但需要缩略图佐证的场景。 |
| 4 | **图标 + 预览** | icon + title + commit + text + preview | **信息密度最高**。左上图标 + 右预览图形成对角视觉锚点，视线在两者间形成 Z 形扫描。但需警惕 **认知过载**——icon、标题、摘要、预览图四种元素同时出现，每项都在争夺注意力。建议仅在内容价值极高、用户有意愿深度阅读时使用。 | 重点推荐、高价值内容卡片。不适用于快速扫描列表。 |
| 5 | **上图 + 小按钮** | topImage + icon + title + commit + text | **顶部大图为视觉入口**。图片先于文字被感知（图优效应），用户被图片吸引后再看下方文字。小按钮（commit）符合 Fitts 定律——触控区域较小，适合不期望高频点击的辅助操作。icon 在图片下方增加品牌/类型标识。 | 内容推荐流、新闻摘要、产品展示卡片。适合以图片为第一吸引因素的场景。 |
| 6 | **上图 + 宽按钮** | topImage + icon + title + text + commitWide | **Fitts 定律优化**。宽按钮触控面积大，点击率高于小按钮。视觉层级：图片（最高）→ 宽按钮（次高）→ 标题/文字。按钮宽度贯穿卡片，形成强行动召唤（CTA）。icon + 图片的组合与 #5 一致但 CTA 更突出。 | 电商商品卡、内容付费引导、需要强转化的推荐卡片。 |
| 7 | **背景图 + 宽按钮** | backgroundImage + title + text + commitWide | **浸入感最强**。全幅背景图覆盖卡片，文字以叠加层呈现，类似 Hero 横幅的微型版。需注意文字-背景对比度（WCAG AA 要求 4.5:1），否则可读性受损。无 icon 简化层级，title+text 直接置于背景图之上。 | 品牌营销卡、活动推广、情感化引导。适合需要营造氛围而非纯信息传递的场景。 |

### summaryCard 选型决策树

```
需要图片增强表达力？
├── 否 → 纯文字场景
│   ├── 需要类型标识？ → 变体2（带图标）
│   └── 不需要 → 变体1（默认纵向）
└── 是 → 有图片
    ├── 图片作背景氛围 → 变体7（背景图+宽按钮）
    ├── 图片在顶部 → 变体5/6（上图+按钮）
    │   ├── 需要强 CTA？ → 变体6（宽按钮）
    │   └── 辅助操作即可 → 变体5（小按钮）
    └── 图片作预览缩略图 → 变体3/4
        ├── 还需要类型图标？ → 变体4（图标+预览）
        └── 不需要 → 变体3（横向+预览）
```

---

## 2. pairedImageTextCard — 图文对卡片（2 个变体）

| # | 变体 | 结构特征 | 人因/UI 评估 | 推荐使用场景 |
|---|------|---------|-------------|-------------|
| 1 | **带 label** | label + title + content + primaryItem + secondaryItem | **label 提供分类定位**。用户首先看到 `<label>公司简介</label>`，快速建立内容预期（信息气味）。之后 title+content 概述，再分两个 item 展开。结构符合 **倒金字塔**：概要→细节。两个 item 左右/上下排列，Gestalt 接近性将 image+title+body 绑定为独立单元。 | 公司介绍、产品详情、个人简历。需要先给用户分类锚点再展开的场景。 |
| 2 | **不带 label** | title + content + primaryItem + secondaryItem | **更直接的对比结构**。省去 label 层，用户直接从 title 进入。两个 item 形成并列对比关系，非常适合做 A/B 展示。视觉权重两个 item 均等，不偏向任一方。 | 产品对比、服务能力展示（如"功能 vs 优势"）、方案对比。 |

> **设计建议**：带 label 的版本信息层级更深但定位更精确，适用于陌生内容；不带 label 的版本更快触达核心，适用于品牌页或用户已熟悉的上下文。

---

## 3. multiActionCard — 多操作卡片（3 个变体）

| # | 变体 | 结构特征 | 人因/UI 评估 | 推荐使用场景 |
|---|------|---------|-------------|-------------|
| 1 | **标准** | label + description + actionLabel + 1 primaryAction + 2 secondaryAction | **Hick 定律考量**：3 个选项（官网/公众号/邮件）属于合理范围，不会造成选择瘫痪。primaryAction 视觉突出 + 2 个 secondaryAction 弱化为辅助路径。actionLabel 作为分组标签，符合 Gestalt 共同区域原则。 | 招聘渠道引导、多平台下载入口、联系方式的多样化入口。 |
| 2 | **带标题** | title + description + actionLabel + 1 primaryAction + 2 secondaryAction | 比 #1 多一层 title，形成 **title→description→actions** 的渐进式信息架构。title 让卡片在列表中可被快速定位（扫描模式）。适用于页面中存在多张 multiActionCard 时区分上下文。 | 招聘页面（多个岗位卡片）、服务中心（多个服务入口卡片）。 |
| 3 | **简洁** | description + actionLabel + 1 primaryAction + 1 secondaryAction | **认知负荷最低**。2 个选项、无 label、无 title，直接描述+操作。Hick 定律最优——2 选 1 或 2 选 2 的决策极快。适合行动意图明确的场景。 | 资料下载、简短 CTA 引导。不要额外的层次，用户目标明确时使用。 |

### 关键人因原则

- **primaryAction 优先**：视觉上必须与 secondaryAction 有明显区分（颜色/大小），引导用户走向主路径
- **选项数 ≤ 4**：超过 4 个操作会导致 Hick 定律延迟显著增加
- **actionLabel 是必要的**：作为选项组的语义标签，帮助用户理解"这些是什么操作"

---

## 4. layeredActionCard — 分层操作卡片（5 个变体）

| # | 变体 | 结构特征 | 人因/UI 评估 | 推荐使用场景 |
|---|------|---------|-------------|-------------|
| 1 | **图标 + 双按钮** | icon + title + titleAccent + description + primaryAction + secondaryAction | **titleAccent 创造视觉节奏**。"订阅我们的"+"新闻通讯"分两句表达，类似诗歌分行增强记忆点。icon 在顶部提供情感化装饰。双按钮给予用户退路（"稍后再说"），降低决策压力——这是 **拒绝-然后默认** 的劝导模式。 | 新闻订阅、通知开启、会员注册引导——需要给用户提供"拒绝选项"的场景。 |
| 2 | **标签 + 单按钮** | badge + title + description + primaryAction | **badge 增加权威性**。"官方"标签利用社会认同（social proof）增强可信度。单按钮无退路选项，适合希望用户必定操作的场景。但缺少 secondaryAction 可能增加用户抗拒——没有"跳过"选项。 | 官方功能启用、认证引导。需要权威背书且希望高转化的场景。 |
| 3 | **纯标题 + 单按钮** | title + description + primaryAction | **最简形式**。无任何装饰，直接标题+说明+按钮。视觉干净，适合内容本身已是焦点的场景。但缺少视觉锚点，在卡片列表中辨识度偏低。 | 内部功能页、工具型界面。用户已处于任务流程中不需要额外吸引力。 |
| 4 | **图标 + titleAccent + 单按钮** | icon + title + titleAccent + description + primaryAction | **信息丰富 + 单路径**。icon 视觉锚点 + titleAccent 节奏 + 单 CTA，兼顾吸引力和聚焦。适合引导用户做一个明确的、低犹豫成本的操作（如"升级体验"）。 | 版本更新通知、新功能引导。用户只需做一个简单操作。 |
| 5 | **标签 + titleAccent + 双按钮** | badge + title + titleAccent + description + primaryAction + secondaryAction | **最完整组合**。badge 权威 + titleAccent 节奏 + 双按钮退路。综合了社会认同和决策自由度。"限时活动"+"全场 8 折起"信息密度高且层次分明。 | 营销活动、促销推广。需要权威感、紧迫感和用户决策自由的最佳平衡。 |

### 设计决策关键

- **单按钮 vs 双按钮**：双按钮提供"退路"降低焦虑，但可能分流主操作转化率
- **badge 使用时机**：内容来自"官方"、"限时"、"推荐"时使用，不要滥用否则权威感失效
- **titleAccent 的使用**：当标题需要强调后半句时有奇效，但不要超过 2 行

---

## 5. confirmableCard — 可确认卡片（4 个变体）

| # | 变体 | 结构特征 | 人因/UI 评估 | 推荐使用场景 |
|---|------|---------|-------------|-------------|
| 1 | **左上图片 + 右上静态图标** | visual + cornerIcon + title + body | **品牌展示型**。左上 visual（品牌图）+ 右上 cornerIcon（装饰符号）形成对角呼应。无底部按钮说明这是**纯信息展示**卡片，用户无需行动。body 区域信息量较大但无操作分流。 | 品牌介绍、合作方展示、只读型内容卡片。 |
| 2 | **左上 tag + 右上可点击图标 + 底部按钮** | tag + cornerIconAction + title + primaryAction | **操作密度最高**。三个交互区——右上角图标（辅助操作，如"打开"）+ 底部按钮（主操作，如"确认"）。tag 提供分类标识。需注意 **Fitts 定律**：右上角小图标触控困难，建议仅用于非关键操作。 | 待确认事项、审批卡片。需要"查看详情"+"确认"两个操作层级。 |
| 3 | **左上图片 + 正文 + 底部按钮** | visual + title + body + primaryAction | **标准内容+行动卡片**。visual 吸引注意 → title 建立认知 → body 补充信息 → primaryAction 引导行动。符合 **AIDA 模型**（Attention → Interest → Desire → Action）。 | 品牌营销、内容推荐、详情引导。 |
| 4 | **左上 tag + 右上静态图标 + 底部按钮** | tag + cornerIcon + title + body + primaryAction | **分类+装饰+行动**。tag 标"推荐"提供社会认同线索，右上静态图标纯装饰无交互，底部按钮引导行动。视觉层级：tag → title → body → 按钮，线性流畅。 | 推荐内容、精选文章、排行榜卡片。 |

### 关键人因点

- **cornerIcon vs cornerIconAction**：静态图标 vs 可点击图标要有明显的 affordance 差异（如 Action 需有 hover 态/颜色变化）
- **visual vs tag**：visual 适合品牌识别场景，tag 适合内容分类场景
- **primaryAction 位置**：底部居中/通栏按钮符合拇指热区（移动端）和 F 型扫描终点

---

## 6. heroCard — 英雄卡片（4 个变体）

| # | 变体 | 结构特征 | 人因/UI 评估 | 推荐使用场景 |
|---|------|---------|-------------|-------------|
| 1 | **封面图 + 双 CTA** | cover_image + badge + title + subtitle + metrics×2 + cta_primary + cta_secondary | **全功能 Hero**。封面图占据最大视觉权重 → badge 定位 → title/subtitle → metrics 建立信任 → CTA 引导。双 CTA 给用户两种路径（主导航/次导航），符合 **信息觅食理论**——用户会嗅探多条路径的"信息气味"后选择。 | 首页 Banner、活动登录页、产品发布页。 |
| 2 | **无封面（渐变背景）+ 双 CTA** | badge + title + subtitle + metrics×2 + cta_primary + cta_secondary | **轻量 Hero**。无图片意味着加载更快、不依赖网络资源。渐变背景替代封面图提供视觉层次。适合对加载速度敏感的场景。metrics 用 emoji 转译信息（日历→时间，定位→地点），比纯文字更快被识别。 | 活动通知、公告横幅、无需配图的推广。 |
| 3 | **带 command 代码块** | badge + title + command×2 + subtitle + metrics×2 + cta_primary + cta_secondary | **技术社区专用**。command 块 `<command>pip install...</command>` 嵌入卡片中，直接提供可复制命令。这是面向开发者的 **减少操作步数（减少击键次数）** 设计——用户无需跳转到文档即可获取安装命令。 | 开源项目推广、技术教程入口、开发者活动。 |
| 4 | **封面 + 仅 metrics（无 CTA）** | cover_image + badge + title + subtitle + metrics×2 | **纯信息型 Hero**。无 CTA 意味着这是通知/邀请而非营销。封面图建立氛围，badge 标注"会议邀请"，metrics 承载时间+地点信息。符合 **最小惊讶原则**——既然不需要用户行动，就不放按钮误导。 | 会议/活动邀请、通知公告、纯信息传递。 |

### Hero 选型决策

- 需要用户行动 → 加 CTA（变体1/2/3）
- 技术/开发者受众 → 用 command 块（变体3）
- 纯通知/邀约 → 无 CTA（变体4）
- 轻量场景 → 无封面用渐变（变体2）

---

## 7. titleCenterCard — 居中标题卡片

| # | 变体 | 结构特征 | 人因/UI 评估 | 推荐使用场景 |
|---|------|---------|-------------|-------------|
| 1 | **subtitle + title** | text_subtitle + text_title | **最简 section 分隔符**。居中排布打破内容流连续性，形成自然分段。text_subtitle 在上（英文/编号）+ text_title 在下（中文主标题），符合 **格式塔接近性**——两者紧邻被感知为一个标题单元。视觉焦点在中心，符合 Z 型扫描模式的第三个定点。 | 页面 section 标题、章节分隔、内容分块标识。 |

> **设计注意**：text_subtitle 使用较小字号/较浅颜色，text_title 大号加粗，形成清晰的视觉层级。

---

## 8. label / labelLink — 标签

| # | 变体 | 结构特征 | 人因/UI 评估 | 推荐使用场景 |
|---|------|---------|-------------|-------------|
| 1 | **纯标签** | `<label>中国市场</label>` | **被动分类标识**。无交互，纯粹的信息标记。视觉上需与周围内容形成足够对比度（通常用背景色块区分）。 | 内容分类 Tag、筛选条件展示、属性标记。 |
| 2 | **可点击标签链接** | `<labelLink nativeEvent="click">中国市场</labelLink>` | **带 affordance 的标签**。末尾箭头符号提示可点击（signifier），符合 Nielsen 第一条"系统状态可见性"——用户能感知这是个可交互元素而非静态标签。 | 可点击的筛选标签、跳转链接、面包屑。 |

---

## 9. bannerImagePanel — 横幅图片面板

| # | 变体 | 结构特征 | 人因/UI 评估 | 推荐使用场景 |
|---|------|---------|-------------|-------------|
| 1 | **h2 + h3 嵌入** | markdown 标题嵌入横幅 | **全幅视觉段落**。 `##` `###` 标题直接嵌入横幅，形成极简的内容+背景组合。适合作为页面的"封面段落"。背景图提供氛围，文字以叠加层呈现，需确保对比度。 | 报告封面、Dashboard 顶部区域、数据简报头图。 |

---

## 10. textCard / textCenterCard — 文本卡片（3 个变体）

| # | 变体 | 结构特征 | 人因/UI 评估 | 推荐使用场景 |
|---|------|---------|-------------|-------------|
| 1 | **左对齐无副标题** | text_title + text_text + cta | **F 型扫描友好**。左对齐符合西文和中文阅读习惯，用户自上而下沿左侧边缘扫描。单 title 无副标题，信息层级扁平。cta 在底部形成视觉终点。 | 通知、公告、简要信息卡片。 |
| 2 | **左对齐有副标题** | text_title + text_subtitle + text_text + cta | **信息层级更丰富**。title（主标题）- subtitle（副标题）- text_text（正文）- cta（行动），四层渐进。subtitle 为 title 提供补充解释，帮助用户决定是否继续阅读正文。 | 促销卡片、活动介绍、需要摘要预览的场景。 |
| 3 | **居中展示** | text_subtitle + text_title + text_text | **仪式感布局**。居中文本打破常规阅读模式，吸引注意并赋予内容"特殊感"。无 cta 表示这是**陈述而非邀请**。但居中长文本可读性会下降，text_text 不宜过长。 | 引言、金句展示、价值主张陈述、品牌宣言。 |

---

## 11. commonStyleListItemRow — 普通列表行

| # | 变体 | 结构特征 | 人因/UI 评估 | 推荐使用场景 |
|---|------|---------|-------------|-------------|
| 1 | **网格行** | layout:row flexWrap + loop + icon + title + content | **响应式网格**。`flexWrap="wrap"` 在容器宽度不足时自动换行，适合多列展示。每项 icon+title+content 构成独立感知单元（Gestalt 接近性）。loop 绑定数据驱动渲染。 | 服务网格、功能列表、标签云。不适合超过 6 项的密集列表。 |

---

## 12. commonStyleList + commonStyleListItem — 标准列表

| # | 变体 | 结构特征 | 人因/UI 评估 | 推荐使用场景 |
|---|------|---------|-------------|-------------|
| 1 | **单列纵向列表** | commonStyleList > card:commonStyleListItem | **线性扫描最优**。单列纵向排列，每项 icon 在左、文字在右，形成一致的视觉节奏。用户一眼可判断列表项数量（系统状态可见性）。icon + 纵向排列符合移动端触控的最小推荐高度（≥44pt）。 | 设置列表、菜单项、服务列表。需要用户逐项阅读和选择的场景。 |

---

## 13. commonStyleServiceList / ServiceListDesc / ServiceListCompact

| # | 变体 | 结构特征 | 人因对比 | 推荐使用场景 |
|---|------|---------|---------|-------------|
| 1 | **ServiceList** | icon + title + content（垂直排列） | 图标在上、标题居中、内容在下方。视觉权重偏向 icon。每项等高宽，适合网格中平铺。 | 服务/功能展示，需要图标吸引注意力的场景。 |
| 2 | **ServiceListDesc** | icon + layout:column(title + desc) | icon 在左，title+desc 纵向排列在右。水平空间利用更好，适合较长的描述文字。左右结构符合阅读流。 | 需要较多文字描述的服务项、功能介绍。 |
| 3 | **ServiceListCompact** | icon + layout:column(title + desc) | 与 Desc 结构相同但更紧凑。减小间距和字号，在有限空间内展示更多项。需注意触摸目标不小于 44pt。 | 空间受限的侧边栏、底部面板、紧凑型仪表盘。 |

---

## 14. tableCommonStyle — 通用表格

| # | 变体 | 结构特征 | 人因/UI 评估 | 推荐使用场景 |
|---|------|---------|-------------|-------------|
| 1 | **三列表格** | 版本号 \| 设备数量 \| 操作 | **结构化数据最佳方案**。表格利用人对行列对齐的天然感知能力，支持快速横向扫描和纵向对比。操作列（⟳ ⋮）在右侧符合"浏览→操作"的从左到右流程。斑马条纹（如有）可减少横线错读（row-jumping error）。 | 设备列表、用户管理、数据概览。需要多维度对比的数据。 |

---

## 综合决策速查表

| 需求 | 推荐组件 |
|------|---------|
| AI 生成结果摘要 | summaryCard（横向+预览） |
| 消息/通知列表 | summaryCard（默认纵向） |
| 品牌/产品介绍 | pairedImageTextCard（带 label） |
| 多渠道入口引导 | multiActionCard（标准） |
| 订阅/注册引导 | layeredActionCard（双按钮变体） |
| 审批/确认操作 | confirmableCard（tag + Action + 按钮） |
| 首页 Banner | heroCard（封面+双 CTA） |
| 技术活动推广 | heroCard（command 代码块） |
| 页面章节分隔 | titleCenterCard |
| 促销文案 | textCard（左对齐有副标题+CTA） |
| 金句/品牌宣言 | textCenterCard |
| 数据列表 | tableCommonStyle |
| 服务网格 | commonStyleServiceList 系列 |
| 设置/菜单列表 | commonStyleList + commonStyleListItem |

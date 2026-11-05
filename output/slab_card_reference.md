# Slab 新组件体系完整参考

> 数据来源: `RL_env/src/app/utils/eightElement/styles/component/*.js` 中的 `slots` / `slotConfigs` / `layoutModes` 正式定义。
> 总组件数: **27** 个注册组件 (含 heroCard 等旧体系兼容组件)。
> 本文档仅描述 **新 Slab 组件体系** (summaryCard / pairedImageTextCard / multiActionCard / layeredActionCard / confirmableCard / titleCenterCard / textCard / textCenterCard / label / labelLink / bannerImagePanel / commonStyle* / tableCommonStyle 等)。

---

## 目录

1. [全局 PSUIP 语法规则](#1-全局-psuip-语法规则)
2. [Slot 属性体系](#2-slot-属性体系)
3. [布局容器与循环](#3-布局容器与循环)
4. [全部组件 Slot 完整定义](#4-全部组件-slot-完整定义)
   - [4.1 summaryCard](#41-summarycard)
   - [4.2 pairedImageTextCard](#42-pairedimagetextcard)
   - [4.3 multiActionCard](#43-multiactioncard)
   - [4.4 layeredActionCard](#44-layeredactioncard)
   - [4.5 confirmableCard](#45-confirmablecard)
   - [4.6 heroCard](#46-herocard)
   - [4.7 titleCenterCard](#47-titlecentercard)
   - [4.8 label / labelLink](#48-label--labellink)
   - [4.9 bannerImagePanel](#49-bannerimagepanel)
   - [4.10 textCard / textCenterCard](#410-textcard--textcentercard)
   - [4.11 commonStyle 系列](#411-commonstyle-系列)
   - [4.12 tableCommonStyle](#412-tablecommonstyle)
   - [4.13 扩展组件](#413-扩展组件)
   - [4.14 其它 RL_env 注册组件](#414-其它-rl_env-注册组件)
5. [Layout Modes 条件系统](#5-layout-modes-条件系统)
6. [Slot 互斥 / 共存关系](#6-slot-互斥--共存关系)
7. [属性能力矩阵](#7-属性能力矩阵)
8. [子容器结构汇总](#8-子容器结构汇总)

---

## 1. 全局 PSUIP 语法规则

### 1.1 基本组件声明

```xml
<componentName>
  <slotName>纯文本内容</slotName>
  <slotName attr="value">带属性内容</slotName>
</componentName>
```

### 1.2 空 Slot (占位)

```xml
<!-- 用于数据绑定的空 slot，内容由运行时填充 -->
<icon></icon>
<title key="title"></title>
```

### 1.3 特殊内容形式

少数组件不使用 XML slot，而是内部直接写 Markdown:

```xml
<!-- bannerImagePanel: Markdown 标题直接嵌入 -->
<bannerImagePanel>
  ## 智能云平台竞对动态分析
  ### 数据反馈
</bannerImagePanel>
```

```markdown
<!-- tableCommonStyle: Markdown 表格 + 声明前缀 -->
[table:commonStyle]
| 列1 | 列2 |
|-----|-----|
| 值1 | 值2 |
```

---

## 2. Slot 属性体系

### 2.1 通用属性

| 属性 | 适用 slot | 说明 | 示例 |
|------|----------|------|------|
| `key="fieldName"` | **所有 slot** | 数据绑定字段名，用于 loop 循环中映射数据 | `<title key="itemTitle">` |

### 2.2 图片类属性

| 属性 | 适用 slot | 说明 | 示例 |
|------|----------|------|------|
| `src="url"` | image, cover_image, preview, topImage, backgroundImage, avatar | 图片资源 URL | `<image src="https://example.com/img.jpg">` |
| `alt="text"` | image | 无障碍替代文本 | `<image alt="产品展示图">` |

### 2.3 动作类属性

| 属性 | 适用 slot | 说明 | 示例 |
|------|----------|------|------|
| `nativeEvent="click"` | primaryAction, secondaryAction, commit, commitWide, cornerIconAction | 原生事件类型 | `<primaryAction nativeEvent="click" data="submit">` |
| `data="payload"` | 同上 | 事件携带的业务数据 | `<primaryAction nativeEvent="click" data="apply_now">` |

### 2.4 链接类属性

| 属性 | 适用 slot | 说明 | 示例 |
|------|----------|------|------|
| `href="url"` | cta, cta_primary, cta_secondary, button | 跳转链接 | `<cta href="https://example.com">` |
| `target="_blank"` | 同上 | 打开方式 | `<cta target="_blank">` |

### 2.5 特殊属性

| 属性 | 适用 slot | 说明 | 示例 |
|------|----------|------|------|
| `title="tooltip"` | summaryCard 的 title | 鼠标悬停提示 (summaryCard 专属) | `<title title="悬停显示完整标题">截断文本</title>` |

---

## 3. 布局容器与循环

### 3.1 布局标签

```xml
<!-- 水平排列 -->
<layout:row>
  <componentA>...</componentA>
  <componentB>...</componentB>
</layout:row>

<!-- 水平排列 + 自动换行 -->
<layout:row flexWrap="wrap">
  <componentA>...</componentA>
  <componentB>...</componentB>
</layout:row>

<!-- 垂直排列 -->
<layout:column>
  <componentA>...</componentA>
  <componentB>...</componentB>
</layout:column>
```

### 3.2 Loop 循环数据绑定

```xml
<!-- 基本语法 -->
<loop data="dataArrayKey" nativeEvent="click">
  <itemSlotName>
    <childSlot key="fieldNameInData"></childSlot>
  </itemSlotName>
</loop>

<!-- 完整示例: commentListCard -->
<commentStyleListCard>
  <title>项目动态</title>
  <subtitle>最新 3 条更新</subtitle>
  <loop data="comments" nativeEvent="click">
    <itemContent>
      <avatar src="avatarUrl" key="avatarUrl"></avatar>
      <name key="approveAuditorName"></name>
      <text key="applyDeptName"></text>
      <desc key="orderSummary"></desc>
      <timestamp key="beginTime"></timestamp>
    </itemContent>
  </loop>
</commentStyleListCard>
```

**Loop 属性说明:**
- `data="key"` — 指定绑定的数据数组键名
- `nativeEvent="click"` — 可选，循环项响应的事件类型
- 循环内每个 `key="xxx"` 将子 slot 与数据对象中的字段绑定
- 循环按 data 数组长度重复渲染整个 `<itemSlotName>...</itemSlotName>` 模板

---

## 4. 全部组件 Slot 完整定义

符号说明:
- **必选** = 不可省略，缺失视为结构不完整
- **可选** = 可省略，省略后组件仍可渲染 (可能触发不同 layout variant)
- **`*`** (slot 名后) = 可重复出现多次 (如 `metrics*` 表示可写多个 `<metrics>...</metrics>`)
- **`[attr]`** = 支持指定属性

---

### 4.1 summaryCard

**用途:** 摘要卡片, 用于 AI 生成结果展示、消息通知、任务摘要等。
**Layout 数量:** 8 种 (根据 slot 组合自动选择)

```
summaryCard
├── title*            必选   主标题 (支持 title 属性做 tooltip)
├── text*             必选   摘要正文 (支持 key 属性)
├── icon              可选   小图标 (32x32, 带装饰背景)
├── commit            可选   普通宽度按钮 (与 commitWide 互斥)
├── commitWide        可选   宽按钮 (与 commit 互斥)
├── preview           可选   预览图 [src] (触发横向布局)
├── topImage          可选   顶部大图 [src] (触发上图下文布局)
├── backgroundImage   可选   背景图 [src] (触发毛玻璃叠加布局)
└── command           可选   命令行/代码块 (技术场景, 来自 COMMAND_SLOT_CONFIG)
```

**PSUIP 完整变体示例:**

```xml
<!-- 变体1: 默认纵向 -->
<summaryCard>
  <title title="鼠标悬停可看完整标题">生成岗位JD完成</title>
  <commit>查看过程</commit>
  <text key="summary"></text>
</summaryCard>

<!-- 变体2: 带图标 -->
<summaryCard>
  <icon></icon>
  <title title="查看详情" key="title"></title>
  <commit>查看过程</commit>
  <text key="summary"></text>
</summaryCard>

<!-- 变体3: 横向布局 + 预览 -->
<summaryCard>
  <title title="卡片标题提示" key="title"></title>
  <commit>查看过程</commit>
  <text key="summary"></text>
  <preview src="https://example.com/thumb.png?w=200&h=200"></preview>
</summaryCard>

<!-- 变体4: 图标 + 预览 -->
<summaryCard>
  <icon></icon>
  <title title="悬停显示此标题" key="title"></title>
  <commit>查看过程</commit>
  <text key="summary"></text>
  <preview src="https://example.com/thumb.png?w=200&h=200"></preview>
</summaryCard>

<!-- 变体5: 上图 + 小按钮 -->
<summaryCard>
  <topImage src="https://example.com/hero.png?w=200&h=200"></topImage>
  <icon></icon>
  <title title="标题提示" key="title"></title>
  <commit>查看过程</commit>
  <text key="summary"></text>
</summaryCard>

<!-- 变体6: 上图 + 宽按钮 -->
<summaryCard>
  <topImage src="https://example.com/hero.png?w=200&h=200"></topImage>
  <icon></icon>
  <title title="完整标题说明" key="title"></title>
  <text key="summary"></text>
  <commitWide>查看过程</commitWide>
</summaryCard>

<!-- 变体7: 背景图 + 宽按钮 -->
<summaryCard>
  <backgroundImage src="https://example.com/bg.png?w=400&h=400"></backgroundImage>
  <title title="背景卡片标题" key="title"></title>
  <text key="summary"></text>
  <commitWide>查看过程</commitWide>
</summaryCard>
```

**Layout 触发条件 (按优先级):**

| 优先级 | 条件 | Layout 名 |
|--------|------|-----------|
| 1 | `has:backgroundImage && has:commitWide` | verticalWithBackgroundImageAndWideButton |
| 2 | `has:backgroundImage` | verticalWithBackgroundImage |
| 3 | `has:topImage && has:commitWide` | verticalWithTopImageAndWideButton |
| 4 | `has:topImage` | verticalWithTopImage |
| 5 | `has:preview` | horizontalWithPreview |
| 6 | `has:commitWide` | verticalWithWideButton |
| 7 | `has:icon` | verticalWithIcon |
| 8 | — (default) | default |

**关键约束:**
- `commit` 与 `commitWide` 互斥 — 不应同时出现
- `backgroundImage` 模式下文字自动变白色
- `topImage` 固定高度 344px, `preview` 固定 122×184px
- 公共样式: 蓝紫发光阴影 + 半透毛玻璃背板 + 圆角

---

### 4.2 pairedImageTextCard

**用途:** 双图文对照卡片, 适合"主项+次项"并排表达 (如公司介绍、产品对比)。

```
pairedImageTextCard
├── label             可选   紫色分类标签
├── title*            必选   卡片主标题 (概括两个子内容主题)
├── content*          必选   卡片头部摘要 (补充说明整组背景)
├── primaryItem*      必选   子容器 — 主图文单元
│   ├── image*        必选   [src, alt] (宽高比 4:3)
│   ├── title*        必选   子项标题
│   └── body*         必选   子项正文
└── secondaryItem*    必选   子容器 — 次图文单元
    ├── image*        必选   [src, alt] (宽高比 4:3)
    ├── title*        必选   子项标题
    └── body*         必选   子项正文
```

**PSUIP 示例:**

```xml
<!-- 带 label -->
<pairedImageTextCard>
  <label>公司简介</label>
  <title>致力于提供最先进的数字化解决方案</title>
  <content>我们围绕技术、团队与服务能力，为客户提供可持续的数字化支持。</content>
  <primaryItem>
    <image src="https://images.unsplash.com/photo-1505373877841-8d25f7d46678?w=1200&h=800" alt="企业会议与数字化方案讨论" />
    <title>关于企业</title>
    <body>我们是一家专注于人工智能和大数据领域的创新科技公司，围绕数据治理、智能分析、业务自动化与系统集成，为客户提供从方案规划到落地交付的完整支持。</body>
  </primaryItem>
  <secondaryItem>
    <image src="https://images.unsplash.com/photo-1556761175-b413da4baf72?w=1200&h=800" alt="团队协作会议" />
    <title>关于团队</title>
    <body>我们拥有一支充满活力和创新精神的技术团队，汇聚了来自不同领域的优秀人才。</body>
  </secondaryItem>
</pairedImageTextCard>

<!-- 不带 label -->
<pairedImageTextCard>
  <title>产品能力与服务优势</title>
  <content>我们围绕技术、团队与服务能力，为客户提供可持续的数字化支持。</content>
  <primaryItem>
    <image src="https://images.unsplash.com/photo-1451187580459-43490279c0fa?w=1200&h=800" alt="产品能力展示" />
    <title>产品能力</title>
    <body>提供端到端的 AI 解决方案，涵盖智能分析、自动化流程、数据可视化等核心能力。</body>
  </primaryItem>
  <secondaryItem>
    <image src="https://images.unsplash.com/photo-1552664730-d307ca884978?w=1200&h=800" alt="服务优势" />
    <title>服务优势</title>
    <body>7×24 小时技术支持、专属客户经理、敏捷响应团队，确保每一位客户都能获得及时专业的服务体验。</body>
  </secondaryItem>
</pairedImageTextCard>
```

**关键约束:**
- primaryItem 和 secondaryItem 必须同时存在
- 每个子容器内部 image/title/body 三者均必选
- 两个子项通过 CSS Grid `repeat(2, 1fr)` 并排
- label 存在时卡片高度 ≥ 更高值

---

### 4.3 multiActionCard

**用途:** 多操作入口卡片, 提供主题说明 + 多个可执行动作 (如招聘入口、下载入口)。

```
multiActionCard
├── label              可选    紫色分类标签
├── title              可选    主标题 (与 label 共存或任选)
├── description*       必选    描述正文
├── actionLabel        可选    按钮组标题 (如"应聘方式"、"下载方式")
├── primaryAction*     必选    主操作按钮 [nativeEvent, data]
└── secondaryAction    可选*   次操作按钮 (可出现多个) [nativeEvent, data]
```

**PSUIP 示例:**

```xml
<!-- 标准: label + 多个 secondaryAction -->
<multiActionCard>
  <label>加入我们</label>
  <description>成为我们团队的一员，你将有机会参与前沿技术研究，与优秀团队一起成长，共同打造行业领先的解决方案。</description>
  <actionLabel>应聘方式</actionLabel>
  <primaryAction nativeEvent="click" data="officialApply">官网在线申请</primaryAction>
  <secondaryAction nativeEvent="click" data="wechatApply">公众号后台申请</secondaryAction>
  <secondaryAction nativeEvent="click" data="emailApply">发送邮件申请</secondaryAction>
</multiActionCard>

<!-- 带标题: title + 多个 secondaryAction -->
<multiActionCard>
  <title>加入我们，共创未来</title>
  <description>我们正在寻找充满激情的技术人才，如果你对 AI 和大数据充满热情，欢迎加入我们。</description>
  <actionLabel>联系方式</actionLabel>
  <primaryAction nativeEvent="click" data="contactHR">联系HR</primaryAction>
  <secondaryAction nativeEvent="click" data="viewJobs">查看职位</secondaryAction>
  <secondaryAction nativeEvent="click" data="visitOffice">预约参观</secondaryAction>
</multiActionCard>

<!-- 简洁: 无 label 无 title, 仅 2 个按钮 -->
<multiActionCard>
  <description>立即下载我们的产品手册，了解更多产品功能与解决方案。</description>
  <actionLabel>下载方式</actionLabel>
  <primaryAction nativeEvent="click" data="downloadPDF">下载 PDF 手册</primaryAction>
  <secondaryAction nativeEvent="click" data="downloadPPT">下载 PPT 介绍</secondaryAction>
</multiActionCard>
```

**关键约束:**
- `primaryAction` 必须存在 (至少 1 个主操作)
- `secondaryAction` 可重复多次 (建议 ≤ 4 个避免选择瘫痪)
- `actionLabel` 不填时按钮组仍会渲染，但缺少语义分组标签
- 按钮网格: 3 列 `repeat(3, minmax(0, 1fr))`
- primaryAction 样式: 实心品牌色; secondaryAction 样式: 描边浅色

---

### 4.4 layeredActionCard

**用途:** 分层行动卡片, 浅青色 (`brand.2` #a6e3ef) 主视觉背景 + 半透明白色毛玻璃面板的层叠结构 (订阅、助手、会员、权益)。

```
layeredActionCard
├── icon               可选    左上图标 (与 badge 互斥, 二选一)
├── badge              可选    左上标签 (与 icon 互斥, 二选一)
├── title*             必选    主标题第一行
├── titleAccent        可选    主标题第二行 (强调色, 用于两行不同色标题)
├── description*       必选    底部浅色面板内说明文字
├── primaryAction*     必选    主按钮 [nativeEvent, data]
└── secondaryAction    可选    次按钮 [nativeEvent, data]
```

**PSUIP 示例:**

```xml
<!-- 图标 + titleAccent + 双按钮 (全功能) -->
<layeredActionCard>
  <icon>✦</icon>
  <title>订阅我们的</title>
  <titleAccent>新闻通讯</titleAccent>
  <description>获取最新的产品更新、行业资讯和独家优惠信息。</description>
  <primaryAction nativeEvent="click" data="subscribe">订阅</primaryAction>
  <secondaryAction nativeEvent="click" data="later">稍后再说</secondaryAction>
</layeredActionCard>

<!-- 标签 + 单按钮 -->
<layeredActionCard>
  <badge>官方</badge>
  <title>开始使用AI助手</title>
  <description>获取最新的产品更新、行业资讯和独家优惠信息。</description>
  <primaryAction nativeEvent="click" data="startAssistant">开启助手</primaryAction>
</layeredActionCard>

<!-- 纯标题 + 单按钮 (最简) -->
<layeredActionCard>
  <title>加入会员计划</title>
  <description>成为我们的会员，享受专属优惠、优先体验新功能以及更多增值服务。</description>
  <primaryAction nativeEvent="click" data="joinNow">立即加入</primaryAction>
</layeredActionCard>

<!-- 图标 + titleAccent + 单按钮 (版本更新/新功能引导) -->
<layeredActionCard>
  <icon>💡</icon>
  <title>产品更新</title>
  <titleAccent>v3.0 已发布</titleAccent>
  <description>新版本带来了更强大的 AI 分析能力、更流畅的交互体验，以及更多实用功能。</description>
  <primaryAction nativeEvent="click" data="upgrade">升级体验</primaryAction>
</layeredActionCard>

<!-- 标签 + titleAccent + 双按钮 (营销场景) -->
<layeredActionCard>
  <badge>限时活动</badge>
  <title>年终特惠</title>
  <titleAccent>全场 8 折起</titleAccent>
  <description>即日起至年底，购买年度会员享受超值折扣，错过再等一年。</description>
  <primaryAction nativeEvent="click" data="buyNow">立即购买</primaryAction>
  <secondaryAction nativeEvent="click" data="learnMore">了解更多</secondaryAction>
</layeredActionCard>
```

**关键约束:**
- `icon` 与 `badge` 互斥 (不同时出现)
- `titleAccent` 仅当标题需要两行且不同颜色时使用
- `secondaryAction` 存在时触发双按钮模式 (grid 2列)
- 双按钮模式下 primaryAction 自动切换为蓝色样式 (`multiPrimaryAction`)

---

### 4.5 confirmableCard

**用途:** 确认型卡片, 用于品牌展示、审批确认、推荐提醒等。**所有 slot 均为可选。**

```
confirmableCard
├── tag                可选    左上标签 (提供后隐藏飞机图标)
├── cornerIcon         可选    右上静态角标 (纯装饰, 无点击行为)
├── cornerIconAction   可选    右上可点击角标 [nativeEvent, data]
├── title              可选    主标题
├── body               可选    正文描述
└── primaryAction      可选    底部主按钮 [nativeEvent, data]
```

**PSUIP 示例 (来自 slab.md 设计规范):**

> **注意:** `<visual>` 标签在 slab.md 规范中存在但当前 RL_env 渲染器暂未实现（使用内置飞机 SVG 替代）。以下示例保留 slab.md 原文以便设计参考。

```xml
<!-- 左上 visual + 右上静态图标 (品牌展示) -->
<confirmableCard>
  <visual src="https://sop-cdn.dingcloud.com/filez/icon/8mm6fa2u7foi4j38r6r67navgpttixwi20240708114129822.png" alt="品牌图形" />
  <cornerIcon>↻</cornerIcon>
  <title>鼎道智联</title>
  <body>正文文字正文文字正文文字正文文字正文文字正文文字正文文字正文文字正文文字正文文字</body>
</confirmableCard>

<!-- 左上 tag + 右上可点击图标 + 底部按钮 (审批确认) -->
<confirmableCard>
  <tag>标签文字</tag>
  <cornerIconAction nativeEvent="click" data="open">↗</cornerIconAction>
  <title>打破常规、说到做到，年终给满！</title>
  <primaryAction nativeEvent="click" data="confirm">确认</primaryAction>
</confirmableCard>

<!-- 左上 visual + 正文 + 底部按钮 (品牌详情引导) -->
<confirmableCard>
  <visual src="https://sop-cdn.dingcloud.com/filez/icon/8mm6fa2u7foi4j38r6r67navgpttixwi20240708114129822.png" alt="品牌图形" />
  <title>企业品牌展示</title>
  <body>我们致力于为企业提供全方位的数字化解决方案，帮助客户实现业务增长与智能化转型。</body>
  <primaryAction nativeEvent="click" data="viewDetails">查看详情</primaryAction>
</confirmableCard>

<!-- 左上 tag + 右上静态图标 + 底部按钮 (推荐内容) -->
<confirmableCard>
  <tag>推荐</tag>
  <cornerIcon>★</cornerIcon>
  <title>精选内容推荐</title>
  <body>基于你的阅读偏好，我们推荐以下精选内容。内容涵盖行业趋势、技术干货和最佳实践。</body>
  <primaryAction nativeEvent="click" data="readMore">阅读更多</primaryAction>
</confirmableCard>
```
<confirmableCard>
  <cornerIcon>↻</cornerIcon>
  <title>鼎道智联</title>
  <body>正文文字正文文字正文文字正文文字正文文字正文文字正文文字正文文字正文文字正文文字</body>
</confirmableCard>

<!-- 左上 tag + 右上可点击图标 + 底部按钮 (审批确认) -->
<confirmableCard>
  <tag>推荐</tag>
  <cornerIconAction nativeEvent="click" data="open">↗</cornerIconAction>
  <title>打破常规、说到做到，年终给满！</title>
  <primaryAction nativeEvent="click" data="confirm">确认</primaryAction>
</confirmableCard>

<!-- 左上 tag + 右上静态图标 + 底部按钮 (推荐内容) -->
<confirmableCard>
  <tag>推荐</tag>
  <cornerIcon>★</cornerIcon>
  <title>精选内容推荐</title>
  <body>基于你的阅读偏好，我们推荐以下精选内容。内容涵盖行业趋势、技术干货和最佳实践。</body>
  <primaryAction nativeEvent="click" data="readMore">阅读更多</primaryAction>
</confirmableCard>
```

**关键约束:**
- 无 tag 时自动显示左上角品牌飞机 SVG 图标 (内置)
- tag 提供后飞机图标自动隐藏
- `cornerIcon` vs `cornerIconAction` — 前者纯展示无交互, 后者带按钮样式和事件
- `primaryAction` 使用粉-品牌色渐变圆角胶囊按钮
- 最小高度 320px

---

### 4.6 heroCard

**用途:** 首屏 Hero 卡片, 用于首页 Banner、活动推广、技术活动等。

```
heroCard
├── cover_image       可选    封面图 [src]
├── badge             可选    徽标/标签
├── title*            必选    主标题
├── subtitle          可选    副标题
├── metrics           可选*   度量信息 (可多条, 如 "⭐ 4.9 · 128K 用户")
├── command           可选*   命令行/代码 (可多条, 技术活动场景)
├── cta_primary       可选    主 CTA [href]
└── cta_secondary     可选    次 CTA [href]
```

**PSUIP 示例:**

```xml
<!-- 全功能: 封面 + 双CTA + metrics -->
<heroCard>
  <cover_image src="https://images.unsplash.com/photo-1507525428034-b723cf961d3e?w=1600&h=900"></cover_image>
  <badge>热门目的地</badge>
  <title>发现你的下一站旅行</title>
  <subtitle>个性化行程推荐，AI 智能规划，帮你找到更合适的旅程节奏。</subtitle>
  <metrics>⭐ 4.9 · 128K 用户</metrics>
  <metrics>🗺️ 320+ 城市灵感</metrics>
  <cta_primary href="https://example.com/plan">开始计划</cta_primary>
  <cta_secondary href="https://example.com/destinations">查看目的地</cta_secondary>
</heroCard>

<!-- 无封面 (渐变背景) + 双CTA -->
<heroCard>
  <badge>最新活动</badge>
  <title>AI 峰会 2024</title>
  <subtitle>探索人工智能的未来，与行业领袖共同探讨前沿技术与应用。</subtitle>
  <metrics>📅 2024年10月26日</metrics>
  <metrics>📍 线上/线下同步</metrics>
  <cta_primary href="https://example.com/register">立即注册</cta_primary>
  <cta_secondary href="https://example.com/agenda">查看议程</cta_secondary>
</heroCard>

<!-- 带 command 代码块 (技术活动) -->
<heroCard>
  <badge>技术活动</badge>
  <title>AI 开发工作坊</title>
  <command>pip install transformers torch</command>
  <subtitle>从零开始构建大模型应用，动手实践 RAG 与 Agent 开发。</subtitle>
  <command>git clone https://github.com/example/ai-workshop.git</command>
  <metrics>📅 2024年11月15日</metrics>
  <metrics>📍 北京 · 中关村</metrics>
  <cta_primary href="https://example.com/workshop">报名参加</cta_primary>
  <cta_secondary href="https://example.com/slides">查看讲义</cta_secondary>
</heroCard>

<!-- 纯信息型: 封面 + metrics (无CTA) -->
<heroCard>
  <cover_image src="https://example.com/meeting.png"></cover_image>
  <badge>会议邀请</badge>
  <title>AIGUI 产品讨论</title>
  <subtitle>以下为会议时间及会议地点</subtitle>
  <metrics>🕙 时间：2024年11月15日 10:00-12:00</metrics>
  <metrics>🏘 地点：神盾局</metrics>
</heroCard>
```

**关键约束:**
- `metrics` 可重复 (无需限制数量)
- `command` 可重复 (渲染为代码块样式)
- CTA 使用 `href` 而非 `nativeEvent/data` (链接跳转场景)
- 无 CTA 时卡片为纯信息展示模式

---

### 4.7 titleCenterCard

**用途:** 居中标题卡片, 用于章节分隔、标题页过渡。

```
titleCenterCard
├── text_subtitle     可选    副标题 (英文/编号, 渲染为背景水印式大字)
└── text_title*       必选    主标题
```

**PSUIP 示例:**

```xml
<titleCenterCard>
  <text_subtitle>Job Detail</text_subtitle>
  <text_title>岗位详情</text_title>
</titleCenterCard>
```

**关键约束:**
- `text_subtitle` 使用 `position:absolute` 居中于背景层, 字号随容器宽度缩放 (`min(80px, 15cqw)`)
- `text_title` 位于 subtitle 上方 (z-index: 1)
- 适合做纯标题型过渡区块

---

### 4.8 label / labelLink

**用途:** 单独标签 — 静态展示或可点击跳转。

```
label               labelLink
└── 文本内容*  必选     ├── 文本内容*  必选
                        ├── nativeEvent  可选  [click]
                        └── data         可选
```

**PSUIP 示例:**

```xml
<!-- 静态标签 -->
<label>中国市场</label>

<!-- 可点击标签 (末尾带箭头符号) -->
<labelLink nativeEvent="click" data="bindData">中国市场</labelLink>
```

---

### 4.9 bannerImagePanel

**用途:** 横幅图文面板, 使用固定背景图 + Markdown 标题。

**不使用 XML slot。** 内部直接写 Markdown 标题:

```xml
<bannerImagePanel>
  ## 智能云平台竞对动态分析
  ### 数据反馈
</bannerImagePanel>
```

**映射规则:**
| Markdown | Slot | 样式 |
|----------|------|------|
| `## text` | title | 白色, 900 weight, xl size |
| `### text` | subtitle | 白色, 350 weight, xl size |

**关键约束:**
- 背景图由组件内置 (不可通过属性自定义)
- 不支持其他 slot
- 适合作为页面的"封面段落"

---

### 4.10 textCard / textCenterCard

**用途:** 文本卡片 — 左对齐或居中展示。

```
textCard                          textCenterCard
├── text_title*       必选        ├── text_subtitle   可选
├── text_subtitle     可选        ├── text_title*     必选
├── text_text         可选        └── text_text       可选
└── cta               可选  [href, target]
```

**PSUIP 示例:**

```xml
<!-- textCard: 左对齐 + 副标题 + CTA -->
<textCard>
  <text_title>限时</text_title>
  <text_subtitle>年终大促活动</text_subtitle>
  <text_text>联想、苹果和荣耀作为 AI-PC 市场的头部品牌，各自凭借独特的产品功能和市场策略在竞争中占据一席之地。</text_text>
  <cta href="https://example.com/promo">按钮</cta>
</textCard>

<!-- textCard: 最简 -->
<textCard>
  <text_title>限时</text_title>
  <text_text>联想、苹果和荣耀作为 AI-PC 市场的头部品牌...</text_text>
  <cta href="https://example.com/promo">按钮</cta>
</textCard>

<!-- textCenterCard: 居中展示 -->
<textCenterCard>
  <text_subtitle>Section 1</text_subtitle>
  <text_title>特大标题居中</text_title>
  <text_text>联想、苹果和荣耀作为 AI-PC 市场的头部品牌...</text_text>
</textCenterCard>
```

**关键约束:**
- `textCard`: text_title 使用渐变文字 (brand→violet 渐变)
- `textCard` 有 `text_subtitle` 时触发 full 模式 (标题字号变大, 去渐变)
- `textCenterCard`: 全部居中对齐, 无 CTA slot
- CTA 使用 `href` (链接), 渲染为渐变圆角胶囊按钮

---

### 4.11 commonStyle 系列

**用途:** 网格列表 / 服务列表 — 均依赖外层 `layout:row + loop`。

#### commonStyleListItemRow

```
commonStyleListItemRow
├── icon*      必选  [key]
├── title*     必选  [key]
└── content*   必选  [key]
```

```xml
<layout:row flexWrap="wrap">
  <loop data="gridData" nativeEvent="click">
    <commonStyleListItemRow>
      <icon key="icon"></icon>
      <title key="title"></title>
      <content key="content"></content>
    </commonStyleListItemRow>
  </loop>
</layout:row>
```

#### commonStyleList + commonStyleListItem

```
commonStyleList (容器)
└── card:commonStyleListItem (子项, 可多个)
    ├── icon*      必选
    ├── title*     必选
    └── content*   必选
```

```xml
<commonStyleList>
  <card:commonStyleListItem>
    <icon>[icon:Travel/flag]</icon>
    <layout:column>
      <title>AWS</title>
      <content>美国、亚洲、亚太</content>
    </layout:column>
  </card:commonStyleListItem>
</commonStyleList>
```

#### commonStyleServiceList

```
commonStyleServiceList
├── icon*      必选  [key]
├── title*     必选  [key]
└── content*   必选  [key]
```

```xml
<layout:row flexWrap="wrap">
  <loop data="commonStyleServiceGridData" nativeEvent="click">
    <commonStyleServiceList>
      <icon key="icon"></icon>
      <title key="title"></title>
      <content key="content"></content>
    </commonStyleServiceList>
  </loop>
</layout:row>
```

#### commonStyleServiceListDesc

```
commonStyleServiceListDesc
├── icon*      必选  [key]
├── title*     必选  [key]
└── desc*      必选  [key]
```

```xml
<layout:row flexWrap="wrap">
  <loop data="serviceData" nativeEvent="click">
    <commonStyleServiceListDesc>
      <icon key="icon"></icon>
      <layout:column>
        <title key="title"></title>
        <desc key="content"></desc>
      </layout:column>
    </commonStyleServiceListDesc>
  </loop>
</layout:row>
```

#### commonStyleServiceListCompact

```
commonStyleServiceListCompact
├── icon*      必选  [key]
├── title*     必选  [key]
└── desc*      必选  [key]
```

```xml
<layout:row flexWrap="wrap">
  <loop data="commonStyleServiceGridDataCompact" nativeEvent="click">
    <commonStyleServiceListCompact>
      <icon key="icon"></icon>
      <layout:column>
        <title key="title"></title>
        <desc key="content"></desc>
      </layout:column>
    </commonStyleServiceListCompact>
  </loop>
</layout:row>
```

- 所有 commonStyle* 组件必须配合 `layout:row flexWrap="wrap"` + `loop` 使用
- `flexWrap="wrap"` 使网格在容器宽度不足时自动换行
- 每个 item 内 icon/title/content(或desc) 三者均必选

---

### 4.12 tableCommonStyle

**用途:** 统一样式表格, 非 XML 组件。

```markdown
[table:commonStyle]
| DingOS版本号 | 设备数量 | 操作 |
|-------------|---------|------|
| AWS         | 美国、亚洲、亚太 | ⟳  ⋮ |
| Azure       | 全球20+区域    | ⟳  ⋮ |
| 阿里云       | 中国大陆主要城市 | ⟳  ⋮ |
```

**规则:**
- 以 `[table:commonStyle]` 声明开头
- 紧跟标准 Markdown 表格 (表头 + 分隔行 + 数据行)
- 无 slot 概念，不可嵌套其他组件

---

### 4.13 扩展组件

以下组件在 RL_env 中注册但属于兼容/过渡期组件, 列出供参考。

#### productCard

```
productCard
├── image*         必选  [src, alt]
├── title*         必选
├── description    可选
├── price          可选
└── button         可选  [href]
```

#### metricCard

```
metricCard
├── metric_label*  必选
├── metric_value*  必选
├── trend_icon     可选
├── trend_value    可选
├── chart_mini     可选
├── time_range     可选
└── status         可选
```

#### simpleCard

```
simpleCard
├── itemTitle*         必选
└── itemDescription    可选
```

#### commentListCard / commentStyleListCard

```
commentListCard
├── title       可选
├── subtitle    可选
└── loop > itemContent*  (可重复子项)
    ├── avatar      [src, key]
    ├── name        [key]
    ├── text        [key]
    ├── desc        [key]
    └── timestamp   [key]
```

#### statusCard

```
statusCard
├── status_type*  必选
├── message*      必选
├── progress      可选
├── timestamp     可选
└── cta           可选  [href, target]
```

#### eventCard

```
eventCard
├── image         可选  [src, alt]
├── tag           可选
├── event_title*  必选
├── event_time    可选
└── cta           可选  [href, target]
```

#### tableCard

```
tableCard
├── icon          可选
├── badge         可选
├── title*        必选
├── subtitle      可选
├── description   可选
├── table*        必选
└── footer        可选
```

---

### 4.14 其它 RL_env 注册组件 (补充)

以下组件在 RL_env `index.js` 中注册但未出现在 `slab.md` 标准展示中，属于扩展组件或旧体系兼容卡。

#### contentSummaryCard

与 `summaryCard` 结构高度相似的变体。使用 `description` 替代 `text`，`primaryAction`/`footerAction` 替代 `commit`/`commitWide`。

```
contentSummaryCard
├── title*            必选    主标题
├── description*      必选    摘要描述
├── icon              可选    装饰图标 (写死，不可替换)
├── primaryAction     可选    普通按钮 [nativeEvent, data]
├── footerAction      可选    宽按钮 (与 primaryAction 互斥)
├── coverImage        可选    顶部图片 [src]
├── thumbnail         可选    缩略图 (横向布局模式) [src]
├── backgroundImage   可选    背景图 [src]
└── command           可选    命令行
```

#### summaryTransparentCard

`summaryCard` 的透明背景变体，slot 一致但去掉卡片底色、外边框和阴影。适合嵌入已有背景的容器。

#### hiringCard 系列 (5 个卡片)

招聘/人才场景专用卡片组：

```
hiringNewTitleCard                 hiringNewPersonCard
├── title*         必选             ├── title*         必选
├── desc           可选             ├── name*          必选
└── badge          可选             ├── badge          可选
                                    └── desc           可选

hiringNewAvatarCard                 hiringDarkNewAvatarCard
├── title*         必选             (同左, 深色渐变背景)
├── name*          必选
├── badge          可选
├── desc           可选
└── avatar         可选  [src]
```

#### 旧体系兼容卡片 (mediaCardSeries.js 中注册)

以下卡片来自旧标签体系 (`CARD_ACTION_LABELS`)，在 RL_env 中仍保留渲染支持但不在新 Slab 标准中：

| 卡片 | 用途 |
|------|------|
| `contentDisplayCard` | 内容展示卡 (image, title, subtitle, tags*, rating, price, location, cta) |
| `actionCard` | 操作引导卡 (icon, badge, title, description, cta_primary, cta_secondary) |
| `eventCard` | 事件信息卡 (image, tag, event_title, event_time, cta) |
| `statusCard` | 状态卡 (status_type*, message*, progress, timestamp, cta) |
| `tableCard` | 表格卡 (icon, badge, title, subtitle, description, table, footer) |
| `feedListCard` | 信息列表卡 (title, subtitle, items* > avatar/icon/text/timestamp/cta_inline) |

---

## 5. Layout Modes 条件系统

每个组件通过 `layoutModes` 数组定义多个 layout variant。条件由 `has:slotName` 表达式驱动。

### 条件表达式

| 表达式 | 含义 |
|--------|------|
| `has:slotName` | 该 slot 存在 (非空) |
| `has:slotName && has:otherSlot` | 两个 slot 同时存在 |
| `has:slotName \|\| has:otherSlot` | 任一 slot 存在 |
| `default` | 无条件匹配 (兜底, 必须放最后) |

### summaryCard 的条件链

```
has:backgroundImage && has:commitWide  → 背景图宽按钮模式
has:backgroundImage                    → 背景图默认模式
has:topImage && has:commitWide         → 上图宽按钮模式
has:topImage                           → 上图默认模式
has:preview                            → 横向预览模式
has:commitWide                         → 纵向宽按钮模式
has:icon                               → 纵向图标模式
default                                → 默认纵向模式
```

### pairedImageTextCard 的条件链

```
has:label  → 带紫色标签模式
default    → 无标签模式
```

### multiActionCard 的条件链

```
(default)  → 单模式 (通过内部 `has:xxx` 条件控制子块显示/隐藏)
```

### layeredActionCard 的条件链

```
has:icon && has:secondaryAction        → 图标+双按钮
has:badge && has:secondaryAction       → 标签+双按钮
has:secondaryAction                    → 无标识+双按钮
has:icon                               → 图标+单按钮
has:badge                              → 标签+单按钮
default                                → 无标识+单按钮
```

### textCard 的条件链

```
has:text_subtitle  → full 模式 (标题无渐变, 字号变大)
default            → default 模式 (标题渐变色)
```

---

## 6. Slot 互斥 / 共存关系

### 互斥对 (不应同时出现)

| 组件 | 互斥对 | 说明 |
|------|--------|------|
| summaryCard | `commit` ⟂ `commitWide` | 两种按钮样式, 二选一 |
| summaryCard | `backgroundImage` ⟂ `topImage` ⟂ `preview` | 三种视觉元素通常不同时出现 |
| layeredActionCard | `icon` ⟂ `badge` | 左上标识二选一 |
| confirmableCard | `cornerIcon` ⟂ `cornerIconAction` | 右上角标二选一 |
| multiActionCard | `label` ⟂ `title` | 不互斥但很少同时出现 |

### 共存增强

| 组件 | 组合 | 效果 |
|------|------|------|
| summaryCard | `icon` + `preview` | 信息密度最高 (图标+预览图+标题+摘要) |
| summaryCard | `topImage` + `icon` | 图标叠在图片下方, 品牌/类型标识 |
| layeredActionCard | `title` + `titleAccent` | 两行标题且第二行强调色 |
| layeredActionCard | `icon` + `secondaryAction` | 图标模式+双按钮 |
| heroCard | `metrics*` + `command*` | 度量信息和技术命令可同时出现 |

---

## 7. 属性能力矩阵

### 按 Slot 类型

| metaType | 典型 slot | 支持属性 |
|----------|----------|---------|
| `text` | title, subtitle, description, body, text, content, label, badge, metrics, command, text_title, text_subtitle, text_text, desc, actionLabel | `key` |
| `image` | image, cover_image, preview, topImage, backgroundImage | `src`, `alt` |
| `button` (动作) | primaryAction, secondaryAction, commit, commitWide, cornerIconAction | `nativeEvent`, `data` |
| `button` (链接) | cta, cta_primary, cta_secondary, button | `href`, `target` |
| `text` (summaryCard title 专属) | title (仅 summaryCard) | `title` (tooltip) |

### 按属性索引

| 属性 | 适用组件.适用Slot |
|------|------------------|
| `key` | **所有** slot |
| `src` | summaryCard.preview, summaryCard.topImage, summaryCard.backgroundImage, pairedImageTextCard.image, heroCard.cover_image, productCard.image, commentListCard.avatar |
| `alt` | pairedImageTextCard.image, heroCard.cover_image, productCard.image |
| `nativeEvent` | 仅 `"click"` — multiActionCard.primaryAction, multiActionCard.secondaryAction, layeredActionCard.primaryAction, layeredActionCard.secondaryAction, confirmableCard.cornerIconAction, confirmableCard.primaryAction, summaryCard.commit, summaryCard.commitWide, labelLink |
| `data` | 同上 (与 nativeEvent 配对使用) |
| `href` | heroCard.cta_primary, heroCard.cta_secondary, textCard.cta, productCard.button, statusCard.cta, eventCard.cta |
| `target` | 同上 |
| `title` (tooltip) | **仅** summaryCard.title |

---

## 8. 子容器结构汇总

### pairedImageTextCard 子容器

```
primaryItem / secondaryItem  (metaType: feedItem)
├── image*  [src, alt]  (metaType: image)
├── title*              (metaType: text)
└── body*               (metaType: text)
```

子容器行为:
- 每个 item 渲染为独立 column flex 容器
- image 区域宽高比 4:3, 顶部圆角
- title + body 位于 image 下方, 带内边距
- 两个 item 通过 CSS Grid 并排

### commentListCard 子容器

```
loop > itemContent*  (metaType: feedItem)
├── avatar      [src, key]  (metaType: image)
├── name        [key]       (metaType: text)
├── text        [key]       (metaType: text)
├── desc        [key]       (metaType: text)
└── timestamp   [key]       (metaType: text)
```

子容器行为:
- 每个 itemContent 通过 `loop` 循环渲染
- avatar 在左, 其余在右通过 column 排列
- 每个 item 之间通过分隔线隔开

### commonStyleList 子容器

```
commonStyleList 容器
└── card:commonStyleListItem  (子项)
    ├── icon*      (metaType: text/icon)
    ├── title*     (metaType: text)
    └── content*   (metaType: text)
```

子容器行为:
- 单项内部通过 `layout:column` 排列 icon + title + content
- icon 可引用 IconPark 图标库 `[icon:Category/name]`

---

## 附录: 快速索引

### 按场景选择组件

| 需求场景 | 推荐组件 |
|---------|---------|
| AI 生成结果展示 | summaryCard (横向+预览) |
| 消息/通知列表 | summaryCard (默认纵向) |
| 品牌/产品介绍 | pairedImageTextCard (带 label) |
| 多渠道/多入口引导 | multiActionCard |
| 订阅/注册引导 (需退路) | layeredActionCard (双按钮) |
| 营销活动推广 | layeredActionCard (badge + titleAccent + 双按钮) |
| 审批/确认操作 | confirmableCard (tag + cornerIconAction + primaryAction) |
| 首页 Banner | heroCard (封面+metrics+双CTA) |
| 技术活动推广 | heroCard (command 代码块) |
| 纯信息展示 (无交互) | heroCard (封面+metrics, 无CTA) |
| 章节分隔/标题页 | titleCenterCard |
| 促销文案 | textCard (left, text_subtitle + cta) |
| 金句/宣言/品牌陈述 | textCenterCard |
| 内容分类标签 | label / labelLink |
| 报告封面/头图 | bannerImagePanel |
| 数据表格 | tableCommonStyle |
| 服务网格 | commonStyleServiceList 系列 |
| 设置/菜单列表 | commonStyleList + commonStyleListItem |
| 评论/动态列表 | commentListCard |
| 产品展示 | productCard |
| 指标/KPI 卡片 | metricCard |

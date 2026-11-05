# Slab 组件用法说明

本文档说明 **Slab 设计系统** 中各顶层 PSUIP 组件及其内部 slot 的写法、布局规则与约束。示例均采用**实际业务静态写法**（slot 内直接写内容，不用 `loop` / 空 `key`），与 Slab 页签视觉效果等价。实现细节见 `src/app/utils/eightElement/styles/component/`。**各 Card 特点、适用场景与视觉风格分类见 §7。**

---

## 1. 文档范围

### 1.1 顶层组件清单

| 分类 | 顶层标记 |
|------|----------|
| Card 类 | `summaryCard` `pairedImageTextCard` `multiActionCard` `layeredActionCard` `confirmableCard` `heroCard` `titleCenterCard` `textCard` `textCenterCard` |
| 文字/标签 | `label` `labelLink` `bannerImagePanel` |
| 列表/表格 | `commonStyleListItemRow` `commonStyleList` `card:commonStyleListItem` `commonStyleServiceList` `commonStyleServiceListDesc` `commonStyleServiceListCompact` `[table:commonStyle]` |

### 1.2 层级关系

```
layout:root / layout:column / layout:row   ← 页面骨架（建议包裹所有顶层组件）
  └── 顶层组件（summaryCard、heroCard …）   ← 本文档重点
        └── 内部 slot（title、icon …）      ← 仅在该组件内有效
```

**注意：** 内部 slot 名称只在所属组件内有效。例如 `pairedImageTextCard` 外层有 `<title>`，子模块 `primaryItem` 内也有 `<title>`，二者语义不同。

---

## 2. 通用规则

### 2.1 布局包裹

- 顶层组件应放在 `layout:*` 容器内（通常 `layout:root` → `layout:column`）。
- 页面主体建议纵向堆叠；局部才使用 `layout:row`。
- `commonStyle` 系列多条目时，**重复写多个组件块**即可；`<loop>` + `key` 仅用于可选的数据驱动场景（见 §2.4）。

### 2.2 事件绑定（操作类 slot）

以下 slot 视觉上像按钮，底层是文本容器，**必须**使用 `nativeEvent` + `data` 响应点击，不使用 `<button>` 默认跳转：

```xml
<primaryAction nativeEvent="click" data="bindData">按钮文字</primaryAction>
```

- `nativeEvent` 值用双引号：`nativeEvent="click"`
- 每个 `nativeEvent` 必须配套 `data="..."`

适用 slot：`primaryAction` `secondaryAction` `cornerIconAction`（以及 `labelLink`）。

### 2.3 链接类 CTA

`heroCard` 的 `cta_primary` / `cta_secondary`、`textCard` 的 `cta` 支持 `href` / `target`，走链接语义：

```xml
<cta_primary href="https://example.com">开始计划</cta_primary>
```

### 2.4 可选：`key` 与 `<loop>`（数据驱动）

本文档示例均采用 **静态写法**（slot 内直接写内容）。若运行时由后端注入 JSON，可使用 `key="字段名"` 或 `<loop data="数据源">`；渲染时会合并 `data` / 组件 `example` / `sampleData.js`。**AI 生成与普通页面默认应静态写满，不必使用 loop。**

| 写法 | 适用场景 |
|------|----------|
| slot 内直接写文案 | 默认推荐 |
| `key="字段名"` + 空标签体 | 字段值运行时才知道 |
| `<loop data="...">` | 同结构条目数量运行时才知道 |

### 2.5 命名严格性

- `heroCard` 封面 slot 为 **`cover_image`**（下划线），不可写成 `coverImage`。
- `featureHeroCard`（非 Slab 页签）才使用 `coverImage`，二者不可混用。

### 2.6 文本约束

- 组件文本 slot 内**禁止**使用 `<br/>` 换行；多段内容拆成多个组件或 Markdown 段落。

---

## 3. Card 类组件

### 3.1 `<summaryCard>` 摘要卡

**用途：** 任务摘要、进度提示、带操作入口的短内容卡片。根据 slot 组合自动切换布局。

**视觉：** 蓝紫发光阴影 + 半透毛玻璃 + 圆角；`backgroundImage` 模式下标题/正文自动变白色；按钮为粉-品牌色渐变胶囊。

#### 内部 slot

| slot | 必填 | 可重复 | 属性 | 说明 |
|------|------|--------|------|------|
| `title` | 是 | 否 | `title`（tooltip） | 卡片标题；`title="..."` 可设悬停 tooltip |
| `text` | 否 | 否 | — | 摘要正文 |
| `icon` | 否 | 否 | — | 标题左侧装饰位；可无文本，图标由 slot 样式渲染 |
| `commit` | 否 | 否 | — | 右上角小胶囊按钮（与 `commitWide` 二选一） |
| `commitWide` | 否 | 否 | — | 底部通栏宽按钮（与 `commit` 二选一） |
| `preview` | 否 | 否 | `src` | 右侧预览图，触发横向布局 |
| `topImage` | 否 | 否 | `src` | 顶部大图 |
| `backgroundImage` | 否 | 否 | `src` | 全卡背景图 |
| `command` | 否 | 是 | — | 代码行（背景图模式可用） |

#### 布局模式（按优先级自动匹配）

| 模式 | 触发条件 | 布局特征 |
|------|----------|----------|
| 背景图 + 宽按钮 | `backgroundImage` + `commitWide` | 背景铺满，内容沉底，通栏按钮 |
| 背景图 | `backgroundImage` | 背景铺满，标题区可带 `commit` |
| 上图 + 宽按钮 | `topImage` + `commitWide` | 顶部大图 + 下方内容 + 通栏按钮 |
| 上图 | `topImage` | 顶部大图 + 标题/摘要/小按钮 |
| 横向预览 | `preview` | 左文右图（122×184） |
| 宽按钮 | `commitWide`（无图） | 纵向 + 底部通栏按钮 |
| 带图标 | `icon` | 纵向，标题行含图标 |
| 默认 | 以上均不满足 | 纵向：标题 + 摘要 + 右上角 `commit` |

#### 示例

以下 7 种写法与 Slab 页签各布局变体一一对应，均为**静态内容**（无 `key` / `loop`）。

```xml
<!-- 1. 默认纵向 -->
<summaryCard>
  <title title="鼠标悬停可看完整标题">生成岗位JD完成（悬停看 tooltip）</title>
  <commit>查看过程</commit>
  <text>已生成完整岗位描述，请核对后发布。</text>
</summaryCard>

<!-- 2. 带图标 -->
<summaryCard>
  <icon></icon>
  <title title="查看详情">生成岗位JD完成</title>
  <commit>查看过程</commit>
  <text>已生成完整岗位描述，请核对后发布。</text>
</summaryCard>

<!-- 3. 横向布局 + 预览 -->
<summaryCard>
  <title title="卡片标题提示">生成岗位JD完成</title>
  <commit>查看过程</commit>
  <text>已生成完整岗位描述，请核对后发布。</text>
  <preview src="https://sop-cdn.dingcloud.com/aigui/file/rzrcm49z88yo6gnja2ehg7r87s9m72tt20260210101743900.png?w=200&h=200"></preview>
</summaryCard>

<!-- 4. 图标 + 预览 -->
<summaryCard>
  <icon></icon>
  <title title="悬停显示此标题">生成岗位JD完成</title>
  <commit>查看过程</commit>
  <text>已生成完整岗位描述，请核对后发布。</text>
  <preview src="https://sop-cdn.dingcloud.com/aigui/file/rzrcm49z88yo6gnja2ehg7r87s9m72tt20260210101743900.png?w=200&h=200"></preview>
</summaryCard>

<!-- 5. 上图 + 小按钮 -->
<summaryCard>
  <topImage src="https://sop-cdn.dingcloud.com/aigui/file/rzrcm49z88yo6gnja2ehg7r87s9m72tt20260210101743900.png?w=200&h=200"></topImage>
  <icon></icon>
  <title title="标题提示">生成岗位JD完成</title>
  <commit>查看过程</commit>
  <text>已生成完整岗位描述，请核对后发布。</text>
</summaryCard>

<!-- 6. 上图 + 宽按钮 -->
<summaryCard>
  <topImage src="https://sop-cdn.dingcloud.com/aigui/file/rzrcm49z88yo6gnja2ehg7r87s9m72tt20260210101743900.png?w=200&h=200"></topImage>
  <icon></icon>
  <title title="完整标题说明">生成岗位JD完成</title>
  <text>已生成完整岗位描述，请核对后发布。</text>
  <commitWide>查看过程</commitWide>
</summaryCard>

<!-- 7. 背景图 + 宽按钮 -->
<summaryCard>
  <backgroundImage src="https://sop-cdn.dingcloud.com/aigui/file/rzrcm49z88yo6gnja2ehg7r87s9m72tt20260210101743900.png?w=400&h=400"></backgroundImage>
  <title title="背景卡片标题">生成岗位JD完成</title>
  <text>已生成完整岗位描述，请核对后发布。</text>
  <commitWide>查看过程</commitWide>
</summaryCard>
```

---

### 3.2 `<pairedImageTextCard>` 双子图文卡

**用途：** 一个主题下**并列展示两个**图文说明项，如「关于企业 / 关于团队」。

**约束：**
- 必须同时提供 `primaryItem` 和 `secondaryItem`，不可只用其一。
- 不可用于单个或三个及以上并列内容。
- 每个子项必须包含 `image` + `title` + `body`。

#### 外层 slot

| slot | 必填 | 可重复 | 说明 |
|------|------|--------|------|
| `label` | 否 | 否 | 紫色分组标题 |
| `title` | 是 | 否 | 整组主题标题（黑色） |
| `content` | 是 | 否 | 整组背景说明 |
| `primaryItem` | 是 | 否 | 第一个子内容（左/第一项） |
| `secondaryItem` | 是 | 否 | 第二个子内容（右/第二项） |

#### `primaryItem` / `secondaryItem` 内部 slot

| 子 slot | 必填 | 属性 | 说明 |
|---------|------|------|------|
| `image` | 是 | `src`, `alt` | 4:3 比例图片 |
| `title` | 是 | — | 子项标题 |
| `body` | 是 | — | 子项正文 |

#### 布局模式

| 模式 | 触发条件 |
|------|----------|
| `withLabel` | 有 `label` |
| `default` | 无 `label` |

两种模式均为：外层标题区 + 2 列 grid 并排子项。

#### 示例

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
    <body>提供端到端的 AI 解决方案，涵盖智能分析、自动化流程、数据可视化等核心能力，帮助企业实现智能决策。</body>
  </primaryItem>
  <secondaryItem>
    <image src="https://images.unsplash.com/photo-1552664730-d307ca884978?w=1200&h=800" alt="服务优势" />
    <title>服务优势</title>
    <body>7×24 小时技术支持、专属客户经理、敏捷响应团队，确保每一位客户都能获得及时专业的服务体验。</body>
  </secondaryItem>
</pairedImageTextCard>
```

---

### 3.3 `<multiActionCard>` 多按钮操作卡

**用途：** 一段说明下提供多个并列操作入口（应聘方式、下载渠道、联系方式等）。

**约束：** 不适合只有一个按钮的场景；至少 1 个 `primaryAction`。

#### 内部 slot

| slot | 必填 | 可重复 | 事件 | 说明 |
|------|------|--------|------|------|
| `label` | 否 | 否 | — | 顶部紫色分组标题 |
| `title` | 否 | 否 | — | 可选主标题（与 `label` 可并存） |
| `description` | **是** | 否 | — | 主要说明文字 |
| `actionLabel` | 否 | 否 | — | 按钮组小标题 |
| `primaryAction` | **是** | 否 | `nativeEvent` `data` | 主按钮（品牌蓝实心） |
| `secondaryAction` | 否 | **是** | `nativeEvent` `data` | 次按钮（品牌蓝描边），3 列 grid 排列 |

#### 示例

```xml
<!-- 标准 -->
<multiActionCard>
  <label>加入我们</label>
  <description>成为我们团队的一员，你将有机会参与前沿技术研究，与优秀团队一起成长，共同打造行业领先的解决方案。</description>
  <actionLabel>应聘方式</actionLabel>
  <primaryAction nativeEvent="click" data="officialApply">官网在线申请</primaryAction>
  <secondaryAction nativeEvent="click" data="wechatApply">公众号后台申请</secondaryAction>
  <secondaryAction nativeEvent="click" data="emailApply">发送邮件申请</secondaryAction>
</multiActionCard>

<!-- 带标题 -->
<multiActionCard>
  <title>加入我们，共创未来</title>
  <description>我们正在寻找充满激情的技术人才，如果你对 AI 和大数据充满热情，欢迎加入我们。</description>
  <actionLabel>联系方式</actionLabel>
  <primaryAction nativeEvent="click" data="contactHR">联系HR</primaryAction>
  <secondaryAction nativeEvent="click" data="viewJobs">查看职位</secondaryAction>
  <secondaryAction nativeEvent="click" data="visitOffice">预约参观</secondaryAction>
</multiActionCard>

<!-- 简洁 -->
<multiActionCard>
  <description>立即下载我们的产品手册，了解更多产品功能与解决方案。</description>
  <actionLabel>下载方式</actionLabel>
  <primaryAction nativeEvent="click" data="downloadPDF">下载 PDF 手册</primaryAction>
  <secondaryAction nativeEvent="click" data="downloadPPT">下载 PPT 介绍</secondaryAction>
</multiActionCard>
```

---

### 3.4 `<layeredActionCard>` 层叠式行动卡

**用途：** 紫色主视觉背景 + 底部半透明白色面板，强调 1～2 个行动入口（订阅、开启助手、加入会员等）。

#### 内部 slot

| slot | 必填 | 可重复 | 互斥/组合 | 事件 | 说明 |
|------|------|--------|-----------|------|------|
| `icon` | 否 | 否 | 与 `badge` 二选一 | — | 左上角图标 |
| `badge` | 否 | 否 | 与 `icon` 二选一 | — | 左上角小标签 |
| `title` | **是** | 否 | 可与 `titleAccent` 组合 | — | 主标题第一行 |
| `titleAccent` | 否 | 否 | 配合 `title` 双行标题 | — | 第二行强调（900 字重） |
| `description` | **是** | 否 | — | — | 底部浅色面板内说明 |
| `primaryAction` | **是** | 否 | — | `nativeEvent` `data` | 主操作 |
| `secondaryAction` | 否 | 否 | 与 `primaryAction` 组成双按钮 | `nativeEvent` `data` | 次操作 |

#### 布局模式

| 模式 | 触发条件 | 按钮 |
|------|----------|------|
| `withIconAndActions` | `icon` + `secondaryAction` | 双按钮 |
| `withBadgeAndActions` | `badge` + `secondaryAction` | 双按钮 |
| `withActions` | 仅 `secondaryAction` | 双按钮 |
| `withIcon` | 仅 `icon` | 单按钮 |
| `withBadge` | 仅 `badge` | 单按钮 |
| `default` | 以上均不满足 | 单按钮 |

双按钮时：`primaryAction` 品牌蓝实心，`secondaryAction` 浅蓝描边。

#### 示例

```xml
<!-- 图标 + 双按钮 -->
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

<!-- 纯标题 + 单按钮 -->
<layeredActionCard>
  <title>加入会员计划</title>
  <description>成为我们的会员，享受专属优惠、优先体验新功能以及更多增值服务。</description>
  <primaryAction nativeEvent="click" data="joinNow">立即加入</primaryAction>
</layeredActionCard>
```

---

### 3.5 `<confirmableCard>` 可确认内容卡

**用途：** 品牌展示、任务确认、带操作语义的内容卡（确认、刷新、查看详情等）。

**视觉：** brand.0 浅蓝底。左上角 **`visual`（贴边图片）与 `tag`（小字标签）二选一**；无二者时展示默认品牌飞机 SVG 背景。

#### 内部 slot

| slot | 必填 | 可重复 | 互斥/组合 | 事件 | 说明 |
|------|------|--------|-----------|------|------|
| `tag` | 否 | 否 | 与 `visual` 二选一 | — | 左上角小文字标签 |
| `visual` | 否 | 否 | 与 `tag` 二选一 | `src` `alt` | 左上角贴边品牌图/图形（见示例 1、3） |
| `cornerIcon` | 否 | 否 | 与 `cornerIconAction` 按需选 | — | 右上角静态图标，仅展示 |
| `cornerIconAction` | 否 | 否 | — | `nativeEvent` `data` | 右上角可点击图标按钮 |
| `title` | 否 | 否 | — | — | 品牌蓝 900 字重标题 |
| `body` | 否 | 否 | — | — | 正文说明 |
| `primaryAction` | 否 | 否 | — | `nativeEvent` `data` | 底部粉紫渐变按钮 |
#### 示例

```xml
<!-- 1. 左上图片 + 右上静态图标 -->
<confirmableCard>
  <visual src="https://sop-cdn.dingcloud.com/filez/icon/8mm6fa2u7foi4j38r6r67navgpttixwi20240708114129822.png" alt="品牌图形" />
  <cornerIcon>↻</cornerIcon>
  <title>鼎道智联</title>
  <body>正文文字正文文字正文文字正文文字正文文字正文文字正文文字正文文字正文文字正文文字</body>
</confirmableCard>

<!-- 2. 左上 tag + 右上可点击图标 + 底部按钮 -->
<confirmableCard>
  <tag>标签文字</tag>
  <cornerIconAction nativeEvent="click" data="open">↗</cornerIconAction>
  <title>打破常规、说到做到，年终给满！</title>
  <primaryAction nativeEvent="click" data="confirm">确认</primaryAction>
</confirmableCard>

<!-- 3. 左上图片 + 正文 + 底部按钮 -->
<confirmableCard>
  <visual src="https://sop-cdn.dingcloud.com/filez/icon/8mm6fa2u7foi4j38r6r67navgpttixwi20240708114129822.png" alt="品牌图形" />
  <title>企业品牌展示</title>
  <body>我们致力于为企业提供全方位的数字化解决方案，帮助客户实现业务增长与智能化转型。</body>
  <primaryAction nativeEvent="click" data="viewDetails">查看详情</primaryAction>
</confirmableCard>

<!-- 4. 左上 tag + 右上静态图标 + 底部按钮 -->
<confirmableCard>
  <tag>推荐</tag>
  <cornerIcon>★</cornerIcon>
  <title>精选内容推荐</title>
  <body>基于你的阅读偏好，我们推荐以下精选内容。内容涵盖行业趋势、技术干货和最佳实践。</body>
  <primaryAction nativeEvent="click" data="readMore">阅读更多</primaryAction>
</confirmableCard>
```

---

### 3.6 `<heroCard>` 主视觉 Hero 卡

**用途：** 页面首屏主视觉、活动/会议/产品重点推荐。

#### 内部 slot

| slot | 必填 | 可重复 | 属性 | 说明 |
|------|------|--------|------|------|
| `cover_image` | 否 | 否 | `src`, `alt` | 封面大图；有则进入封面模式 |
| `badge` | 否 | 否 | — | 毛玻璃半透小标签 |
| `title` | **是** | 否 | — | 主标题（heroTitle） |
| `subtitle` | 否 | 否 | — | 副标题 |
| `command` | 否 | **是** | — | 代码行 |
| `metrics` | 否 | **是** | — | 关键指标（时间、地点、评分等） |
| `cta_primary` | 否 | 否 | `href`, `target` | 实心主按钮，右对齐 |
| `cta_secondary` | 否 | 否 | `href`, `target` | 描边次按钮 |

#### 布局模式

| 模式 | 触发条件 | 背景 |
|------|----------|------|
| `withCover` | 有 `cover_image` | 封面全铺 + 浮层内容 |
| 默认 | 无 `cover_image` | 蓝-紫-黑三层渐变 |

#### 示例

```xml
<!-- 带封面 + 双 CTA -->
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

<!-- 无封面（渐变背景） -->
<heroCard>
  <badge>最新活动</badge>
  <title>AI 峰会 2024</title>
  <subtitle>探索人工智能的未来，与行业领袖共同探讨前沿技术与应用。</subtitle>
  <metrics>📅 2024年10月26日</metrics>
  <metrics>📍 线上/线下同步</metrics>
  <cta_primary href="https://example.com/register">立即注册</cta_primary>
  <cta_secondary href="https://example.com/agenda">查看议程</cta_secondary>
</heroCard>

<!-- 封面 + 仅 metrics（无 CTA） -->
<heroCard>
  <cover_image src="https://sop-cdn.dingcloud.com/aigui/file/ag4baygrjj38y128iauxh0yy7isdpcj820260311162754792.png"></cover_image>
  <badge>会议邀请</badge>
  <title>AIGUI 产品讨论</title>
  <subtitle>以下为会议时间及会议地点</subtitle>
  <metrics>🕙 时间：2024年11月15日  10:00-12:00</metrics>
  <metrics>🏘 地点：神盾局</metrics>
</heroCard>
```

---

### 3.7 `<titleCenterCard>` 标题居中卡

**用途：** 章节标题、页面分区标题；副标题作为超大背景字，主标题叠加其上。

#### 内部 slot

| slot | 必填 | 说明 |
|------|------|------|
| `text_subtitle` | 否 | 超大浅紫背景字（absolute 居中） |
| `text_title` | **是** | 前景主标题（黑色，叠在上方） |

#### 示例

```xml
<titleCenterCard>
  <text_subtitle>Job Detail</text_subtitle>
  <text_title>岗位详情</text_title>
</titleCenterCard>
```

---

### 3.8 `<textCard>` / `<textCenterCard>` 文字卡片

#### `<textCard>` — 左对齐

| slot | 必填 | 属性 | 说明 |
|------|------|------|------|
| `text_title` | **是** | — | 主标题；无副标题时为渐变紫色 |
| `text_subtitle` | 否 | — | 副标题；有时主标题变为浅紫色 |
| `text_text` | 否 | — | 正文（浅灰） |
| `cta` | 否 | `href`, `target` | 底部渐变按钮 |

**布局：** 有 `text_subtitle` → `full` 模式；否则 `default` 模式。

#### `<textCenterCard>` — 居中

| slot | 必填 | 说明 |
|------|------|------|
| `text_subtitle` | 否 | 浅紫色副标题 |
| `text_title` | **是** | 黑色主标题，居中 |
| `text_text` | 否 | 浅灰正文，居中 |

#### 示例

```xml
<!-- 文本靠左，无副标题 -->
<textCard>
  <text_title>限时</text_title>
  <text_text>联想、苹果和荣耀作为 AI-PC 市场的头部品牌，各自凭借独特的产品功能和市场策略在竞争中占据一席之地。以下是联想、苹果和荣耀的销售份额占比。</text_text>
  <cta href="https://example.com/promo">按钮</cta>
</textCard>

<!-- 文本靠左，有副标题 -->
<textCard>
  <text_title>限时</text_title>
  <text_subtitle>年终大促活动</text_subtitle>
  <text_text>联想、苹果和荣耀作为 AI-PC 市场的头部品牌，各自凭借独特的产品功能和市场策略在竞争中占据一席之地。以下是联想、苹果和荣耀的销售份额占比。</text_text>
  <cta href="https://example.com/promo">按钮</cta>
</textCard>

<!-- 文本居中 -->
<textCenterCard>
  <text_subtitle>Section 1</text_subtitle>
  <text_title>特大标题居中</text_title>
  <text_text>联想、苹果和荣耀作为 AI-PC 市场的头部品牌，各自凭借独特的产品功能和市场策略在竞争中占据一席之地。以下是联想、苹果和荣耀的销售份额占比。</text_text>
</textCenterCard>
```

---

## 4. 文字/标签类组件

### 4.1 `<label>` / `<labelLink>`

| 标记 | 用途 | 事件 |
|------|------|------|
| `<label>` | 纯展示标签，圆角胶囊 | 无 |
| `<labelLink>` | 可点击标签，带右箭头 | `nativeEvent="click"` `data="..."` |

```xml
<label>中国市场</label>
<labelLink nativeEvent="click" data="bindData">中国市场</labelLink>
```

---

### 4.2 `<bannerImagePanel>` 横幅图片面板

**用途：** 固定背景图的横幅区块。

**内容写法：** 内部直接写 Markdown，`##` 映射为主标题，`###` 映射为副标题（白字）。

```xml
<bannerImagePanel>
  ## 智能云平台竞对动态分析
  ### 数据反馈
</bannerImagePanel>
```

也可显式 slot（与 Markdown 映射等价）：

```xml
<bannerImagePanel>
  <title>主标题</title>
  <subtitle>副标题</subtitle>
</bannerImagePanel>
```

---

## 5. 列表与表格

### 5.1 `<commonStyleListItemRow>` 叠层双块行卡

**用途：** 网格平铺，icon 色块与文字块上下叠层错位。

| slot | 必填 | 说明 |
|------|------|------|
| `icon` | 否 | 图标 |
| `title` | **是** | 标题 |
| `content` | 否 | 描述内容 |

**示例（4 卡网格，与 Slab 演示 loop 效果等价）：**

```xml
<layout:row flexWrap="wrap">
  <commonStyleListItemRow>
    <icon>1</icon>
    <title>AWS</title>
    <content>美国、亚洲、亚太</content>
  </commonStyleListItemRow>
  <commonStyleListItemRow>
    <icon>1</icon>
    <title>AWS</title>
    <content>美国、亚洲、亚太</content>
  </commonStyleListItemRow>
  <commonStyleListItemRow>
    <icon>1</icon>
    <title>AWS</title>
    <content>美国、亚洲、亚太</content>
  </commonStyleListItemRow>
  <commonStyleListItemRow>
    <icon>1</icon>
    <title>AWS</title>
    <content>美国、亚洲、亚太</content>
  </commonStyleListItemRow>
</layout:row>
```

---

### 5.2 `<commonStyleList>` + `<card:commonStyleListItem>` 网格列表

**用途：** 容器 + 卡片项，icon 在上、文案在下（`layout:column`）。

```xml
<commonStyleList>
  <card:commonStyleListItem>
    <icon>[icon:Travel/flag]</icon>
    <layout:column>
      <title>AWS</title>
      <content>美国、亚洲、亚太</content>
    </layout:column>
  </card:commonStyleListItem>
  <card:commonStyleListItem>
    <icon>[icon:Travel/flag]</icon>
    <layout:column>
      <title>Azure</title>
      <content>全球20+区域</content>
    </layout:column>
  </card:commonStyleListItem>
  <card:commonStyleListItem>
    <icon>[icon:Travel/flag]</icon>
    <layout:column>
      <title>阿里云</title>
      <content>中国大陆主要城市</content>
    </layout:column>
  </card:commonStyleListItem>
</commonStyleList>
```

**列表项内部 slot：** `icon` `title` `content`（`description` 可选）。

---

### 5.3 `<commonStyleServiceList>` 行列表（带分隔线）

**用途：** 24×24 icon + 标题 | 中间文案，行 hover 高亮。

| slot | 必填 | 可重复 | 说明 |
|------|------|--------|------|
| `icon` | 否 | 否 | 24×24 图标 |
| `title` | **是** | 否 | 标题 |
| `content` | 否 | 否 | 中间文案 |
| `description` | 否 | 否 | 与 content 同区域 |

**布局模式：** 每条 `<commonStyleServiceList>` 为一行；多条静态重复即可。

**示例：**

```xml
<commonStyleServiceList>
  <icon>1</icon>
  <title>AWS</title>
  <content>美国、亚洲、亚太</content>
</commonStyleServiceList>
<commonStyleServiceList>
  <icon>1</icon>
  <title>Azure</title>
  <content>全球20+区域</content>
</commonStyleServiceList>
<commonStyleServiceList>
  <icon>1</icon>
  <title>阿里云</title>
  <content>中国大陆主要城市</content>
</commonStyleServiceList>
<commonStyleServiceList>
  <icon>1</icon>
  <title>私有云</title>
  <content>定制化部署</content>
</commonStyleServiceList>
```

---

### 5.4 `<commonStyleServiceListDesc>` 行列表 + 描述列

与 5.3 类似，但 title + desc 垂直排列，常用 `layout:column` 包裹：

| slot | 必填 | 说明 |
|------|------|------|
| `icon` | 否 | 图标 |
| `title` | **是** | 标题 |
| `desc` | 否 | 描述（位于 title 下方） |

```xml
<commonStyleServiceListDesc>
  <icon>1</icon>
  <layout:column>
    <title>AWS</title>
    <desc>美国、亚洲、亚太</desc>
  </layout:column>
</commonStyleServiceListDesc>
<commonStyleServiceListDesc>
  <icon>1</icon>
  <layout:column>
    <title>Azure</title>
    <desc>全球20+区域</desc>
  </layout:column>
</commonStyleServiceListDesc>
<commonStyleServiceListDesc>
  <icon>1</icon>
  <layout:column>
    <title>阿里云</title>
    <desc>中国大陆主要城市</desc>
  </layout:column>
</commonStyleServiceListDesc>
```

---

### 5.5 `<commonStyleServiceListCompact>` 紧凑堆叠卡

**用途：** 数据 ≤ 3 条时的紧凑展示；层叠卡片效果。

| slot | 必填 | 可重复 | 说明 |
|------|------|--------|------|
| `icon` | 否 | 否 | 48×48 大图标 |
| `title` | **是** | 否 | 标题 |
| `desc` | 否 | 否 | 描述 |
| `link` | 否 | 否 | 右侧操作链接 |
| `item` | 否 | **是** | 堆叠模式行（≤3）；静态写法下直接重复整个组件即可 |

**示例（3 条堆叠，与 Slab compact loop 效果等价）：**

```xml
<layout:row flexWrap="wrap">
  <commonStyleServiceListCompact>
    <icon>1</icon>
    <layout:column>
      <title>AWS</title>
      <desc>美国、亚洲、亚太</desc>
    </layout:column>
  </commonStyleServiceListCompact>
  <commonStyleServiceListCompact>
    <icon>1</icon>
    <layout:column>
      <title>Azure</title>
      <desc>全球20+区域</desc>
    </layout:column>
  </commonStyleServiceListCompact>
  <commonStyleServiceListCompact>
    <icon>1</icon>
    <layout:column>
      <title>阿里云</title>
      <desc>中国大陆主要城市</desc>
    </layout:column>
  </commonStyleServiceListCompact>
</layout:row>
```

### 5.6 `[table:commonStyle]` / `<card:regularListTable>` 常规列表表格

**用途：** 淡紫表头、行 hover、首尾圆角的列表型表格。

**写法一（推荐）：**

```markdown
[table:commonStyle]
| DingOS版本号 | 设备数量 | 操作 |
|------|------|------|
| AWS | 美国、亚洲、亚太 | ⟳  ⋮ |
| Azure | 全球20+区域 | ⟳  ⋮ |
| 阿里云 | 中国大陆主要城市 | ⟳  ⋮ |
```

**写法二（卡片包裹）：**

```xml
<card:regularListTable>
  <title>表格标题</title>
  <table>
| 列1 | 列2 |
|-----|-----|
| 值1 | 值2 |
  </table>
</card:regularListTable>
```

| slot | 必填 | 说明 |
|------|------|------|
| `title` | 否 | 表格标题（`##`/`###` 可自动映射） |
| `table` | **是** | Markdown 表格内容 |

---

## 6. 辅助结构标记

| 标记 | 说明 |
|------|------|
| `<layout:root>` | 页面根容器 |
| `<layout:column>` | 纵向堆叠（最常用） |
| `<layout:row>` | 横向排列；可加 `flexWrap="wrap"` |
| `<layout:column>` | 嵌套在列表项内做垂直文案排列 |
| `<loop data="数据源">` | 可选：运行时数据循环（见 §2.4） |
| `[table:commonStyle]` | 表格样式声明 |

---

## 7. Card 特点说明、适用场景与视觉分类

在 §3–§5 各组件的 slot 写法之外，本节从**视觉风格**与**内容形态**两个维度归纳选型原则，便于生成 PSUIP 时保持页面观感一致。

### 7.1 视觉风格分类

按渲染后的配色、背景与视觉权重，顶层组件可划分为五类。**同一页面建议最多同时使用 2～3 类**，并明确 1 个「主视觉锚点」，避免强色块、毛玻璃、彩卡、红标签混用导致割裂。

| 风格类 | 代表组件 | 典型视觉 | 视觉权重 | 品牌色运用 |
|--------|----------|----------|----------|------------|
| **A. 强色主视觉** | `heroCard` `layeredActionCard` `bannerImagePanel` | 渐变/大图/紫色实底，白字或高对比 | 高 | 饱和品牌色，适合全页 0～2 处 |
| **B. 发光强调** | `summaryCard` | 蓝紫外发光 + 半透毛玻璃白底 | 中高 | 渐变按钮；偏「通知/结果」感 |
| **C. 品牌浅底聚焦** | `confirmableCard` | 浅蓝 `#f3f3fd` 底，可选飞机装饰 | 中 | 品牌蓝标题 + 粉紫渐变底按钮 |
| **D. 白底阅读** | `textCard` `textCenterCard` `titleCenterCard` | `surfacecontainer.white100` 白卡片 | 低～中 | 标题渐变紫或纯黑，正文灰 |
| **E. 中性列表/标签** | `commonStyleServiceList*` `commonStyleList*` `label` `labelLink` `multiActionCard` | 透明或浅灰行底，分隔线/hover | 低 | 图标/标题品牌紫；`label` 默认红底需注意 |

**两类特殊结构（跨风格）：**

| 结构类 | 代表组件 | 说明 |
|--------|----------|------|
| **图文并列** | `pairedImageTextCard` | 白底内容区 + 4:3 图，双子项 grid；必须有图 |
| **多操作面板** | `multiActionCard` | 浅灰卡片 + 品牌蓝实心/描边按钮 grid |

#### 7.1.1 同页配色节奏建议

```
推荐骨架：
  A 类 ×1（首屏 heroCard 或唯一 banner）
    → D 类章节头（titleCenterCard）+ 正文（textCard / E 类列表）
    → B 或 C 类 ×0～1（收尾强调，如 summaryCard / confirmableCard）
```

| 避免组合 | 原因 |
|----------|------|
| 多个 `bannerImagePanel` 连续排列 | 同图重复，章节边界过重 |
| `heroCard` + 多张 `summaryCard` + `Compact` 堆叠彩卡 | 三处以上「第二视觉中心」 |
| 大量 `label`/`labelLink` 与蓝紫主色页面混排 | 标签默认红底（`red.9`），易跳色 |
| 长文案放入 `summaryCard` 的 `title` | `title` 单行省略，会被截断 |
| 长选项文案放入 `multiActionCard` 按钮 | 3 列 grid 挤压长英文 |

---

### 7.2 各 Card 特点与适用场景

以下仅列 **Card 类**（§1.1）；与卡片常配合的 `bannerImagePanel`、`label`、`commonStyle*` 在 §7.3 简述。

#### `heroCard` — 首屏主视觉卡

| 维度 | 说明 |
|------|------|
| **特点** | 全页视觉锚点；无封面时为蓝→紫→深灰渐变 + 白字；有 `cover_image` 时全铺图 + 浮层内容 |
| **关键 slot** | `title`（必填）、`subtitle`、`metrics`（可重复）、`cta_primary`/`cta_secondary`（链接） |
| **适合** | 专题/活动/产品开篇；**短标题 + 一段概述**；可选时间、地点、范围等短指标 |
| **不适合** | 普通章节正文；多条 bullet；无「开篇」语义的段落 |
| **视觉类** | A 强色主视觉 |
| **注意** | 长文放 `subtitle` 而非 `title`；封面模式下长段落可读性取决于图片 |

#### `summaryCard` — 摘要/结果卡

| 维度 | 说明 |
|------|------|
| **特点** | 毛玻璃白底 + 蓝紫发光阴影；7 种布局按 slot 组合自动切换（默认/带图标/横向预览/上图/背景图等） |
| **关键 slot** | `title`（必填，**短**）、`text`、`icon`、`commit`/`commitWide`、`preview`/`topImage`/`backgroundImage` |
| **适合** | 任务完成提示、进度摘要、**短标题 + 1～2 段说明**、单条行动入口 |
| **不适合** | 长标题（CSS `nowrap` + 省略号）；多条并列列表；纯操作无摘要 |
| **视觉类** | B 发光强调 |
| **注意** | 全页宜 ≤1 张，避免与 `heroCard` 抢焦点 |

#### `textCard` — 左对齐文字卡

| 维度 | 说明 |
|------|------|
| **特点** | 白底阅读卡；无 `text_subtitle` 时 `text_title` 为品牌→紫色渐变；有 `text_subtitle` 时进入 full 模式（浅紫大标题 + 灰副标题 + 正文） |
| **关键 slot** | `text_title`（必填）、`text_subtitle`、`text_text`、`cta`（链接按钮） |
| **适合** | 说明段、例句辨析、政策解读；**关键词标题 + 较长正文** |
| **不适合** | 居中问句/金句；多按钮操作；纯章节大字 |
| **视觉类** | D 白底阅读 |
| **注意** | 长文一律放 `text_text`；同一阅读流内可多张纵向堆叠，观感统一 |

#### `textCenterCard` — 居中文字卡

| 维度 | 说明 |
|------|------|
| **特点** | 与 `textCard` 同白底家族，全文居中；`text_title` 黑色，`text_subtitle` 浅紫装饰 |
| **关键 slot** | `text_title`（必填）、`text_subtitle`、`text_text` |
| **适合** | 自测题干、居中引言、宣言式短句 |
| **不适合** | 大段左对齐长文；多操作 |
| **视觉类** | D 白底阅读 |
| **注意** | 全页居中块宜少（1 处），否则破坏阅读节奏 |

#### `titleCenterCard` — 居中章节标题卡

| 维度 | 说明 |
|------|------|
| **特点** | 白底；`text_subtitle` 为超大浅紫背景水印字（absolute），`text_title` 黑色叠于其上 |
| **关键 slot** | `text_title`（必填）、`text_subtitle`（可选） |
| **适合** | **纯章节分隔**；大标题仪式感（配英文水印副标题） |
| **不适合** | 承载正文；单独使用且无后续内容组件 |
| **视觉类** | D 白底阅读（轻量分隔） |
| **注意** | 无 `text_subtitle` 时仅为普通居中标题，作章节头时需下方紧跟内容卡 |

#### `confirmableCard` — 可确认/品牌内容卡

| 维度 | 说明 |
|------|------|
| **特点** | 浅蓝底 `brand.0`；`tag` 与 `visual` 二选一（有 tag 则隐藏默认飞机图）；`minHeight` 约 320px |
| **关键 slot** | `tag`/`visual`、`title`、`body`、`cornerIcon`/`cornerIconAction`、`primaryAction` |
| **适合** | **单条**需停留的内容：推荐、待确认、品牌展示、一条关联知识补充 |
| **不适合** | 3 条以上同类并列（过高）；纯列表扫读 |
| **视觉类** | C 品牌浅底聚焦 |
| **注意** | 少而精；连续多张时改用 `commonStyleServiceListDesc` |

#### `pairedImageTextCard` — 双子图文卡

| 维度 | 说明 |
|------|------|
| **特点** | 外层 `title` + `content` + 2 列 grid；每子项 `image`（4:3）+ `title` + `body` |
| **关键 slot** | `label`（可选）、`primaryItem`、`secondaryItem`（**必须成对**） |
| **适合** | 同一主题下**恰好 2 个**图文并列（企业/团队、产品/服务） |
| **不适合** | 1 条或 3 条及以上；无图纯文字对比 |
| **视觉类** | 图文并列（白底 + 图片） |
| **注意** | 缺任一子项会导致布局不完整 |

#### `multiActionCard` — 多按钮操作卡

| 维度 | 说明 |
|------|------|
| **特点** | 浅灰底 `black.4`；说明区 + 分隔线 + 按钮区；按钮 **3 列 grid**；`primaryAction` 实心蓝，`secondaryAction` 描边蓝 |
| **关键 slot** | `description`（必填）、`primaryAction`（必填）、`secondaryAction`（可重复）、`label`/`title`/`actionLabel` |
| **适合** | 一段说明 + **多个短文案**操作（应聘渠道、下载方式） |
| **不适合** | 仅 1 个按钮；按钮为长句/长英文选项 |
| **视觉类** | E 中性列表/标签（灰底操作面板） |
| **注意** | `label` slot 为紫色文字非胶囊，与顶层 `<label>` 红胶囊不同 |

#### `layeredActionCard` — 层叠行动卡

| 维度 | 说明 |
|------|------|
| **特点** | 紫色主背景 + 底部半透明白面板；`icon`/`badge` 二选一；`title` + 可选 `titleAccent` 双行标题 |
| **关键 slot** | `title`、`description`（必填）、`primaryAction`（必填）、`secondaryAction`（可选） |
| **适合** | 强行动号召：订阅、开启功能、加入计划；**必须有主操作** |
| **不适合** | 纯阅读；3 个以上并列按钮 |
| **视觉类** | A 强色主视觉 |
| **注意** | 无 `primaryAction` 不应使用；全页 ≤1 张为宜 |

---

### 7.3 非 Card 顶层组件（常配合使用）

| 组件 | 视觉类 | 特点 | 适合 | 注意 |
|------|--------|------|------|------|
| `bannerImagePanel` | A | 固定横幅图 + 白字 `##`/`###` | 全页 **0～1** 处章节强分隔 | 不宜每节一张 |
| `label` | E | 红底圆角胶囊（默认 `red.9`） | 短关键词标签云 | 与蓝紫主色页易跳色 |
| `labelLink` | E | 红底胶囊 + 右箭头，可点击 | 短引导语（「点击查看 →」） | 同 `label` 配色 |
| `commonStyleServiceListDesc` | E | 行列表：24px 品牌色 icon + 标题/描述列 | 多条要点、关联、选项；长文可换行 | 与 `textCard` 搭配成「章节头 + 列表正文」 |
| `commonStyleServiceList` | E | 行列表：icon+标题 \| 中间说明，hover 高亮 | 需左右扫读的并列行 | 与 `ListDesc` 择一，不宜混用 |
| `commonStyleServiceListCompact` | E（accent） | ≤3 条层叠彩卡（紫/灰/浅蓝） | **恰好 3 条**核心要点 | 全页 ≤1 组，避免与 hero 抢色 |
| `commonStyleListItemRow` | E | 叠层双块网格卡 | 功能/服务平铺网格 | 多条时用 `layout:row flexWrap` |

---

### 7.4 按内容形态选型

| 内容形态 | 首选 | 备选 |
|----------|------|------|
| 页面/专题开篇 | `heroCard` | `bannerImagePanel`（仅一处） |
| 章节大字标题 | `titleCenterCard` | `bannerImagePanel` |
| 左对齐段落、例句 | `textCard` | `summaryCard`（短摘要） |
| 居中问句、引用 | `textCenterCard` | — |
| 单条重点 + 确认/查看 | `confirmableCard` | `summaryCard` |
| 恰好 2 个图文模块 | `pairedImageTextCard` | — |
| 说明 + 多个短按钮 | `multiActionCard` | `layeredActionCard`（1～2 按钮） |
| 强号召 + 1～2 按钮 | `layeredActionCard` | — |
| ≤3 条核心要点（强调） | `commonStyleServiceListCompact` | `commonStyleServiceListDesc` |
| 多条并列、快速扫读 | `commonStyleServiceListDesc` | `commonStyleServiceList` |
| 短关键词 | `label` | `ListDesc` 单行 |
| 结构化表格 | `[table:commonStyle]` | — |

---

### 7.5 组件选型速查

| 内容结构 | 推荐组件 |
|----------|----------|
| 短摘要 + 单个/宽按钮 | `summaryCard` |
| 两个并列图文模块 | `pairedImageTextCard` |
| 说明 + 多个操作按钮 | `multiActionCard` |
| 紫色背景 + 层叠行动面板 | `layeredActionCard` |
| 品牌/确认/操作语义内容 | `confirmableCard` |
| 首屏主视觉 + 指标 + CTA | `heroCard` |
| 居中叠层大标题 | `titleCenterCard` |
| 纯文字 + 可选 CTA | `textCard` / `textCenterCard` |
| 小标签 | `label` / `labelLink` |
| 横幅标题区 | `bannerImagePanel` |
| 功能/服务网格或列表 | `commonStyle*` 系列 |
| 结构化数据表格 | `[table:commonStyle]` |

---

## 8. 参考文件

| 文件 | 内容 |
|------|------|
| `slab-comp.txt` | Slab 组件 PSUIP 示例与 UI 描述 |
| `src/app/eight-element-analyzer/page.js` | 分析器 Slab 页签 Demo |
| `PSUIP代码生成提示词.md` | AI 生成 PSUIP 的规则与示例 |
| `src/app/utils/eightElement/styles/component/` | 各组件 slot、布局模式及 `example` 默认数据 |
| `src/app/utils/eightElement/sampleData.js` | loop / commonStyle 等全局示例数据 |
| `src/app/utils/eightElement/renderEightElementHtml.js` | 渲染时合并 `data` / `example` / `sampleData` |

# Slab 新组件说明

本文档基于同目录下的 [slab.md](file:///c:/songql/songql2/MY_test_lab/topic_clustering/rl/env_online_data/rl/rl_core(env2)/slab_card/slab.md) 与仓库内 `docs/README_slab_components.md` 整理，描述 Slab 页签组件体系；额外保留 `contentDisplayCard`（媒体卡系列，非 Slab 页签原生组件）。不包含任何旧组件映射关系。

## 总体说明

- 当前组件体系以 `XML-like 标签` 为主，少数组件使用 `Markdown 标题` 或 `Markdown 表格` 作为内容承载形式。
- 同一组件中，部分元素为 `必选`，部分元素为 `可选`，还有一些元素支持 `重复出现`。
- 一些组件带有明显的 `容器子结构`，例如 `primaryItem`、`secondaryItem`、`card:commonStyleListItem`、`layout:row`、`layout:column`。
- 动作类元素通常带交互属性：`primaryAction` / `secondaryAction` / `cornerIconAction` / `labelLink` 使用 `nativeEvent="click"` + `data="..."`；`cta` / `cta_primary` / `cta_secondary` 使用 `href`（可带 `target`）。
- 图片类元素通常带 `src`，部分还支持 `alt`。
- `commonStyle*` 多条目时，**默认静态重复多个组件块**；`<loop>` + `key` 仅用于运行时数据驱动场景。

## 组件清单总览

| 组件 | 主要用途 | 结构特点 |
|---|---|---|
| `summaryCard` | 摘要卡片 | `title` 核心；可选摘要/按钮/图标/预览/顶部图/背景图/`command` |
| `pairedImageTextCard` | 双图文对照卡片 | 卡片头部 + 固定 `primaryItem` + `secondaryItem` |
| `multiActionCard` | 多操作入口卡片 | `description` + 1 个主按钮 + 可选多个次按钮 |
| `layeredActionCard` | 分层行动卡片 | 图标或徽标 + 标题 + 描述 + 操作按钮 |
| `confirmableCard` | 确认型卡片 | 左上/右上角标区 + 可选标题/正文/主按钮 |
| `heroCard` | Hero 首屏卡片 | 大标题区域 + 可重复度量/命令 + 可选封面和 CTA |
| `contentDisplayCard` | 内容展示卡（扩展保留） | 图片 + 标题/副标题 + 可重复标签 + 评分/地点/价格 + CTA |
| `titleCenterCard` | 居中标题卡片 | 居中主副标题 |
| `label` | 单独标签 | 纯文本标签（静态） |
| `labelLink` | 可点击标签 | 标签式链接（带右箭头）；示例页挂在 `## label` 小节下 |
| `bannerImagePanel` | 横幅图文面板 | Markdown 标题，或显式 `title` / `subtitle` |
| `textCard` | 左对齐文本卡片 | 标题 + 可选副标题/正文/按钮 |
| `textCenterCard` | 居中文本卡片 | 居中标题 + 可选副标题/正文 |
| `commonStyleListItemRow` | 网格项行组件 | 单项；多条时可用 `layout:row` 包裹静态重复 |
| `commonStyleList` | 列表容器 | 内部嵌 `card:commonStyleListItem` |
| `commonStyleServiceList` | 服务列表项 | 行列表；仅 `title` 必填 |
| `commonStyleServiceListDesc` | 带描述服务项 | 图标 + 标题 + 描述（`layout:column`） |
| `commonStyleServiceListCompact` | 紧凑服务项 | 紧凑版图标 + 标题 + 描述 |
| `[table:commonStyle]` | 表格样式块 | 样式声明 + Markdown 表格（非独立 XML 组件名） |

## 组件详细说明

### 1. `summaryCard`

用途：用于展示摘要信息、简短说明和查看过程入口。根据 slot 组合自动切换布局。

支持元素：

| 元素 | 必选 | 可重复 | 说明 |
|---|---|---|---|
| `title` | 是 | 否 | 主标题；可带属性 `title`（tooltip）、`key` |
| `text` | 否 | 否 | 摘要正文，可带 `key` |
| `commit` | 否 | 否 | 右上角小胶囊按钮（与 `commitWide` 二选一） |
| `commitWide` | 否 | 否 | 底部通栏宽按钮（与 `commit` 二选一） |
| `icon` | 否 | 否 | 标题左侧小图标 |
| `preview` | 否 | 否 | 右侧预览图，带 `src` |
| `topImage` | 否 | 否 | 顶部图片，带 `src` |
| `backgroundImage` | 否 | 否 | 全卡背景图，带 `src` |
| `command` | 否 | 是 | 代码行（背景图模式可用） |

结构说明：

- `commit` 与 `commitWide` 互斥。
- `topImage` 与 `backgroundImage` 都属于强视觉元素，通常二选一更稳妥。
- `icon` 可与 `preview`、`topImage` 同时出现。

### 2. `pairedImageTextCard`

用途：用于展示两个并列图文单元，适合“主项 + 次项”对照表达。必须同时提供两个子项，不可只用其一。

支持元素：

| 元素 | 必选 | 可重复 | 说明 |
|---|---|---|---|
| `label` | 否 | 否 | 卡片标签 |
| `title` | 是 | 否 | 卡片主标题 |
| `content` | 是 | 否 | 卡片头部摘要 |
| `primaryItem` | 是 | 否 | 主图文单元容器 |
| `secondaryItem` | 是 | 否 | 次图文单元容器 |

子容器支持元素：

| 容器 | 子元素 | 必选 | 说明 |
|---|---|---|---|
| `primaryItem` | `image` | 是 | 带 `src`、`alt` |
| `primaryItem` | `title` | 是 | 子项标题 |
| `primaryItem` | `body` | 是 | 子项正文 |
| `secondaryItem` | `image` | 是 | 带 `src`、`alt` |
| `secondaryItem` | `title` | 是 | 子项标题 |
| `secondaryItem` | `body` | 是 | 子项正文 |

结构说明：

- 顶层 `title` 与子项里的 `title` 语义不同，需区分“卡片标题”和“子项标题”。
- 该组件天然包含两块结构化内容，适合建模为固定槽位组件。

### 3. `multiActionCard`

用途：用于提供一个主题说明和多个可执行动作。

支持元素：

| 元素 | 必选 | 可重复 | 说明 |
|---|---|---|---|
| `label` | 否 | 否 | 顶部紫色分组标题 |
| `title` | 否 | 否 | 可选主标题；可与 `label` 并存，也可两者都没有 |
| `description` | 是 | 否 | 描述正文 |
| `actionLabel` | 否 | 否 | 按钮组小标题 |
| `primaryAction` | 是 | 否 | 主操作，带 `nativeEvent`、`data` |
| `secondaryAction` | 否 | 是 | 次操作，可出现多个 |

结构说明：

- 核心是 `description` + `primaryAction`。
- `secondaryAction` 支持多次出现。
- 头部 `label` / `title` 均可选，不强制二选一。

### 4. `layeredActionCard`

用途：用于层次分明的行动号召场景。

支持元素：

| 元素 | 必选 | 可重复 | 说明 |
|---|---|---|---|
| `icon` | 否 | 否 | 图标（与 `badge` 二选一） |
| `badge` | 否 | 否 | 徽标/标签（与 `icon` 二选一） |
| `title` | 是 | 否 | 主标题 |
| `titleAccent` | 否 | 否 | 强调标题（配合 `title` 双行） |
| `description` | 是 | 否 | 描述文本 |
| `primaryAction` | 是 | 否 | 主按钮，带 `nativeEvent`、`data` |
| `secondaryAction` | 否 | 否 | 次按钮，带 `nativeEvent`、`data` |

结构说明：

- `icon` 与 `badge` 位于头部，通常不需要同时出现。
- `titleAccent` 是对 `title` 的增强信息，不建议独立存在。
- 至少需要一个 `primaryAction`。

### 5. `confirmableCard`

用途：用于确认、查看详情、推荐提醒等场景。

支持元素：

| 元素 | 必选 | 可重复 | 说明 |
|---|---|---|---|
| `visual` | 否 | 否 | 左上图片，带 `src`、`alt`（与 `tag` 二选一） |
| `tag` | 否 | 否 | 左上标签（与 `visual` 二选一） |
| `cornerIcon` | 否 | 否 | 右上静态角标 |
| `cornerIconAction` | 否 | 否 | 右上可点击角标，带 `nativeEvent`、`data` |
| `title` | 否 | 否 | 主标题 |
| `body` | 否 | 否 | 正文描述 |
| `primaryAction` | 否 | 否 | 底部主按钮，带 `nativeEvent`、`data` |

结构说明：

- 左上元素通常是 `visual` 或 `tag`；都没有时展示默认品牌装饰。
- 右上元素通常是 `cornerIcon` 或 `cornerIconAction`。
- `title` / `body` / `primaryAction` 均为可选；生成时建议至少保留标题或正文/按钮之一，以形成完整信息或行动闭环。

### 6. `heroCard`

用途：用于首屏重点展示、活动引导、主题介绍。

支持元素：

| 元素 | 必选 | 可重复 | 说明 |
|---|---|---|---|
| `cover_image` | 否 | 否 | 封面图，带 `src`（命名为下划线，不可写成 `coverImage`） |
| `badge` | 否 | 否 | 徽标/标签 |
| `title` | 是 | 否 | 主标题 |
| `subtitle` | 否 | 否 | 副标题 |
| `metrics` | 否 | 是 | 度量信息，可多条 |
| `command` | 否 | 是 | 命令行，可多条 |
| `cta_primary` | 否 | 否 | 主 CTA，带 `href`、`target` |
| `cta_secondary` | 否 | 否 | 次 CTA，带 `href`、`target` |

结构说明：

- `metrics` 和 `command` 都支持多次出现。
- 有些示例没有 CTA，说明 `heroCard` 可用于纯展示型场景。
- `command` 代表代码/命令内容，和普通文本要区分。

### 7. `contentDisplayCard`（扩展保留）

用途：用于内容/商品/影视等实体展示，强调「封面图 + 标题信息 + 元数据 + 行动按钮」。  
说明：该组件属于媒体卡系列，**不是** Slab 页签原生清单项；本文按业务需要额外保留。

支持元素：

| 元素 | 必选 | 可重复 | 说明 |
|---|---|---|---|
| `image` | 否 | 否 | 封面/内容图，带 `src`、`alt` |
| `title` | 是 | 否 | 主标题 |
| `subtitle` | 否 | 否 | 副标题或补充说明 |
| `tags` | 否 | 是 | 标签/短短语，可多条 |
| `rating` | 否 | 否 | 评分信息 |
| `location` | 否 | 否 | 地点/地址 |
| `price` | 否 | 否 | 价格 |
| `cta` | 否 | 否 | 行动按钮，带 `href`、`target` |
| `command` | 否 | 是 | 命令行/代码内容，可多条 |

结构说明：

- 核心槽位是 `title`；`image`、`cta`、`price` 为常见增强项。
- `tags` 与 `command` 支持重复出现。
- 适合餐厅、商品、影视推荐、书单等「单实体展示」场景；与 `heroCard` 相比更偏内容详情而非首屏大导流。

### 8. `titleCenterCard`

用途：用于纯标题型过渡区块。

支持元素：

| 元素 | 必选 | 可重复 | 说明 |
|---|---|---|---|
| `text_subtitle` | 否 | 否 | 副标题（超大浅紫背景字） |
| `text_title` | 是 | 否 | 主标题（前景叠在上方） |

结构说明：

- 结构非常简单，适合做章节切换、标题页。

### 9. `label`

用途：展示单个静态标签。

支持元素：

| 元素 | 必选 | 可重复 | 说明 |
|---|---|---|---|
| 文本内容 | 是 | 否 | 标签文本 |

### 10. `labelLink`

用途：展示单个可点击标签（右侧带箭头）。Slab 示例页中挂在 `## label` 小节下，与 `label` 并排展示。

支持元素：

| 元素 | 必选 | 可重复 | 说明 |
|---|---|---|---|
| 文本内容 | 是 | 否 | 标签文本 |
| `nativeEvent` | 是（交互时） | 否 | 点击事件，通常为 `click` |
| `data` | 是（交互时） | 否 | 事件数据 |

结构说明：

- `label` 和 `labelLink` 可视为同类组件的静态版与交互版。
- 有 `nativeEvent` 时必须配套 `data`。

### 11. `bannerImagePanel`

用途：横幅/封面型文本区域。

支持内容：

| 内容类型 | 必选 | 说明 |
|---|---|---|
| Markdown 二级标题 `##` | 否 | 主文案 |
| Markdown 三级标题 `###` | 否 | 辅助文案 |
| `title` | 否 | 显式主标题 slot（与 `##` 等价） |
| `subtitle` | 否 | 显式副标题 slot（与 `###` 等价） |

结构说明：

- 常见写法是容器内直接放 Markdown 标题；也支持显式 `<title>` / `<subtitle>`。
- 解析时应把它当成“容器 + Markdown heading / 等价 slot”的混合组件。

### 12. `textCard`

用途：左对齐文本说明卡片。

支持元素：

| 元素 | 必选 | 可重复 | 说明 |
|---|---|---|---|
| `text_title` | 是 | 否 | 标题 |
| `text_subtitle` | 否 | 否 | 副标题 |
| `text_text` | 否 | 否 | 正文 |
| `cta` | 否 | 否 | 按钮，带 `href`、`target` |

### 13. `textCenterCard`

用途：居中文本说明卡片。

支持元素：

| 元素 | 必选 | 可重复 | 说明 |
|---|---|---|---|
| `text_subtitle` | 否 | 否 | 副标题 |
| `text_title` | 是 | 否 | 标题 |
| `text_text` | 否 | 否 | 正文 |

结构说明：

- 与 `textCard` 的主要区别在于布局风格偏居中，且不支持 `cta`。

### 14. `commonStyleListItemRow`

用途：网格化列表中的单个条目。

推荐写法：

| 写法 | 说明 |
|---|---|
| 静态重复 | 默认推荐：在 `layout:row flexWrap="wrap"` 内重复多个 `commonStyleListItemRow` |
| `loop` | 可选：条目数量运行时才知道时使用 `<loop data="...">` |

组件支持元素：

| 元素 | 必选 | 可重复 | 说明 |
|---|---|---|---|
| `icon` | 否 | 否 | 图标，可带 `key` |
| `title` | 是 | 否 | 标题，可带 `key` |
| `content` | 否 | 否 | 内容，可带 `key` |

### 15. `commonStyleList`

用途：列表容器组件。

外层/内部结构：

| 容器 | 说明 |
|---|---|
| `commonStyleList` | 列表容器 |
| `card:commonStyleListItem` | 单个卡片项（固定子组件，非独立顶层） |
| `layout:column` | 单项内部文案布局 |

单项支持元素：

| 元素 | 必选 | 可重复 | 说明 |
|---|---|---|---|
| `icon` | 否 | 否 | 图标 |
| `title` | 是 | 否 | 标题 |
| `content` | 否 | 否 | 内容 |
| `description` | 否 | 否 | 可选补充描述 |

结构说明：

- 核心是 `commonStyleList` 容器 + `card:commonStyleListItem` 子项。
- `card:commonStyleListItem` 视为该容器的固定子组件，不单独计入顶层组件清单。

### 16. `commonStyleServiceList`

用途：服务行列表项（带分隔线/hover）。

推荐写法：多条时直接静态重复多个 `commonStyleServiceList`；也可用 `layout:row` / `loop` 做网格或数据驱动。

组件支持元素：

| 元素 | 必选 | 可重复 | 说明 |
|---|---|---|---|
| `icon` | 否 | 否 | 图标 |
| `title` | 是 | 否 | 标题 |
| `content` | 否 | 否 | 中间文案 |
| `description` | 否 | 否 | 与 content 同区域的补充描述 |

### 17. `commonStyleServiceListDesc`

用途：带描述信息的服务项（title + desc 垂直排列）。

推荐写法：静态重复多个组件；文本区常用 `layout:column` 包裹 `title` / `desc`。

组件支持元素：

| 元素 | 必选 | 可重复 | 说明 |
|---|---|---|---|
| `icon` | 否 | 否 | 图标 |
| `title` | 是 | 否 | 标题 |
| `desc` | 否 | 否 | 描述（位于 title 下方） |

### 18. `commonStyleServiceListCompact`

用途：紧凑版服务项（适合少量条目堆叠展示）。

推荐写法：在 `layout:row flexWrap="wrap"` 内静态重复多个组件；也可用 `loop`。

组件支持元素：

| 元素 | 必选 | 可重复 | 说明 |
|---|---|---|---|
| `icon` | 否 | 否 | 图标 |
| `title` | 是 | 否 | 标题 |
| `desc` | 否 | 否 | 描述 |
| `link` | 否 | 否 | 右侧操作链接 |

### 19. `[table:commonStyle]`

用途：统一样式表格。这是**表格样式声明**，不是名为 `tableCommonStyle` 的 XML 组件。

支持内容：

| 内容类型 | 必选 | 说明 |
|---|---|---|
| `[table:commonStyle]` | 是 | 表格样式声明 |
| Markdown 表头 | 是 | 第一行表头 |
| Markdown 分隔行 | 是 | 第二行分隔 |
| Markdown 数据行 | 是 | 一行或多行数据 |

可选卡片包裹写法：

| 元素 | 必选 | 说明 |
|---|---|---|
| `card:regularListTable` | 否 | 表格卡片容器 |
| `title` | 否 | 表格标题 |
| `table` | 是（包裹写法下） | Markdown 表格内容 |

结构说明：

- 应按表格样式块独立处理，并保留 `commonStyle` 样式信息。

## 共性元素整理

### 文本类元素

| 元素 | 常见组件 |
|---|---|
| `title` | `summaryCard`、`pairedImageTextCard`、`multiActionCard`、`layeredActionCard`、`confirmableCard`、`heroCard`、`contentDisplayCard`、`commonStyle*` |
| `subtitle` | `heroCard`、`contentDisplayCard`、`bannerImagePanel` |
| `text` | `summaryCard` |
| `content` | `pairedImageTextCard`、`commonStyleListItemRow`、`commonStyleServiceList`、`commonStyleList` |
| `description` | `multiActionCard`、`layeredActionCard`、`commonStyleServiceList`、`commonStyleList` |
| `body` | `pairedImageTextCard`、`confirmableCard` |
| `metrics` | `heroCard` |
| `label` / `badge` / `tag` | 多种标签型组件 |
| `tags` | `contentDisplayCard`（可重复） |
| `rating` / `location` / `price` | `contentDisplayCard` |
| `text_title` / `text_subtitle` / `text_text` | `titleCenterCard`、`textCard`、`textCenterCard` |
| `desc` | `commonStyleServiceListDesc`、`commonStyleServiceListCompact` |

### 图片与视觉类元素

| 元素 | 常见组件 |
|---|---|
| `image` | `pairedImageTextCard`、`contentDisplayCard` |
| `preview` | `summaryCard` |
| `topImage` | `summaryCard` |
| `backgroundImage` | `summaryCard` |
| `visual` | `confirmableCard` |
| `cover_image` | `heroCard` |
| `icon` | 多种组件 |
| `cornerIcon` | `confirmableCard` |

### 动作类元素

| 元素 | 常见组件 |
|---|---|
| `commit` | `summaryCard` |
| `commitWide` | `summaryCard` |
| `primaryAction` | `multiActionCard`、`layeredActionCard`、`confirmableCard` |
| `secondaryAction` | `multiActionCard`、`layeredActionCard` |
| `cornerIconAction` | `confirmableCard` |
| `cta` | `textCard`、`contentDisplayCard` |
| `cta_primary` / `cta_secondary` | `heroCard` |
| `labelLink` | 独立交互标签 |
| `link` | `commonStyleServiceListCompact` |

### 特殊结构类元素

| 元素/容器 | 说明 |
|---|---|
| `primaryItem` / `secondaryItem` | 成对图文容器 |
| `layout:row` / `layout:column` | 布局容器（非业务组件） |
| `loop` | 可选循环渲染容器（数据驱动） |
| `card:commonStyleListItem` | `commonStyleList` 的列表子项 |
| `[table:commonStyle]` | 表格样式声明 |
| `command` | 命令行/代码内容（`summaryCard` / `heroCard` / `contentDisplayCard`） |

## 建模建议

- 新模型应优先把 `组件名` 作为一等信息处理，而不是只看内部元素。
- 对于 `pairedImageTextCard`、`commonStyleList` 这类带子容器的组件，建议显式建模为“组件 -> 子块 -> 元素”三级结构。
- 对于 `multiActionCard`、`heroCard`、`contentDisplayCard` 这类支持重复动作或重复度量/标签的组件，需要支持 `重复槽位`。
- 对于 `bannerImagePanel` 和 `[table:commonStyle]`，要允许“组件内部不是纯 XML 标签，而是 Markdown 内容”的混合表达。
- 对于 `summaryCard`、`confirmableCard`、`layeredActionCard` 这类强样式组件，可额外维护“视觉元素互斥关系”，帮助后续生成或校验。
- `contentDisplayCard` 若纳入同一模型，建议单独标记为扩展组件，避免与纯 Slab 页签清单混淆。

## 当前可直接提炼的组件约束

- `summaryCard`：`title` 为核心，`text`/按钮/视觉元素/`command` 按样式变体组合；`commit` 与 `commitWide` 互斥。
- `pairedImageTextCard`：固定为 `头部信息 + 两个 item`（各含 `image`/`title`/`body`）。
- `multiActionCard`：固定为 `description + primaryAction + 若干 secondaryAction`。
- `layeredActionCard`：固定为 `头部标识 + 标题层 + description + primaryAction`。
- `confirmableCard`：角标区互斥组合 + 可选 `title`/`body`/`primaryAction`。
- `heroCard`：固定为 `title + 可重复 metrics/command + 可选 CTA/封面`。
- `contentDisplayCard`（扩展）：固定为 `可选封面 + title + 元数据区(tags/rating/location/price) + 可选 cta/command`。
- `titleCenterCard`、`label`、`labelLink`：属于轻量组件。
- `commonStyle*` 系列：更偏列表/网格项模板；默认静态重复，`loop` 可选。
- `[table:commonStyle]`：应按表格样式块独立处理。

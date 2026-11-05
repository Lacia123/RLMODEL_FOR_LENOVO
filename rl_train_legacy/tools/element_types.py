"""
元素类型配置（``markdown_parser`` 一次解析的产出约定）。

说明
----
- 实现在 ``markdown_parser.markdown_to_elements()``：语法解析与派生规则同一次完成。
- 本文件是类型名、字段规格与派生规则说明的单一事实来源；无独立 ``normalize`` 模块。
- ``StandardElementType`` / ``STANDARD_*`` 为兼容旧命名，与解析产出类型一致。

用法::

    from rl_train_legacy.tools.element_types import (
        ElementType,
        PARSE_ELEMENT_SPECS,
        DERIVATION_RULES,
    )
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Final, Literal, TypeAlias

# ---------------------------------------------------------------------------
# 层级枚举（兼容旧代码；当前仅 PARSE 实际使用）
# ---------------------------------------------------------------------------


class ElementLayer(str, Enum):
    PARSE = "parse"
    STANDARD = "standard"


# ---------------------------------------------------------------------------
# 解析产出类型常量（markdown_parser 直接产出）
# ---------------------------------------------------------------------------


class ElementType:
    """元素 ``type`` 字段取值（解析器直接产出）。"""

    H1: Final = "h1"
    H2: Final = "h2"
    H3: Final = "h3"
    H4: Final = "h4"
    H5: Final = "h5"
    H6: Final = "h6"

    PARAGRAPH: Final = "paragraph"
    FOCUS_PARAGRAPH: Final = "focus_paragraph"
    LONG_P: Final = "long_p"
    QUOTE: Final = "quote"
    CODE: Final = "code"
    MATH: Final = "math"
    ICON: Final = "icon"

    UL: Final = "ul"
    OL: Final = "ol"

    IMAGE: Final = "image"
    IMAGE_GROUP: Final = "image_group"
    FILM: Final = "film"
    BUTTON: Final = "button"

    TABLE: Final = "table"
    CHART: Final = "chart"
    TOPOLOGY: Final = "topology"

    HR: Final = "hr"

    # 已废弃：不再由解析器产出（原 http 链接现归为 button）
    LINK: Final = "link"


HEADING_TYPES: Final = frozenset(
    {ElementType.H1, ElementType.H2, ElementType.H3, ElementType.H4, ElementType.H5, ElementType.H6}
)

# 由段落规则派生（仍在解析阶段产出，非二次 normalize）
DERIVED_PARSE_TYPES: Final = frozenset(
    {ElementType.FOCUS_PARAGRAPH, ElementType.LONG_P, ElementType.IMAGE_GROUP}
)

PARSE_ELEMENT_TYPES: Final = frozenset(
    {
        *HEADING_TYPES,
        ElementType.PARAGRAPH,
        ElementType.FOCUS_PARAGRAPH,
        ElementType.LONG_P,
        ElementType.QUOTE,
        ElementType.CODE,
        ElementType.MATH,
        ElementType.ICON,
        ElementType.UL,
        ElementType.OL,
        ElementType.IMAGE,
        ElementType.IMAGE_GROUP,
        ElementType.FILM,
        ElementType.BUTTON,
        ElementType.TABLE,
        ElementType.CHART,
        ElementType.TOPOLOGY,
        ElementType.HR,
    }
)

SKIPPED_PARSE_TYPES: Final = frozenset({ElementType.HR})

HeadingType: TypeAlias = Literal["h1", "h2", "h3", "h4", "h5", "h6"]
ParseElementType: TypeAlias = Literal[
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "paragraph",
    "focus_paragraph",
    "long_p",
    "quote",
    "code",
    "math",
    "icon",
    "ul",
    "ol",
    "image",
    "image_group",
    "film",
    "button",
    "table",
    "chart",
    "topology",
    "hr",
]


# ---------------------------------------------------------------------------
# 兼容旧命名：Standard* ≡ 解析产出类型
# ---------------------------------------------------------------------------


class StandardElementType:
    """与 ``ElementType`` 同义，保留旧导入路径。"""

    H1: Final = "h1"
    H2: Final = "h2"
    H3: Final = "h3"
    H4: Final = "h4"
    H5: Final = "h5"
    H6: Final = "h6"
    PARAGRAPH: Final = "paragraph"
    FOCUS_PARAGRAPH: Final = "focus_paragraph"
    LONG_P: Final = "long_p"
    QUOTE: Final = "quote"
    CODE: Final = "code"
    MATH: Final = "math"
    ICON: Final = "icon"
    UL: Final = "ul"
    OL: Final = "ol"
    IMAGE: Final = "image"
    IMAGE_GROUP: Final = "image_group"
    FILM: Final = "film"
    BUTTON: Final = "button"
    TABLE: Final = "table"
    CHART: Final = "chart"
    TOPOLOGY: Final = "topology"
    LINK: Final = "link"  # 废弃，兼容旧数据


DERIVED_STANDARD_TYPES: Final = DERIVED_PARSE_TYPES

PASSTHROUGH_STANDARD_TYPES: Final = frozenset(PARSE_ELEMENT_TYPES - {ElementType.HR} - DERIVED_PARSE_TYPES)

STANDARD_ELEMENT_TYPES: Final = frozenset(PARSE_ELEMENT_TYPES - {ElementType.HR})

StandardElementTypeName: TypeAlias = Literal[
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "paragraph",
    "focus_paragraph",
    "long_p",
    "quote",
    "code",
    "math",
    "icon",
    "ul",
    "ol",
    "image",
    "image_group",
    "film",
    "button",
    "table",
    "chart",
    "topology",
]

# 兼容旧命名
DERIVED_ELEMENT_TYPES: Final = DERIVED_STANDARD_TYPES


# ---------------------------------------------------------------------------
# 类型规格
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ElementTypeSpec:
    """单个元素类型的字段约定与识别说明。"""

    layer: ElementLayer
    type_name: str
    description: str
    pattern: str
    fields: tuple[str, ...]
    content_source: str = ""
    """``content`` 字段的取值来源说明。"""


@dataclass(frozen=True, slots=True)
class DerivationRule:
    """解析阶段派生规则说明（由 ``markdown_parser`` 实现，非独立模块）。"""

    rule_id: str
    source_type: str
    target_type: str
    condition: str
    description: str
    priority: int = 0
    """同 source_type 下优先级越高越先匹配。"""


# --- 解析产出规格 ---

PARSE_ELEMENT_SPECS: Final[tuple[ElementTypeSpec, ...]] = (
    ElementTypeSpec(ElementLayer.PARSE, "h1", "一级标题", "# 标题", ("id", "type", "text", "content")),
    ElementTypeSpec(ElementLayer.PARSE, "h2", "二级标题", "## 标题", ("id", "type", "text", "content")),
    ElementTypeSpec(ElementLayer.PARSE, "h3", "三级标题", "### 标题", ("id", "type", "text", "content")),
    ElementTypeSpec(ElementLayer.PARSE, "h4", "四级标题", "#### 标题", ("id", "type", "text", "content")),
    ElementTypeSpec(ElementLayer.PARSE, "h5", "五级标题", "##### 标题", ("id", "type", "text", "content")),
    ElementTypeSpec(ElementLayer.PARSE, "h6", "六级标题", "###### 标题", ("id", "type", "text", "content")),
    ElementTypeSpec(
        ElementLayer.PARSE,
        "paragraph",
        "普通段落；多行合并后按行拆成多个元素",
        "连续非块级语法行",
        ("id", "type", "text", "content"),
        content_source="text",
    ),
    ElementTypeSpec(
        ElementLayer.PARSE,
        "focus_paragraph",
        "重点段落",
        "整段匹配 **...**（无换行）",
        ("id", "type", "text", "content"),
        content_source="text",
    ),
    ElementTypeSpec(
        ElementLayer.PARSE,
        "long_p",
        "长段落",
        "去空白后字符数 > 120",
        ("id", "type", "text", "content"),
        content_source="text",
    ),
    ElementTypeSpec(ElementLayer.PARSE, "quote", "引用块", "> 引用内容", ("id", "type", "text", "content")),
    ElementTypeSpec(ElementLayer.PARSE, "code", "围栏代码块", "```lang\\n...\\n```", ("id", "type", "language", "content")),
    ElementTypeSpec(ElementLayer.PARSE, "math", "块级数学公式", "$$\\n...\\n$$", ("id", "type", "content")),
    ElementTypeSpec(ElementLayer.PARSE, "ul", "无序列表", "- 项 / * 项", ("id", "type", "items", "list_type")),
    ElementTypeSpec(ElementLayer.PARSE, "ol", "有序列表", "1. 项", ("id", "type", "items", "list_type")),
    ElementTypeSpec(
        ElementLayer.PARSE,
        "image",
        "图片（普通图片或可点击链式图片）",
        "![alt](http...) / [![alt](任意src)](任意href) / 单行 <img src=\"http...\">",
        ("id", "type", "alt", "src", "href", "content"),
        content_source="alt:{alt}, src:{src}[, href:{href}]",
    ),
    ElementTypeSpec(
        ElementLayer.PARSE,
        "image_group",
        "连续图片组（≥2 张相邻图片，中间可有空行）",
        "连续 ![ ](http...) / 链式图 / <img>，中间仅空行",
        ("id", "type", "images", "content"),
        content_source="各子图 content 换行拼接；images=[{alt,src,href?}, ...]",
    ),
    ElementTypeSpec(
        ElementLayer.PARSE,
        "film",
        "钉钉内部文档跳转（目标以 ding: 开头）",
        "[文件名](ding://navigate-internal?...)",
        ("id", "type", "label", "href", "content"),
        content_source="label:{label}, href:{href}",
    ),
    ElementTypeSpec(
        ElementLayer.PARSE,
        "button",
        "按钮（任意 [文字](目标)，目标非 ding:）",
        "[文字](https://... 或其它非 ding 目标) / 纯 URL 行",
        ("id", "type", "label", "href", "content"),
        content_source="label:{label}, href:{href}",
    ),
    ElementTypeSpec(ElementLayer.PARSE, "table", "Markdown 表格", "| a | b |", ("id", "type", "headers", "rows", "content")),
    ElementTypeSpec(
        ElementLayer.PARSE,
        "chart",
        "图表块",
        "[chart:类型|标题] + 表格",
        ("id", "type", "chart_type", "title", "headers", "rows", "content"),
    ),
    ElementTypeSpec(
        ElementLayer.PARSE,
        "topology",
        "知识图谱块",
        "[Topology|title=标题] + @@@ JSON @@@",
        ("id", "type", "title", "text", "content", "data"),
        content_source="围栏内原始 JSON；data 为解析后对象（失败则为 null）",
    ),
    ElementTypeSpec(ElementLayer.PARSE, "icon", "纯 emoji 短行", "仅 emoji/符号，长度 ≤6", ("id", "type", "text", "content")),
    ElementTypeSpec(ElementLayer.PARSE, "hr", "水平分割线", "--- / ***", ("id", "type")),
)

# 兼容旧命名：STANDARD_ELEMENT_SPECS 与 PARSE 对齐（无单独标准化层）
STANDARD_ELEMENT_SPECS: Final[tuple[ElementTypeSpec, ...]] = tuple(
    ElementTypeSpec(
        ElementLayer.STANDARD,
        s.type_name,
        s.description,
        s.pattern,
        tuple(f for f in s.fields if f != "id"),
        content_source=s.content_source,
    )
    for s in PARSE_ELEMENT_SPECS
    if s.type_name != ElementType.HR
)

# --- 派生规则（由 markdown_parser._paragraph_element / 链接分支实现）---

DERIVATION_RULES: Final[tuple[DerivationRule, ...]] = (
    DerivationRule(
        rule_id="paragraph_to_focus",
        source_type=ElementType.PARAGRAPH,
        target_type=ElementType.FOCUS_PARAGRAPH,
        condition=r"fullmatch(r'\*\*[^*\n]+\*\*', text.strip())",
        description="整段加粗段落 → focus_paragraph",
        priority=30,
    ),
    DerivationRule(
        rule_id="paragraph_to_long_p",
        source_type=ElementType.PARAGRAPH,
        target_type=ElementType.LONG_P,
        condition="len(re.sub(r'\\s+', '', text)) > 120",
        description="超长段落 → long_p",
        priority=20,
    ),
    DerivationRule(
        rule_id="paragraph_to_button",
        source_type=ElementType.PARAGRAPH,
        target_type=ElementType.BUTTON,
        condition=r"fullmatch(r'https?://\S+', text.strip())",
        description="纯 URL 段落 → button",
        priority=10,
    ),
    DerivationRule(
        rule_id="md_link_to_button_or_film",
        source_type="[label](href)",
        target_type=ElementType.FILM,
        condition="href 以 ding: 开头 → film；否则 → button",
        description="[label](href)：ding:→film，其它→button",
        priority=40,
    ),
    DerivationRule(
        rule_id="consecutive_images_to_group",
        source_type=ElementType.IMAGE,
        target_type=ElementType.IMAGE_GROUP,
        condition="连续 ≥2 张图片（中间仅空行）→ image_group",
        description="相邻图片合并为 image_group；单张仍为 image",
        priority=50,
    ),
)

# 长段落阈值（与 DERIVATION_RULES 中 paragraph_to_long_p / markdown_parser 一致）
LONG_PARAGRAPH_MIN_CHARS: Final = 120

# 图标行最大非空白字符数（与 markdown_parser 一致）
ICON_MAX_CHARS: Final = 6


# ---------------------------------------------------------------------------
# 索引与合并视图
# ---------------------------------------------------------------------------

PARSE_ELEMENT_SPEC_BY_NAME: Final[dict[str, ElementTypeSpec]] = {s.type_name: s for s in PARSE_ELEMENT_SPECS}
STANDARD_ELEMENT_SPEC_BY_NAME: Final[dict[str, ElementTypeSpec]] = {s.type_name: s for s in STANDARD_ELEMENT_SPECS}

# 兼容旧命名：仅解析层规格
ELEMENT_TYPE_SPECS: Final[tuple[ElementTypeSpec, ...]] = PARSE_ELEMENT_SPECS
ELEMENT_TYPE_SPEC_BY_NAME: Final[dict[str, ElementTypeSpec]] = PARSE_ELEMENT_SPEC_BY_NAME

DERIVATION_RULES_BY_SOURCE: Final[dict[str, tuple[DerivationRule, ...]]] = {}
for _rule in sorted(DERIVATION_RULES, key=lambda r: r.priority, reverse=True):
    DERIVATION_RULES_BY_SOURCE.setdefault(_rule.source_type, ())
    DERIVATION_RULES_BY_SOURCE[_rule.source_type] += (_rule,)


# ---------------------------------------------------------------------------
# 工具函数
# ---------------------------------------------------------------------------


def is_heading_type(type_name: str) -> bool:
    return type_name in HEADING_TYPES


def is_parse_element_type(type_name: str) -> bool:
    return type_name in PARSE_ELEMENT_TYPES


def is_standard_element_type(type_name: str) -> bool:
    return type_name in STANDARD_ELEMENT_TYPES


def is_derived_standard_type(type_name: str) -> bool:
    return type_name in DERIVED_STANDARD_TYPES


def get_derivation_rules_for(source_type: str) -> tuple[DerivationRule, ...]:
    """返回某源类型的派生规则说明（已按 priority 降序；实现见 markdown_parser）。"""
    return DERIVATION_RULES_BY_SOURCE.get(source_type, ())


def validate_raw_element(el: dict[str, Any]) -> bool:
    """校验元素是否带有受支持的 ``type`` 字段。"""
    return is_parse_element_type(str(el.get("type", "")))


def validate_standard_element(el: dict[str, Any]) -> bool:
    """校验元素是否带有受支持的下游 ``type``（不含 hr）。"""
    return is_standard_element_type(str(el.get("type", "")))

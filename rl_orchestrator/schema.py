"""组件槽位契约（对齐 RL_env / rl_train_legacy）。"""

from __future__ import annotations

from typing import Final

CARD_ACTION_LABELS: Final[dict[str, list[str]]] = {
    "summaryCard": [
        "title",
        "text",
        "commit",
        "commitWide",
        "icon",
        "preview",
        "topImage",
        "backgroundImage",
        "command",
    ],
    "pairedImageTextCard": [
        "label",
        "title",
        "content",
        "primary_image",
        "primary_title",
        "primary_body",
        "secondary_image",
        "secondary_title",
        "secondary_body",
    ],
    "heroCard": [
        "cover_image",
        "badge",
        "title",
        "subtitle",
        "metrics",
        "command",
        "cta_primary",
        "cta_secondary",
    ],
    "textCard": ["text_title", "text_subtitle", "text_text", "cta"],
    "commonStyleServiceListDesc": ["icon", "title", "desc"],
    "[table:commonStyle]": ["title", "table"],
    "showcaseCard": [
        "title",
        "subtitle",
        "text",
        "loading",
        "button",
        "preview",
        "caption",
        "imageTextItem-image",
        "imageTextItem-title",
        "imageTextItem-text",
        "commonListItem-icon",
        "commonListItem-title",
        "commonListItem-text",
        "doubleImageItem-image",
    ],
    "mistakesCard": [
        "title",
        "preview",
        "mistakesCardItem_normal_title",
        "mistakesCardItem_normal_text",
        "mistakesCardItem_normal_caption",
        "mistakesCardItem_warning_title",
        "mistakesCardItem_warning_text",
        "mistakesCardItem_warning_caption",
        "mistakesCardItem_error_title",
        "mistakesCardItem_error_text",
        "mistakesCardItem_error_caption",
    ],
    # preview：人工 dashboard 指标卡常见配图（非必填）
    "targetStatCard": ["subtitle", "title", "text", "caption", "button", "preview"],
    # 对齐人工目录行（无 desc）；与 Desc 变体并存
    "commonStyleServiceList": ["icon", "title"],
    # 空白透传伪卡：单槽承载整块原始 Markdown（可含图/公式）
    "__rawMarkdown__": ["markdown"],
}

_SHOWCASE_PREVIEW_MUTEX = [
    ("preview", name)
    for name in (
        "subtitle",
        "text",
        "loading",
        "button",
        "imageTextItem-image",
        "imageTextItem-title",
        "imageTextItem-text",
        "commonListItem-icon",
        "commonListItem-title",
        "commonListItem-text",
        "doubleImageItem-image",
    )
]

MUTEX_LABEL_PAIRS: Final[dict[str, list[tuple[str, str]]]] = {
    "summaryCard": [("commit", "commitWide"), ("topImage", "backgroundImage")],
    "showcaseCard": _SHOWCASE_PREVIEW_MUTEX,
}

# 建议必填（软/硬由 validate 区分）
REQUIRED_SLOTS: Final[dict[str, list[str]]] = {
    "targetStatCard": ["title", "text"],
    "mistakesCard": ["title"],
    "textCard": ["text_title"],
    "summaryCard": ["title"],
    "showcaseCard": ["title"],
    "[table:commonStyle]": ["table"],
    "commonStyleServiceListDesc": ["title"],
    "commonStyleServiceList": ["title"],
    "pairedImageTextCard": ["title", "primary_image", "secondary_image"],
    "heroCard": ["title"],
    "__rawMarkdown__": ["markdown"],
}

# 单例槽：同名只能出现一次（RL_env 结构只有一个位置；多写会被吞）
SINGLETON_SLOTS: Final[dict[str, frozenset[str]]] = {
    "textCard": frozenset({"text_title", "text_subtitle", "text_text", "cta"}),
    "summaryCard": frozenset({"title", "text", "topImage", "commit", "commitWide", "preview"}),
    "targetStatCard": frozenset({"subtitle", "title", "text", "caption", "button", "preview"}),
    # metrics 可重复（图例多行）；cover/title 等仍单例
    "heroCard": frozenset(
        {"cover_image", "badge", "title", "subtitle", "cta_primary", "cta_secondary"}
    ),
    "commonStyleServiceListDesc": frozenset({"icon", "title", "desc"}),
    "commonStyleServiceList": frozenset({"icon", "title"}),
    "mistakesCard": frozenset({"title", "preview"}),
    "[table:commonStyle]": frozenset({"title", "table"}),
    "__rawMarkdown__": frozenset({"markdown"}),
}

DEFAULT_CARD: Final[str] = "textCard"

# showcase preview 模式下允许出现的槽
SHOWCASE_PREVIEW_ALLOWED: Final[frozenset[str]] = frozenset(
    {"title", "caption", "preview"}
)

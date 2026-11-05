"""Mode 动作空间：模型选择可渲染模式，映射到 card + layout 意图。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from .signals import BlockSignals


@dataclass(frozen=True)
class ModeSpec:
    """单个 mode 的卡片与布局规格。"""

    name: str
    card: str
    layout_mode: str  # default | preview | with_title | fallback
    attach: str = "stack"  # stack | row_peer（拼页时连续 stat 会强制 row）


MODE_TYPES: Final[tuple[str, ...]] = (
    "stat_metric",
    "mistakes_list",
    "showcase_preview",
    "showcase_list",
    "summary_visual",
    "text_note",
    "service_row",
    "table_block",
    "paired_media",
    "hero_block",
    "fallback_column",
    "markdown_passthrough",
)

MODE_SPECS: Final[dict[str, ModeSpec]] = {
    "stat_metric": ModeSpec("stat_metric", "targetStatCard", "default", "row_peer"),
    "mistakes_list": ModeSpec("mistakes_list", "mistakesCard", "with_title"),
    "showcase_preview": ModeSpec("showcase_preview", "showcaseCard", "preview"),
    "showcase_list": ModeSpec("showcase_list", "showcaseCard", "default"),
    "summary_visual": ModeSpec("summary_visual", "summaryCard", "default"),
    "text_note": ModeSpec("text_note", "textCard", "default"),
    "service_row": ModeSpec("service_row", "commonStyleServiceListDesc", "default"),
    "table_block": ModeSpec("table_block", "[table:commonStyle]", "default"),
    "paired_media": ModeSpec("paired_media", "pairedImageTextCard", "default"),
    "hero_block": ModeSpec("hero_block", "heroCard", "default"),
    "fallback_column": ModeSpec("fallback_column", "textCard", "fallback"),
    # 空白透传：不填组件槽，输出块原文直接进父 column（勿用 row，避免 MD 被拆成多 flex 子项）
    "markdown_passthrough": ModeSpec("markdown_passthrough", "__rawMarkdown__", "bare"),
}

ACTION_DIM: Final[int] = len(MODE_TYPES)
MODE_TO_ID: Final[dict[str, int]] = {name: i for i, name in enumerate(MODE_TYPES)}
ID_TO_MODE: Final[dict[int, str]] = {i: name for i, name in enumerate(MODE_TYPES)}

HEAVY_MODES: Final = frozenset(
    {
        "mistakes_list",
        "showcase_preview",
        "showcase_list",
        "summary_visual",
        "paired_media",
        "hero_block",
        "table_block",
        "markdown_passthrough",
    }
)
STAT_MODES: Final = frozenset({"stat_metric"})
ROW_FRIENDLY_MODES: Final = frozenset({"stat_metric"})
# 伪卡：无 Slab 组件槽，仅透传 Markdown
PASSTHROUGH_CARDS: Final = frozenset({"__rawMarkdown__"})
PASSTHROUGH_MODES: Final = frozenset({"markdown_passthrough"})


def mode_to_id(mode: str) -> int:
    """mode 名称 → 动作下标。"""
    try:
        return MODE_TO_ID[mode]
    except KeyError as exc:
        raise KeyError(f"未知 mode: {mode!r}") from exc


def id_to_mode(action_id: int) -> str:
    """动作下标 → mode 名称。"""
    try:
        return ID_TO_MODE[action_id]
    except KeyError as exc:
        raise KeyError(f"非法 action_id={action_id}") from exc


def is_valid_mode(mode: str) -> bool:
    """判断 mode 是否在动作空间内。"""
    return mode in MODE_TO_ID


def get_mode_spec(mode: str) -> ModeSpec:
    """取 mode 对应的卡片 / layout 规格。"""
    return MODE_SPECS[mode]


def action_mask(signals: "BlockSignals") -> list[float]:
    """按块信号屏蔽不可行 mode；1.0=合法，0.0=屏蔽。保证至少 fallback 可用。"""
    mask = [1.0] * ACTION_DIM  # 初始全部可选

    def ban(name: str) -> None:
        """将指定 mode 置为不可选（对应 action logits 会被置 -inf）。"""
        if name in MODE_TO_ID:
            mask[MODE_TO_ID[name]] = 0.0

    # 无 table/chart 元素 → 表格卡无内容可填
    if not signals.can_fill_table:
        ban("table_block")
    # 不像指标块（无数字/有长文/元素过多等）→ 不宜 targetStatCard
    if not signals.can_fill_stat:
        ban("stat_metric")
    # 不像错题块（缺多标题/掌握度/metric 短语等）→ 不宜 mistakesCard
    if not signals.can_fill_mistakes:
        ban("mistakes_list")
    # pairedImageTextCard 需要至少 2 张图
    if signals.n_image < 2:
        ban("paired_media")
    # 完全无图 → 依赖封面的卡片都不可选（hero 允许无图：纯 metrics 图例）
    if not signals.has_preview_image and signals.n_image == 0:
        ban("showcase_preview")   # preview 模式必须有 preview 图槽
        ban("summary_visual")     # summaryCard 需要 topImage/preview
    # 内容偏长 → 窄槽 stat/preview 装不下，易 uncovered
    if signals.content_risk_long:
        ban("stat_metric")          # stat 的 text 槽只能放数字
        ban("showcase_preview")     # preview 只有 title/caption/preview，无正文槽
    # service_row：有列表项 / icon / 图 / 视频 时可填
    n_li = int(signals.type_counts.get("li", 0) or signals.type_counts.get("_li", 0) or 0)
    if signals.n_image == 0 and signals.n_film == 0 and signals.n_icon == 0 and n_li == 0:
        ban("service_row")
    # 空白 Markdown 透传：仅在元素多 / 文本复杂（可含图、公式）时开放，避免短块滥用
    complex_block = (
        signals.content_risk_long
        or signals.n_elements >= 6
        or signals.n_math >= 1
        or (signals.n_image >= 1 and signals.text_len_bucket >= 1 and signals.n_elements >= 4)
    )
    if not complex_block:
        ban("markdown_passthrough")

    # 确保至少一个合法动作
    if sum(mask) < 1.0:
        mask[MODE_TO_ID["fallback_column"]] = 1.0
        mask[MODE_TO_ID["text_note"]] = 1.0
    return mask


def rule_select_mode(signals: "BlockSignals") -> str:
    """高置信规则选 mode（对齐人工 mock：少元素有图→大图卡；数字块→stat；图例→hero）。"""
    n_li = int(signals.type_counts.get("li", 0) or signals.type_counts.get("_li", 0) or 0)
    n_legend = int(signals.type_counts.get("_legend_line", 0) or 0)
    n_md_img = int(signals.type_counts.get("_md_image", 0) or 0)
    has_img = signals.has_preview_image or signals.n_image > 0 or n_md_img > 0

    if signals.can_fill_table:
        return "table_block"
    if signals.can_fill_mistakes:
        return "mistakes_list"
    if signals.can_fill_stat:
        return "stat_metric"

    # 有序目录行：多项 li → showcase 列表（icon 序号 + title）
    if n_li >= 2 and signals.n_heading <= 1 and not signals.has_long_text:
        return "showcase_list"

    # 图例：多行 emoji/符号短标签 → hero metrics（可无封面图）
    if n_legend >= 2 and signals.n_heading <= 1 and not has_img and not signals.has_long_text:
        return "hero_block"

    # 引用块 / 笔记小节：人工倾向原样 MD，不硬拆 text/confirmable
    n_quote = int(signals.type_counts.get("quote", 0) or 0)
    if n_quote >= 1 and signals.n_heading >= 1:
        return "markdown_passthrough"

    # 多标题 + 有图的复合块（笔记+插图+小节）：透传，避免 summary 吃不完
    if has_img and signals.n_heading >= 2 and signals.n_elements >= 5:
        return "markdown_passthrough"

    # 标题 + 可点/单图（少元素）：知识图谱 → showcase_list（imageTextItem）
    if (
        has_img
        and signals.n_heading >= 1
        and signals.n_elements <= 4
        and not signals.content_risk_long
        and signals.text_len_bucket <= 1
        and signals.n_text <= 1
        and n_li == 0
    ):
        if signals.n_elements <= 3 or signals.n_text == 0:
            return "showcase_list"

    # 少元素有图：人工倾向 summary 大图槽（优先于「多段落透传」）
    if (
        has_img
        and signals.n_heading >= 1
        and signals.n_elements <= 6
        and not signals.content_risk_long
        and signals.text_len_bucket <= 1
        and not signals.has_long_text
        and n_li == 0
    ):
        return "summary_visual"

    # 中长笔记块：透传（长文/多段落且无图，或元素很多）
    if (
        signals.n_heading >= 1
        and signals.n_elements >= 4
        and (signals.has_long_text or (signals.n_text >= 3 and not has_img))
        and not signals.can_fill_stat
    ):
        return "markdown_passthrough"

    # 元素过多 / 真长文+公式：空白透传
    if signals.n_math >= 2 or (
        signals.content_risk_long and signals.n_elements >= 6
    ) or (signals.n_elements >= 8 and signals.has_long_text):
        return "markdown_passthrough"

    if signals.n_image >= 2 and signals.n_heading >= 1 and signals.n_elements <= 8:
        return "paired_media"
    if has_img and signals.n_heading >= 1 and signals.n_list + signals.n_film >= 1:
        return "showcase_list"
    if signals.n_icon > 0 and signals.n_heading + signals.n_text >= 1:
        return "service_row"
    if signals.has_long_text or signals.content_risk_long or signals.n_math > 0:
        return "text_note"
    # 页头：标题+副标题+CTA / 仅标题+短说明
    if signals.n_heading >= 1 and signals.n_button >= 1 and signals.n_elements <= 5:
        return "text_note"
    if signals.n_heading >= 1 or signals.n_text >= 1:
        return "text_note"
    return "fallback_column"

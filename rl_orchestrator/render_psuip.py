"""将填槽结果渲染为 PSUIP 片段 / 整页。"""

from __future__ import annotations

import html
from typing import Sequence

from .fill import FillResult, SlotBinding
from .modes import ROW_FRIENDLY_MODES


def _esc(text: str) -> str:
    """XML/HTML 属性转义。"""
    return html.escape(text or "", quote=True)


def _slot_xml(slot: SlotBinding, indent: str = "  ") -> str:
    """把单个 SlotBinding 渲染成 PSUIP 槽位 XML 行。"""
    attrs: list[str] = []
    if slot.src:
        attrs.append(f'src="{_esc(slot.src)}"')
    if slot.href:
        attrs.append(f'href="{_esc(slot.href)}"')
    if slot.alt:
        attrs.append(f'alt="{_esc(slot.alt)}"')
    for k, v in slot.attrs.items():
        attrs.append(f'{k}="{_esc(v)}"')
    attr_s = (" " + " ".join(attrs)) if attrs else ""
    body = slot.text or ""
    # 自闭合：纯媒体槽
    if slot.name in {
        "preview",
        "topImage",
        "backgroundImage",
        "cover_image",
        "primary_image",
        "secondary_image",
        "imageTextItem-image",
        "doubleImageItem-image",
    } and not body:
        return f"{indent}<{slot.name}{attr_s}></{slot.name}>"
    return f"{indent}<{slot.name}{attr_s}>{body}</{slot.name}>"


def _render_mistakes(fill: FillResult) -> str:
    """把拍平的 mistakes 槽合并成 mistakesCardItem 嵌套。"""
    lines = [f"<{fill.card}>"]
    top_title = next((s for s in fill.slots if s.name == "title"), None)
    if top_title:
        lines.append(_slot_xml(top_title))
    preview = next((s for s in fill.slots if s.name == "preview"), None)
    if preview:
        lines.append(_slot_xml(preview))

    by_sev: dict[str, dict[str, SlotBinding]] = {}
    for s in fill.slots:
        if not s.name.startswith("mistakesCardItem_"):
            continue
        parts = s.name.split("_")
        # mistakesCardItem_{sev}_{field}
        if len(parts) < 3:
            continue
        sev, field = parts[1], parts[2]
        by_sev.setdefault(sev, {})[field] = s

    order = ("error", "warning", "normal")
    for sev in order:
        fields = by_sev.get(sev)
        if not fields:
            continue
        lines.append(f'  <mistakesCardItem type="{sev}">')
        for field in ("title", "text", "caption"):
            if field in fields:
                inner = fields[field]
                lines.append(f"    <{field}>{inner.text}</{field}>")
        lines.append("  </mistakesCardItem>")
    lines.append(f"</{fill.card}>")
    return "\n".join(lines)


def _render_showcase_list(fill: FillResult) -> str:
    """合并 Parent-child 为嵌套条目。"""
    lines = [f"<{fill.card}>"]
    simple = []
    items: list[dict[str, SlotBinding]] = []
    cur: dict[str, SlotBinding] | None = None
    cur_parent = ""

    for s in fill.slots:
        if "-" not in s.name:
            simple.append(s)
            continue
        parent, child = s.name.split("-", 1)
        if cur is None or parent != cur_parent or child in cur:
            if cur is not None:
                items.append(cur)
            cur = {}
            cur_parent = parent
        cur[child] = s
    if cur:
        items.append(cur)

    for s in simple:
        lines.append(_slot_xml(s))

    for item in items:
        # 推断 parent
        # 从任一 key 反推困难；用 slot 原名
        parent = "imageTextItem"
        if "icon" in item or ("title" in item and "image" not in item and "src" not in getattr(item.get("title"), "src", "")):
            if "icon" in item or "commonListItem" in str(item):
                parent = "commonListItem"
        # 更好：看第一个 slot 的 name prefix — 重构 items 时保留 parent
        lines.append(f"  <{parent}>")
        for child, slot in item.items():
            lines.append(_slot_xml(SlotBinding(child, text=slot.text, src=slot.src, href=slot.href, alt=slot.alt), indent="    "))
        lines.append(f"  </{parent}>")

    lines.append(f"</{fill.card}>")
    return "\n".join(lines)


def render_fill_snippet(fill: FillResult) -> str:
    """单张卡片填槽结果 → PSUIP 片段（含 mistakes/showcase/table/透传特殊形态）。"""
    # fallback_column 与 text_note 同属 textCard：按槽位出 XML，不再丢成裸 markdown。
    # layout_mode=fallback 仅作编排/奖励标记，不改变卡片渲染形态。

    if fill.card == "__rawMarkdown__":
        # 空白透传：直接输出原始 Markdown（挂在父 layout:column 下，不用 row 包裹）
        body = next((s.text for s in fill.slots if s.name == "markdown"), "").strip()
        return body

    if fill.card == "mistakesCard":
        return _render_mistakes(fill)

    if fill.card == "showcaseCard" and fill.layout_mode != "preview":
        return _render_showcase_nested(fill)

    if fill.card == "[table:commonStyle]":
        lines = ["[table:commonStyle]"]
        for s in fill.slots:
            if s.name == "title":
                lines.append(f"## {s.text}")
            elif s.name == "table":
                lines.append(s.text)
        return "\n\n".join(lines)

    lines = [f"<{fill.card}>"]
    for s in fill.slots:
        lines.append(_slot_xml(s))
    lines.append(f"</{fill.card}>")
    return "\n".join(lines)


def _render_showcase_nested(fill: FillResult) -> str:
    """showcase 默认布局：Parent-child 槽名合并为嵌套条目 XML。"""
    lines = [f"<{fill.card}>"]
    # group by parent occurrence order
    groups: list[tuple[str, list[SlotBinding]]] = []
    current_parent = ""
    current_slots: list[SlotBinding] = []

    def flush() -> None:
        """冲刷当前 parent 组到 groups。"""
        nonlocal current_parent, current_slots
        if current_parent and current_slots:
            groups.append((current_parent, current_slots))
        current_parent = ""
        current_slots = []

    for s in fill.slots:
        if "-" in s.name:
            parent, child = s.name.split("-", 1)
            # 新条目起点：同 parent 下重复 title/image，或重复 icon
            if parent != current_parent:
                flush()
                current_parent = parent
            elif child in {"title", "image"} and any(c.name in {"title", "image"} for c in current_slots):
                flush()
                current_parent = parent
            elif child == "icon" and any(c.name == "icon" for c in current_slots):
                flush()
                current_parent = parent
            current_slots.append(SlotBinding(child, text=s.text, src=s.src, href=s.href, alt=s.alt))
        else:
            flush()
            lines.append(_slot_xml(s))
    flush()

    for parent, children in groups:
        lines.append(f"  <{parent}>")
        for c in children:
            lines.append(_slot_xml(c, indent="    "))
        lines.append(f"  </{parent}>")
    lines.append(f"</{fill.card}>")
    return "\n".join(lines)


def assemble_document(
    fills: Sequence[FillResult],
    modes: Sequence[str] | None = None,
) -> str:
    """整页：root > column；连续 row_peer/stat 包进 layout:row。"""
    modes = list(modes) if modes is not None else [f.mode for f in fills]
    chunks: list[str] = []
    i = 0
    n = len(fills)
    while i < n:
        mode = modes[i] if i < len(modes) else fills[i].mode
        # 连续 row_peer 友好 mode（如连续 stat）包进 layout:row
        if mode in ROW_FRIENDLY_MODES:
            row_fills = [fills[i]]
            j = i + 1
            while j < n and (modes[j] if j < len(modes) else fills[j].mode) in ROW_FRIENDLY_MODES:
                row_fills.append(fills[j])
                j += 1
            if len(row_fills) >= 2:
                inner = "\n".join(render_fill_snippet(f) for f in row_fills)
                chunks.append(f'<layout:row alignItems="stretch">\n{inner}\n</layout:row>')
                i = j
                continue
        chunks.append(render_fill_snippet(fills[i]))
        i += 1

    body = "\n\n".join(chunks)
    return (
        "<layout:root>\n"
        '  <layout:column alignItems="stretch">\n'
        f"{body}\n"
        "  </layout:column>\n"
        "</layout:root>\n"
    )

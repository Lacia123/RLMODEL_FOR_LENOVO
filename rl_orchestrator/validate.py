"""本地可渲染校验：合法槽 / 互斥 / 全覆盖 / 必填。

训练约定：可覆盖元素若有遗留 → hard `uncovered_elements`
（视为 mode/card 选错，而不是填槽「悄悄丢掉」）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .fill import FillResult, SlotBinding
from .schema import (
    CARD_ACTION_LABELS,
    MUTEX_LABEL_PAIRS,
    REQUIRED_SLOTS,
    SHOWCASE_PREVIEW_ALLOWED,
    SINGLETON_SLOTS,
)

# 正文槽允许绑定多个元素（笔记全覆盖）；其它槽仍一槽一元素
_BODY_MULTI_SOURCE_SLOTS = frozenset({"text_text", "text", "markdown"})
# metrics 允许同名多条（图例）
_REPEATABLE_SLOTS = frozenset({"metrics"})

_SKIP_TYPES = frozenset({"hr", "separator", "blank", "whitespace"})
_IMAGE_TYPES = frozenset({"image", "img", "image_group"})
_ACTION_TYPES = frozenset({"button", "link", "a", "film"})


@dataclass
class ValidateReport:
    """本地校验报告：硬错误 / 软警告 / 未覆盖下标 / 覆盖率。"""

    ok: bool
    hard_errors: list[str] = field(default_factory=list)
    soft_warnings: list[str] = field(default_factory=list)
    slot_names: list[str] = field(default_factory=list)
    uncovered: list[int] = field(default_factory=list)
    coverage: float = 1.0


def coverable_indices(elements: list[dict[str, Any]]) -> list[int]:
    """需要被填槽消耗的元素下标（空行/hr 除外）。"""
    out: list[int] = []
    for i, el in enumerate(elements):
        t = str(el.get("type", "") or "")
        if t in _SKIP_TYPES:
            continue
        if t in _IMAGE_TYPES:
            if t == "image_group":
                imgs = el.get("images") or []
                if any(isinstance(im, dict) and str(im.get("src") or "").strip() for im in imgs):
                    out.append(i)
            elif str(el.get("src") or "").strip():
                out.append(i)
            continue
        if t == "table":
            out.append(i)
            continue
        if t == "icon":
            out.append(i)
            continue
        text = str(el.get("text") or el.get("content") or el.get("label") or el.get("alt") or "").strip()
        href = str(el.get("href") or "").strip()
        if t in _ACTION_TYPES and (text or href):
            out.append(i)
            continue
        if text:
            out.append(i)
    return out


def validate_card_fill(
    card: str,
    slots: list[SlotBinding] | list[str],
    *,
    layout_mode: str = "default",
    elements: list[dict[str, Any]] | None = None,
    missing_required: list[str] | None = None,
    used_element_indices: list[int] | None = None,
) -> ValidateReport:
    """对填槽结果做静态校验（不调用 RL_env）。"""
    if slots and isinstance(slots[0], SlotBinding):
        names = [s.name for s in slots]  # type: ignore[union-attr]
    else:
        names = [str(s) for s in slots]

    hard: list[str] = []
    soft: list[str] = []
    allowed = set(CARD_ACTION_LABELS.get(card, []))

    if card not in CARD_ACTION_LABELS and card != "textCard":
        hard.append(f"unknown_card:{card}")

    for name in names:
        if allowed and name not in allowed:
            hard.append(f"illegal_slot:{name}")

    # 单例槽重复：PSUIP 里多写也只渲染一个，等于假覆盖
    singleton = SINGLETON_SLOTS.get(card, frozenset())
    if singleton:
        counts: dict[str, int] = {}
        for name in names:
            if name in singleton:
                counts[name] = counts.get(name, 0) + 1
        for name, n in counts.items():
            if n > 1:
                hard.append(f"duplicate_singleton:{name}x{n}")

    used_names = set(names)
    for a, b in MUTEX_LABEL_PAIRS.get(card, []):
        if a in used_names and b in used_names:
            hard.append(f"mutex:{a}<->{b}")

    if card == "showcaseCard" and layout_mode == "preview":
        if "preview" not in used_names:
            hard.append("preview_mode_missing_preview")
        for name in used_names:
            if name not in SHOWCASE_PREVIEW_ALLOWED:
                hard.append(f"preview_mode_forbidden:{name}")

    if card == "showcaseCard" and layout_mode != "preview" and "preview" in used_names:
        mid = used_names - SHOWCASE_PREVIEW_ALLOWED
        if mid:
            hard.append("preview_with_middle_content")

    for req in REQUIRED_SLOTS.get(card, []):
        if req == "mistakesCardItem":
            if not any(n.startswith("mistakesCardItem_") for n in names):
                hard.append("missing:mistakesCardItem")
        elif req not in used_names:
            if req in {"table", "text", "markdown"} or card == "targetStatCard":
                hard.append(f"missing:{req}")
            else:
                soft.append(f"missing:{req}")

    for m in missing_required or []:
        key = f"missing:{m}"
        if key not in hard and key not in soft:
            if m in {
                "table",
                "text",
                "preview",
                "mistakesCardItem",
                "primary_image",
                "secondary_image",
                "markdown",
            }:
                hard.append(key)
            else:
                soft.append(key)

    # 一元素不得跨槽；正文槽允许多源
    claimed: set[int] = set()
    if slots and isinstance(slots[0], SlotBinding):
        owner: dict[int, str] = {}
        for s in slots:  # type: ignore[assignment]
            srcs = list(getattr(s, "sources", []) or [])
            if len(srcs) > 1 and s.name not in _BODY_MULTI_SOURCE_SLOTS:
                hard.append(f"slot_multi_source:{s.name}->{srcs}")
            for idx in srcs:
                if idx in owner:
                    hard.append(f"element_reuse:{idx}->{owner[idx]},{s.name}")
                else:
                    owner[idx] = s.name
                claimed.add(idx)

    if used_element_indices is not None:
        claimed |= set(used_element_indices)

    if not names and card not in {"textCard"}:
        hard.append("empty_slots")

    uncovered: list[int] = []
    coverage = 1.0
    if elements is not None:
        need = coverable_indices(elements)
        uncovered = [i for i in need if i not in claimed]
        coverage = 1.0 if not need else (len(need) - len(uncovered)) / len(need)
        if uncovered:
            # 训练硬信号：有遗留 = 这张 card 吃不下这块内容
            hard.append(f"uncovered_elements:{uncovered}")

        n_img = sum(1 for e in elements if str(e.get("type", "")) in _IMAGE_TYPES)
        has_img_slot = any(
            n in used_names
            or n.endswith("-image")
            or n
            in {
                "preview",
                "topImage",
                "backgroundImage",
                "cover_image",
                "primary_image",
                "secondary_image",
            }
            for n in names
        )
        if n_img > 0 and not has_img_slot and card in {"targetStatCard", "mistakesCard", "textCard"}:
            soft.append("card_cannot_hold_images")

    return ValidateReport(
        ok=len(hard) == 0,
        hard_errors=hard,
        soft_warnings=soft,
        slot_names=names,
        uncovered=uncovered,
        coverage=float(coverage),
    )


def validate_fill_result(fill: FillResult, elements: list[dict[str, Any]] | None = None) -> ValidateReport:
    """对 FillResult 做本地可渲染校验的便捷入口。"""
    return validate_card_fill(
        fill.card,
        fill.slots,
        layout_mode=fill.layout_mode,
        elements=elements,
        missing_required=fill.missing_required,
        used_element_indices=fill.used_element_indices,
    )

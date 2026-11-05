"""根据动作决策组装 PSUIP。"""

from __future__ import annotations

from dataclasses import dataclass
import html
import re

from .schemas import SampleSpec, SourceSection


def _esc(value: str) -> str:
    return html.escape(str(value or ""), quote=True)


def _slug(text: str) -> str:
    compact = re.sub(r"[^\w\u4e00-\u9fff]+", "_", text.strip().lower()).strip("_")
    return compact or "action"


def _indent(lines: list[str], level: int = 1) -> list[str]:
    prefix = "  " * level
    return [f"{prefix}{line}" if line else "" for line in lines]


def _text_tag(tag: str, text: str, **attrs: str) -> str:
    attr_text = "".join(
        f' {name}="{_esc(value)}"'
        for name, value in attrs.items()
        if str(value or "").strip()
    )
    return f"<{tag}{attr_text}>{_esc(text)}</{tag}>"


def _image_tag(tag: str, image: dict[str, str], **attrs: str) -> str:
    merged_attrs = {"src": image.get("src", ""), "href": image.get("href", ""), **attrs}
    attr_text = "".join(
        f' {name}="{_esc(value)}"'
        for name, value in merged_attrs.items()
        if str(value or "").strip()
    )
    return f"<{tag}{attr_text}></{tag}>"


def _element_text(element: dict) -> str:
    for key in ("text", "label", "title", "subtitle", "content"):
        value = str(element.get(key, "") or "").strip()
        if value:
            return value
    return ""


@dataclass(slots=True)
class SectionAssets:
    titles: list[str]
    texts: list[str]
    images: list[dict[str, str]]
    actions: list[dict[str, str]]
    icons: list[str]
    metrics: list[str]


def build_section_assets(section: SourceSection) -> SectionAssets:
    titles: list[str] = []
    texts: list[str] = []
    images: list[dict[str, str]] = []
    actions: list[dict[str, str]] = []
    icons: list[str] = []
    metrics: list[str] = []

    for element in section.elements:
        etype = str(element.get("type", "") or "")
        if etype.startswith("h"):
            titles.append(_element_text(element))
        elif etype in {"paragraph", "focus_paragraph", "long_p", "quote", "code", "math"}:
            texts.append(_element_text(element))
        elif etype == "image":
            images.append(
                {
                    "src": str(element.get("src", "") or ""),
                    "alt": str(element.get("alt", "") or ""),
                    "href": str(element.get("href", "") or ""),
                }
            )
        elif etype in {"button", "film"}:
            actions.append(
                {
                    "label": str(element.get("label", "") or ""),
                    "href": str(element.get("href", "") or ""),
                    "type": etype,
                }
            )
        elif etype == "icon":
            icons.append(_element_text(element))
        else:
            text = _element_text(element)
            if text:
                metrics.append(text)

    return SectionAssets(
        titles=titles,
        texts=texts,
        images=images,
        actions=actions,
        icons=icons,
        metrics=metrics,
    )


def _pick_title(assets: SectionAssets, fallback: str) -> str:
    return assets.titles[0] if assets.titles else fallback


def _pick_image(assets: SectionAssets) -> dict[str, str]:
    if assets.images:
        return assets.images[0]
    return {"src": "https://example.com/assets/placeholder.png", "alt": "", "href": ""}


def _pick_second_image(assets: SectionAssets) -> dict[str, str]:
    if len(assets.images) >= 2:
        return assets.images[1]
    return _pick_image(assets)


def _pick_action(assets: SectionAssets, default_label: str) -> dict[str, str]:
    if assets.actions:
        return assets.actions[0]
    return {"label": default_label, "href": f"https://example.com/action/{_slug(default_label)}", "type": "button"}


def _action_summary(assets: SectionAssets) -> str:
    labels = [item["label"].strip() for item in assets.actions if item["label"].strip()]
    return " · ".join(labels)


def _pick_metric_text(assets: SectionAssets, default_text: str) -> str:
    if assets.metrics:
        return assets.metrics[0]
    if assets.texts:
        return assets.texts[0]
    return default_text


def _text_card_lines(assets: SectionAssets, mode: str, fill: str, title: str, metric_text: str, action_summary: str) -> list[str]:
    subtitle = assets.texts[0] if assets.texts else metric_text
    body = " ".join(assets.texts[1:]).strip() if len(assets.texts) >= 2 else ""
    subtitle_text = subtitle or metric_text
    body_text = body or action_summary or metric_text

    if fill == "textCard:course_header":
        subtitle_text = " · ".join(assets.texts[:2]).strip() or subtitle_text
        body_text = action_summary or body_text
    elif fill == "textCard:page_header" and action_summary:
        body_text = action_summary

    lines = ["<textCard>", f"  <text_title>{_esc(title)}</text_title>"]
    if mode == "textCard:title_subtitle_text":
        lines.append(f"  <text_subtitle>{_esc(subtitle_text)}</text_subtitle>")
        lines.append(f"  <text_text>{_esc(body_text)}</text_text>")
    elif mode == "textCard:title_subtitle":
        lines.append(f"  <text_subtitle>{_esc(subtitle_text)}</text_subtitle>")
    elif mode == "textCard:title_text":
        lines.append(f"  <text_text>{_esc(body_text)}</text_text>")
    elif mode != "textCard:title_only":
        raise KeyError(f"未支持的 textCard mode: {mode}")

    if fill == "textCard:course_header" and mode != "textCard:title_subtitle_text":
        lines.append(f"  <text_subtitle>{_esc(subtitle_text)}</text_subtitle>")
        lines.append(f"  <text_text>{_esc(body_text)}</text_text>")
    lines.append("</textCard>")
    return lines


def _summary_card_lines(assets: SectionAssets, mode: str, fill: str, title: str, metric_text: str, image: dict[str, str], icon: str) -> list[str]:
    body_text = " ".join(assets.texts[1:]).strip() or (assets.texts[0] if assets.texts else metric_text)
    lines = ["<summaryCard>"]
    if mode.startswith("summaryCard:with_background_image"):
        lines.append(f"  {_image_tag('backgroundImage', image)}")
    elif mode == "summaryCard:with_preview":
        lines.append(f"  {_image_tag('preview', image)}")
    elif mode.startswith("summaryCard:with_top_image"):
        lines.append(f"  {_image_tag('topImage', image)}")
    elif mode == "summaryCard:with_icon":
        lines.append(f"  <icon>{_esc(icon)}</icon>")
    lines.append(f'  <title title="{_esc(title)}">{_esc(title)}</title>')
    if fill == "summaryCard:resource_overview":
        lines.append(f"  <commit>{_esc(metric_text)}</commit>")
    lines.append(f"  <text>{_esc(body_text)}</text>")
    if "wide_button" in mode or fill in {"summaryCard:resource_overview", "summaryCard:media_counter"}:
        commit_text = assets.actions[0]["label"] if assets.actions else metric_text
        commit_href = assets.actions[0]["href"] if assets.actions else ""
        lines.append(f"  {_text_tag('commit', commit_text, href=commit_href)}")
    lines.append("</summaryCard>")
    return lines


def _content_display_card_lines(assets: SectionAssets, mode: str, fill: str, title: str, metric_text: str, image: dict[str, str]) -> list[str]:
    subtitle = assets.texts[0] if assets.texts else image.get("alt", "") or metric_text
    extra_texts = [text for text in assets.texts[1:] if text.strip()]
    tags_text = " ".join(extra_texts).strip() or metric_text
    location_text = extra_texts[-1] if len(extra_texts) >= 2 else ""
    if fill == "contentDisplayCard:visual_explainer" and "√x" in title:
        location_text = "x ≥ 0"
    price_text = title.split("：", 1)[0] if "：" in title else title

    lines = ["<contentDisplayCard>", f"  {_image_tag('image', image)}", f"  <title>{_esc(title)}</title>"]
    if subtitle:
        lines.append(f"  <subtitle>{_esc(subtitle)}</subtitle>")
    if mode in {"contentDisplayCard:media_tags_meta", "contentDisplayCard:media_rich_meta"} or fill == "contentDisplayCard:visual_explainer":
        lines.append(f"  <tags>{_esc(tags_text)}</tags>")
    if mode == "contentDisplayCard:media_rich_meta":
        if location_text:
            lines.append(f"  <location>{_esc(location_text)}</location>")
        lines.append(f"  <price>{_esc(price_text)}</price>")
    lines.append("</contentDisplayCard>")
    return lines


def _confirmable_card_lines(assets: SectionAssets, mode: str, title: str, metric_text: str, action: dict[str, str]) -> list[str]:
    body = " ".join(assets.texts).strip() or metric_text
    lines = ["<confirmableCard>"]
    if mode in {"confirmableCard:tag_title_body", "confirmableCard:tag_title_body_action"}:
        lines.append(f"  <tag>{_esc(title)}</tag>")
    lines.append("  <cornerIcon></cornerIcon>")
    lines.append(f"  <title>{_esc(title)}</title>")
    lines.append(f"  <body>{_esc(body)}</body>")
    if mode in {"confirmableCard:tag_title_body_action", "confirmableCard:title_body_action", "confirmableCard:visual_title_body_action"}:
        lines.append(
            f'  {_text_tag("primaryAction", action["label"], nativeEvent="click", data=_slug(action["label"]), href=action["href"])}'
        )
    lines.append("</confirmableCard>")
    return lines


def _paired_card_lines(assets: SectionAssets, mode: str, title: str, metric_text: str, image: dict[str, str], second_image: dict[str, str]) -> list[str]:
    subtitle = assets.texts[0] if assets.texts else metric_text
    body = " ".join(assets.texts[1:]).strip() if len(assets.texts) >= 2 else (subtitle or "扩展说明")
    lines = ["<pairedImageTextCard>"]
    if mode == "pairedImageTextCard:with_label":
        lines.append(f"  <label>{_esc(title)}</label>")
    lines.append(f"  <title>{_esc(title)}</title>")
    lines.append(f"  <content>{_esc(body)}</content>")
    lines.extend(
        [
            "  <primaryItem>",
            f"    {_image_tag('image', image, alt=image['alt'] or title)}",
            f"    <title>{_esc(title)}</title>",
            f"    <body>{_esc(subtitle)}</body>",
            "  </primaryItem>",
            "  <secondaryItem>",
            f"    {_image_tag('image', second_image, alt=second_image['alt'] or title)}",
            f"    <title>{_esc(metric_text)}</title>",
            f"    <body>{_esc(body)}</body>",
            "  </secondaryItem>",
            "</pairedImageTextCard>",
        ]
    )
    return lines


def _service_row_lines(assets: SectionAssets, mode: str, title: str, metric_text: str, action: dict[str, str], icon: str) -> list[str]:
    body = " ".join(assets.texts).strip() or metric_text
    row_title = action["label"] if assets.actions else title
    row_href = action["href"] if assets.actions else ""
    lines = ["<commonStyleServiceListDesc>"]
    if mode == "commonStyleServiceListDesc:icon_title_desc":
        lines.append(f"  <icon>{_esc(icon)}</icon>")
    lines.extend(
        [
            "  <layout:column>",
            f"    {_text_tag('title', row_title, href=row_href)}",
            f"    <desc>{_esc(body)}</desc>",
            "  </layout:column>",
            "</commonStyleServiceListDesc>",
        ]
    )
    return lines


def _hero_card_lines(assets: SectionAssets, mode: str, title: str, metric_text: str, action: dict[str, str], image: dict[str, str]) -> list[str]:
    subtitle = assets.texts[0] if assets.texts else ""
    lines = ["<heroCard>", f"  <title>{_esc(title)}</title>"]
    if subtitle:
        lines.append(f"  <subtitle>{_esc(subtitle)}</subtitle>")
    if mode == "heroCard:with_cover":
        lines.append(f"  {_image_tag('cover_image', image)}")
    if mode == "heroCard:with_metrics":
        lines.append(f"  <metrics>{_esc(metric_text)}</metrics>")
    if mode == "heroCard:with_cta":
        lines.append(
            f'  {_text_tag("cta_primary", action["label"], nativeEvent="click", data=_slug(action["label"]), href=action["href"])}'
        )
    lines.append("</heroCard>")
    return lines


def render_component(section: SourceSection, predicted: dict[str, str]) -> list[str]:
    assets = build_section_assets(section)
    title = _pick_title(assets, fallback=f"Section {section.section_index + 1}")
    image = _pick_image(assets)
    second_image = _pick_second_image(assets)
    action = _pick_action(assets, default_label="查看详情")
    metric_text = _pick_metric_text(assets, default_text=title)
    icon = assets.icons[0] if assets.icons else "•"
    action_summary = _action_summary(assets)

    card = predicted["card"]
    mode = predicted["mode"]
    fill = predicted["fill"]
    renderers = {
        "textCard": lambda: _text_card_lines(assets, mode, fill, title, metric_text, action_summary),
        "summaryCard": lambda: _summary_card_lines(assets, mode, fill, title, metric_text, image, icon),
        "contentDisplayCard": lambda: _content_display_card_lines(assets, mode, fill, title, metric_text, image),
        "confirmableCard": lambda: _confirmable_card_lines(assets, mode, title, metric_text, action),
        "pairedImageTextCard": lambda: _paired_card_lines(assets, mode, title, metric_text, image, second_image),
        "commonStyleServiceListDesc": lambda: _service_row_lines(assets, mode, title, metric_text, action, icon),
        "heroCard": lambda: _hero_card_lines(assets, mode, title, metric_text, action, image),
    }
    if card not in renderers:
        raise KeyError(f"未支持的 card: {card}")
    return renderers[card]()


def render_page_psuip(sample: SampleSpec, page_template: str, decisions: list[dict[str, str]]) -> str:
    slot_to_components: dict[str, list[list[str]]] = {}
    for idx, predicted in enumerate(decisions):
        target = sample.target_nodes[idx]
        section = sample.source_sections[target.source_section_index]
        slot_to_components.setdefault(predicted["place"], []).append(render_component(section, predicted))

    lines: list[str] = ["<layout:root>", "  <layout:column alignItems=\"stretch\">", ""]

    def append_slot(slot: str, level: int = 1) -> None:
        for component_lines in slot_to_components.get(slot, []):
            lines.extend(_indent(component_lines, level))
            lines.append("")

    append_slot("header", 1)

    if page_template == "single_column":
        append_slot("main_stack", 1)
        append_slot("bottom_stack", 1)
    elif page_template == "header_plus_2col":
        lines.extend(["    <layout:row alignItems=\"stretch\">", "      <layout:column>"])
        append_slot("left_col", 4)
        lines.extend(["      </layout:column>", "      <layout:column>"])
        append_slot("right_col", 4)
        lines.extend(["      </layout:column>", "    </layout:row>", ""])
        append_slot("bottom_stack", 1)
    elif page_template == "header_plus_3col":
        lines.append("    <layout:row alignItems=\"stretch\">")
        for slot in ("left_col", "mid_col", "right_col"):
            lines.append("      <layout:column>")
            append_slot(slot, 4)
            lines.append("      </layout:column>")
        lines.extend(["    </layout:row>", ""])
        append_slot("bottom_stack", 1)
    elif page_template == "single_column_with_mid_row":
        lines.append("    <layout:row alignItems=\"stretch\">")
        for slot in ("row_left", "row_right"):
            append_slot(slot, 3)
        lines.extend(["    </layout:row>", ""])
        append_slot("bottom_stack", 1)
    else:
        raise KeyError(f"未支持的页面模板: {page_template}")

    lines.extend(["  </layout:column>", "</layout:root>"])
    return "\n".join(lines).replace("\n\n\n", "\n\n").strip() + "\n"

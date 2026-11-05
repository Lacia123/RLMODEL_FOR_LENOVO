"""轻量 PSUIP 解析与页面规划提取。"""

from __future__ import annotations

from dataclasses import dataclass, field
import re

from .spec import is_layout_tag

_INLINE_TAG_RE = re.compile(r"^<([A-Za-z0-9:_\-\[\]]+)([^>]*)>(.*?)</\1>$")
_OPEN_TAG_RE = re.compile(r"^<([A-Za-z0-9:_\-\[\]]+)([^>]*)>$")
_CLOSE_TAG_RE = re.compile(r"^</([A-Za-z0-9:_\-\[\]]+)>$")
_ATTR_RE = re.compile(r'([A-Za-z0-9:_-]+)="([^"]*)"')


@dataclass(slots=True)
class PsuipNode:
    tag: str
    attrs: dict[str, str] = field(default_factory=dict)
    text: str = ""
    children: list["PsuipNode"] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class ParsedComponent:
    component_index: int
    place: str
    card: str
    slot_names: tuple[str, ...]
    text_bundle: str


@dataclass(frozen=True, slots=True)
class ParsedPagePlan:
    page_template: str
    components: tuple[ParsedComponent, ...]


def _parse_attrs(attr_text: str) -> dict[str, str]:
    return {key: value for key, value in _ATTR_RE.findall(attr_text or "")}


def parse_psuip_text(psuip_text: str) -> PsuipNode:
    """将简单 PSUIP 文本解析为树结构。

    当前解析器覆盖本项目样例中使用的结构：
    - `<tag ...>content</tag>`
    - `<tag ...>`
    - `</tag>`
    - 多行嵌套
    """

    root = PsuipNode(tag="__root__")
    stack: list[PsuipNode] = [root]

    for raw_line in psuip_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        inline_match = _INLINE_TAG_RE.match(line)
        if inline_match:
            tag = inline_match.group(1)
            attrs = _parse_attrs(inline_match.group(2))
            text = inline_match.group(3).strip()
            stack[-1].children.append(PsuipNode(tag=tag, attrs=attrs, text=text))
            continue

        close_match = _CLOSE_TAG_RE.match(line)
        if close_match:
            closing = close_match.group(1)
            if len(stack) == 1 or stack[-1].tag != closing:
                raise ValueError(f"PSUIP 结构不合法，关闭标签不匹配: {line}")
            stack.pop()
            continue

        open_match = _OPEN_TAG_RE.match(line)
        if open_match:
            tag = open_match.group(1)
            attrs = _parse_attrs(open_match.group(2))
            node = PsuipNode(tag=tag, attrs=attrs)
            stack[-1].children.append(node)
            stack.append(node)
            continue

        if stack[-1].text:
            stack[-1].text += "\n"
        stack[-1].text += line

    if len(stack) != 1:
        raise ValueError("PSUIP 结构不完整，存在未闭合标签")
    if len(root.children) != 1:
        raise ValueError("PSUIP 根节点必须只包含一个 layout:root")
    return root.children[0]


def _direct_children(node: PsuipNode) -> list[PsuipNode]:
    return [child for child in node.children if child.tag != "__text__"]


def _component_children(node: PsuipNode) -> list[PsuipNode]:
    return [child for child in _direct_children(node) if not is_layout_tag(child.tag)]


def _recursive_slot_names(node: PsuipNode) -> set[str]:
    names: set[str] = set()
    for child in node.children:
        if child.tag == "__text__":
            continue
        if not is_layout_tag(child.tag):
            names.add(child.tag)
        names.update(_recursive_slot_names(child))
    return names


def _text_bundle(node: PsuipNode) -> str:
    parts: list[str] = []
    if node.text.strip():
        parts.append(node.text.strip())
    for value in node.attrs.values():
        if value.strip():
            parts.append(value.strip())
    for child in node.children:
        bundle = _text_bundle(child)
        if bundle:
            parts.append(bundle)
    return " ".join(part for part in parts if part).strip()


def _iter_column_components(column_node: PsuipNode) -> list[PsuipNode]:
    return [child for child in _direct_children(column_node) if not is_layout_tag(child.tag)]


def _iter_direct_components(node: PsuipNode) -> list[PsuipNode]:
    return [child for child in _direct_children(node) if not is_layout_tag(child.tag)]


def _flatten_row_components(row_node: PsuipNode) -> list[PsuipNode]:
    row_columns = [child for child in _direct_children(row_node) if child.tag == "layout:column"]
    if row_columns:
        components: list[PsuipNode] = []
        for column in row_columns:
            components.extend(_iter_column_components(column))
        return components
    return _iter_direct_components(row_node)


def derive_page_plan(root: PsuipNode) -> ParsedPagePlan:
    if root.tag != "layout:root":
        raise ValueError("PSUIP 顶层必须是 <layout:root>")
    main_columns = [child for child in _direct_children(root) if child.tag == "layout:column"]
    if not main_columns:
        raise ValueError("layout:root 内缺少主 layout:column")
    main = main_columns[0]
    main_children = _direct_children(main)

    first_row_idx = next(
        (idx for idx, child in enumerate(main_children) if child.tag == "layout:row"),
        None,
    )

    parsed_components: list[ParsedComponent] = []

    def append_component(place: str, component: PsuipNode) -> None:
        parsed_components.append(
            ParsedComponent(
                component_index=len(parsed_components),
                place=place,
                card=component.tag,
                slot_names=tuple(sorted(_recursive_slot_names(component))),
                text_bundle=_text_bundle(component),
            )
        )

    if first_row_idx is None:
        components = _component_children(main)
        if len(components) > 1 and components[0].tag in {"textCard", "heroCard"}:
            append_component("header", components[0])
            for component in components[1:]:
                append_component("main_stack", component)
        else:
            for component in components:
                append_component("main_stack", component)
        return ParsedPagePlan(page_template="single_column", components=tuple(parsed_components))

    before_row = main_children[:first_row_idx]
    row_node = main_children[first_row_idx]
    after_row = main_children[first_row_idx + 1 :]

    for component in before_row:
        if not is_layout_tag(component.tag):
            append_component("header", component)

    row_columns = [child for child in _direct_children(row_node) if child.tag == "layout:column"]
    if row_columns:
        if len(row_columns) == 3:
            page_template = "header_plus_3col"
            row_places = ("left_col", "mid_col", "right_col")
        elif len(row_columns) == 2 and after_row:
            page_template = "single_column_with_mid_row"
            row_places = ("row_left", "row_right")
        else:
            page_template = "header_plus_2col"
            row_places = ("left_col", "right_col")

        for place, column in zip(row_places, row_columns):
            for component in _iter_column_components(column):
                append_component(place, component)
    else:
        row_components = _iter_direct_components(row_node)
        if len(row_components) == 3:
            page_template = "header_plus_3col"
            row_places = ("left_col", "mid_col", "right_col")
        elif len(row_components) == 2 and after_row:
            page_template = "single_column_with_mid_row"
            row_places = ("row_left", "row_right")
        else:
            page_template = "header_plus_2col"
            row_places = ("left_col", "right_col")

        for place, component in zip(row_places, row_components):
            append_component(place, component)

    for component in after_row:
        if component.tag == "layout:row":
            for nested_component in _flatten_row_components(component):
                append_component("bottom_stack", nested_component)
        elif not is_layout_tag(component.tag):
            append_component("bottom_stack", component)

    return ParsedPagePlan(page_template=page_template, components=tuple(parsed_components))

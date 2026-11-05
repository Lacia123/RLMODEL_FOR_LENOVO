"""
Markdown 元素解析器（一次解析直接产出最终类型）。

把 Markdown 文本解析为元素列表；派生规则（focus_paragraph / long_p、
``[label](href)``：``ding:`` 开头 → film，其余 → button、
以及链式图片 ``[![alt](src)](href)`` → image）均在本文件内完成，
无独立 normalize 步骤。

地址约定：
- 链式图片 ``[![alt](src)](href)``：只认结构，``src`` / ``href`` 可为任意地址
- 普通 ``![alt](src)`` / event 图 / 单行 ``<img>``：``src`` 仍须以 ``http`` 开头（含 ``https``）

支持的元素类型：
- 标题：h1 / h2 / h3 / h4 / h5 / h6
- 文本：paragraph / focus_paragraph / long_p / quote / code / math / icon
- 列表：ul / ol（解析时拆成逐项；链接项 → film/button，其余 → li）
- 媒体与交互：image / film / button（image_group 暂时关闭，连续图拆成多张 image）
- 数据结构：table / chart / topology（知识图谱）
- 分隔：hr（入口层通常会过滤）
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any


LONG_PARAGRAPH_MIN_CHARS = 120
ICON_MAX_CHARS = 6
DEFAULT_TEST_DIR = Path(__file__).resolve().parents[2] / "src" / "some_data" / "data" / "md"
DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent / "parse_outputs"


HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
HR_RE = re.compile(r"^(\s*)(---|\*\*\*)(\s*)$")
QUOTE_RE = re.compile(r"^>\s?(.*)$")
UL_ITEM_RE = re.compile(r"^\s*([-*])\s+(.*)$")
OL_ITEM_RE = re.compile(r"^\s*(\d+)\.\s+(.*)$")
IMG_INLINE_RE = re.compile(r"!\[([^\]]*)\]\s*\(([^)]+)\)")
# [![alt](src)](href) — 可点击图片
LINKED_IMG_RE = re.compile(r"^\[!\[([^\]]*)\]\s*\(([^)]+)\)\]\s*\(([^)]+)\)\s*$")
EVENT_IMG_INLINE_RE = re.compile(r"^\s*\[event:([^\]]+)\]\s*!\[([^\]]*)\]\s*\(([^)]+)\)\s*$")
IMG_HTML_RE = re.compile(r"^\s*<img\s+[^>]*src=['\"]([^'\"]+)['\"][^>]*>\s*$", re.IGNORECASE)


def _is_http_image_src(src: str) -> bool:
    """图片 src 必须以 http 开头（含 https）。"""
    return str(src or "").strip().lower().startswith("http")
LINK_INLINE_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
URL_LINE_RE = re.compile(r"^\s*`?(https?://\S+)`?\s*$")
# film：目标以 ding: 开头（如 ding://navigate-internal?...）
FILM_HREF_RE = re.compile(r"^ding:", re.IGNORECASE)
TABLE_ROW_RE = re.compile(r"^\s*\|.*\|\s*(?:\[[^\]]*\])?\s*\]?\s*$")
TABLE_STYLE_SUFFIX_RE = re.compile(r"\s*\[[^\]]*\]\s*$")
TABLE_STRAY_RBRACKET_RE = re.compile(r"\s*\]\s*$")
CODE_FENCE_RE = re.compile(r"^\s*```(\w+)?\s*$")
MATH_FENCE_RE = re.compile(r"^\s*\$\$\s*$")
CHART_HEADER_RE = re.compile(r"^\s*\[chart:([^\]|]+)\|([^\]]+)\](?:\s*\[event:[^\]]+\])?\s*$")
CHART_INLINE_HEADER_ROW_RE = re.compile(
    r"^\s*\[chart:([^\]|]+)\](?:\s*\[event:[^\]]+\])?\s*(\|.*\|)\s*$"
)
# 知识图谱：[Topology|title=...] 后跟 @@@ ... @@@ JSON 围栏
TOPOLOGY_HEADER_RE = re.compile(
    r"^\s*\[Topology\|title=([^\]]*)\]\s*$",
    re.IGNORECASE,
)
TOPOLOGY_FENCE_RE = re.compile(r"^\s*@@@\s*$")
ICON_ONLY_RE = re.compile(r"^[\u2600-\u27BF\U0001F300-\U0001FAFF\U0001F1E6-\U0001F1FF\uFE0F\s]+$")
FOCUS_PARAGRAPH_RE = re.compile(r"\*\*[^*\n]+\*\*")


def _next_id(counters: dict[str, int], key: str) -> str:
    counters[key] = counters.get(key, 0) + 1
    return f"{key}_{counters[key]}"


def _base_element(counters: dict[str, int], type_name: str, **fields: Any) -> dict[str, Any]:
    """创建统一元素，保证每个元素都有 id 与 type。"""
    return {"id": _next_id(counters, type_name), "type": type_name, **fields}


def _list_item_to_element(
    counters: dict[str, int],
    item_text: str,
    *,
    list_type: str,
) -> dict[str, Any]:
    """
    将单条列表正文转成独立元素（不再聚合成一个 ul/ol）。

    - 整项为 ``[label](href)``：ding: → film，其它 → button
    - 其余：li（保留 list_type 便于下游区分有序/无序）
    """
    text = (item_text or "").strip()
    m_link = LINK_INLINE_RE.match(text)
    if m_link and text == m_link.group(0):
        label = m_link.group(1)
        href = m_link.group(2).strip()
        type_name = "film" if FILM_HREF_RE.match(href) else "button"
        return _base_element(
            counters,
            type_name,
            label=label,
            href=href,
            content=f"label:{label}, href:{href}",
            list_type=list_type,
            from_list=True,
        )
    return _base_element(
        counters,
        "li",
        text=text,
        content=text,
        list_type=list_type,
        from_list=True,
    )


def _parse_table(table_lines: list[str]) -> tuple[list[str], list[list[str]]]:
    """解析连续 Markdown 表格行，返回 headers 与 rows。"""
    if not table_lines:
        return [], []

    def split_row(row: str) -> list[str]:
        return [cell.strip() for cell in row.strip().strip("|").split("|")]

    rows = [split_row(row) for row in table_lines]
    if len(rows) == 1:
        return rows[0], []

    headers = rows[0]
    start_idx = 1
    if all(re.match(r"^:?-{3,}:?$", cell) for cell in rows[1]):
        start_idx = 2
    return headers, rows[start_idx:]


def _normalize_table_line(line: str) -> str:
    """兼容表格行尾的样式标记和孤立右中括号。"""
    out = TABLE_STYLE_SUFFIX_RE.sub("", line)
    out = TABLE_STRAY_RBRACKET_RE.sub("", out)
    return out


def _is_block_start(line: str) -> bool:
    """判断某一行是否会开启新的块级元素。"""
    stripped = line.strip()
    linked_image = LINKED_IMG_RE.match(stripped)
    inline_image = IMG_INLINE_RE.match(stripped)
    event_inline_image = EVENT_IMG_INLINE_RE.match(stripped)
    inline_link = LINK_INLINE_RE.match(stripped)
    html_image = IMG_HTML_RE.match(line)
    return bool(
        HEADING_RE.match(line)
        or CODE_FENCE_RE.match(line)
        or MATH_FENCE_RE.match(line)
        or QUOTE_RE.match(line)
        or UL_ITEM_RE.match(line)
        or OL_ITEM_RE.match(line)
        or TABLE_ROW_RE.match(line)
        or HR_RE.match(line)
        or CHART_HEADER_RE.match(line)
        or CHART_INLINE_HEADER_ROW_RE.match(line)
        or TOPOLOGY_HEADER_RE.match(line)
        or (html_image and _is_http_image_src(html_image.group(1)))
        or URL_LINE_RE.match(stripped)
        or bool(linked_image)
        or (event_inline_image and _is_http_image_src(event_inline_image.group(3)))
        or (
            inline_image
            and inline_image.group(0) == stripped
            and _is_http_image_src(inline_image.group(2))
        )
        or (inline_link and inline_link.group(0) == stripped)
    )


def _parse_image_line(line: str) -> dict[str, Any] | None:
    """
    若本行是单张图片，返回字段 dict（不含 id/type）；否则 None。

    支持：event 图 / 链式图 / ``![alt](http...)`` / 单行 ``<img src=http...>``。
    """
    stripped = line.strip()
    m_event_img = EVENT_IMG_INLINE_RE.match(stripped)
    if m_event_img and _is_http_image_src(m_event_img.group(3)):
        alt = m_event_img.group(2)
        src = m_event_img.group(3).strip()
        return {
            "alt": alt,
            "src": src,
            "event": m_event_img.group(1).strip(),
            "content": f"alt:{alt}, src:{src}",
        }

    m_linked_img = LINKED_IMG_RE.match(stripped)
    if m_linked_img:
        alt = m_linked_img.group(1)
        src = m_linked_img.group(2).strip()
        href = m_linked_img.group(3).strip()
        return {
            "alt": alt,
            "src": src,
            "href": href,
            "content": f"alt:{alt}, src:{src}, href:{href}",
        }

    m_img = IMG_INLINE_RE.match(stripped)
    if m_img and stripped == m_img.group(0) and _is_http_image_src(m_img.group(2)):
        alt = m_img.group(1)
        src = m_img.group(2).strip()
        return {"alt": alt, "src": src, "content": f"alt:{alt}, src:{src}"}

    m_img_html = IMG_HTML_RE.match(line)
    if m_img_html and _is_http_image_src(m_img_html.group(1)):
        src = m_img_html.group(1).strip()
        return {"alt": "", "src": src, "content": f"alt:, src:{src}"}

    return None


def _collect_consecutive_images(
    lines: list[str], start: int, n: int
) -> tuple[list[dict[str, Any]], int]:
    """
    从 ``start`` 起收集连续图片（中间允许空行）。

    返回 ``(images, next_index)``；若首行不是图片则 ``([], start)``。
    """
    first = _parse_image_line(lines[start])
    if first is None:
        return [], start

    images = [first]
    j = start + 1
    while j < n:
        if not lines[j].strip():
            k = j + 1
            while k < n and not lines[k].strip():
                k += 1
            if k < n and _parse_image_line(lines[k]) is not None:
                j = k
                continue
            break
        img = _parse_image_line(lines[j])
        if img is None:
            break
        images.append(img)
        j += 1
    return images, j


def _emit_image_or_group(
    counters: dict[str, int], images: list[dict[str, Any]]
) -> dict[str, Any]:
    """单张 → image；连续 ≥2 张 → image_group。

    暂时关闭 image_group：多图也按首张 image 返回（调用方应改用逐张 emit）。
    """
    # --- 原 image_group 合并逻辑（暂时注释）---
    # if len(images) == 1:
    #     return _base_element(counters, "image", **images[0])
    # content = "\n".join(str(im.get("content") or "") for im in images)
    # return _base_element(counters, "image_group", images=list(images), content=content)
    return _base_element(counters, "image", **images[0])


def _emit_images(
    counters: dict[str, int], images: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """将收集到的图片全部展开为独立 ``image`` 元素（暂不合并 image_group）。"""
    # --- 原：合并为 image_group ---
    # return [_emit_image_or_group(counters, images)]
    return [_base_element(counters, "image", **im) for im in images]


def _paragraph_element(counters: dict[str, int], text: str) -> dict[str, Any]:
    """
    将普通文本行归类为 paragraph / focus_paragraph / long_p / button。

    规则：
    1. 整段 **加粗** -> focus_paragraph
    2. 去空白后长度 > LONG_PARAGRAPH_MIN_CHARS -> long_p
    3. 纯 URL -> button
    4. 其它 -> paragraph
    """
    value = text.strip()
    if FOCUS_PARAGRAPH_RE.fullmatch(value):
        return _base_element(counters, "focus_paragraph", text=value, content=value)

    text_no_space = re.sub(r"\s+", "", value)
    if len(text_no_space) > LONG_PARAGRAPH_MIN_CHARS:
        return _base_element(counters, "long_p", text=value, content=value)

    url_match = URL_LINE_RE.fullmatch(value)
    if url_match:
        href = url_match.group(1)
        return _base_element(
            counters,
            "button",
            label=href,
            href=href,
            content=f"label:{href}, href:{href}",
        )

    return _base_element(counters, "paragraph", text=value, content=value)


def markdown_to_elements(md_text: str) -> list[dict[str, Any]]:
    """
    将 Markdown 文本解析为元素序列。

    返回的每个元素至少包含：
    - ``id``：同类型递增 id
    - ``type``：元素类型

    文本类元素会尽量同时提供 ``text`` 与 ``content``；
    结构类元素会保留 ``items`` / ``headers`` / ``rows`` / ``src`` 等字段。
    """
    lines = md_text.splitlines()
    i = 0
    n = len(lines)
    counters: dict[str, int] = {}
    elements: list[dict[str, Any]] = []

    while i < n:
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        m_code = CODE_FENCE_RE.match(line)
        if m_code:
            language = (m_code.group(1) or "").strip()
            i += 1
            buf: list[str] = []
            while i < n and not CODE_FENCE_RE.match(lines[i]):
                buf.append(lines[i])
                i += 1
            if i < n:
                i += 1
            elements.append(_base_element(counters, "code", language=language, content="\n".join(buf)))
            continue

        if MATH_FENCE_RE.match(line):
            i += 1
            buf = []
            while i < n and not MATH_FENCE_RE.match(lines[i]):
                buf.append(lines[i])
                i += 1
            if i < n:
                i += 1
            elements.append(_base_element(counters, "math", content="\n".join(buf)))
            continue

        m_chart = CHART_HEADER_RE.match(line)
        if m_chart:
            chart_type = m_chart.group(1).strip()
            title = m_chart.group(2).strip()
            i += 1
            table_lines: list[str] = []
            while i < n and TABLE_ROW_RE.match(lines[i]):
                table_lines.append(_normalize_table_line(lines[i]))
                i += 1
            headers, rows = _parse_table(table_lines)
            elements.append(
                _base_element(
                    counters,
                    "chart",
                    chart_type=chart_type,
                    title=title,
                    headers=headers,
                    rows=rows,
                    content="\n".join(table_lines),
                )
            )
            continue

        m_chart_inline = CHART_INLINE_HEADER_ROW_RE.match(line)
        if m_chart_inline:
            chart_type = m_chart_inline.group(1).strip()
            table_lines = [_normalize_table_line(m_chart_inline.group(2))]
            i += 1
            while i < n and TABLE_ROW_RE.match(lines[i]):
                table_lines.append(_normalize_table_line(lines[i]))
                i += 1
            headers, rows = _parse_table(table_lines)
            elements.append(
                _base_element(
                    counters,
                    "chart",
                    chart_type=chart_type,
                    title="",
                    headers=headers,
                    rows=rows,
                    content="\n".join(table_lines),
                )
            )
            continue

        m_topology = TOPOLOGY_HEADER_RE.match(line)
        if m_topology:
            title = (m_topology.group(1) or "").strip()
            start_i = i
            i += 1
            while i < n and not lines[i].strip():
                i += 1
            # 围栏内内容原样保留（不做规范化）；JSON 解析仅作可选 data，失败不影响元素
            raw_body_lines: list[str] = []
            if i < n and TOPOLOGY_FENCE_RE.match(lines[i]):
                i += 1  # opening @@@
                while i < n and not TOPOLOGY_FENCE_RE.match(lines[i]):
                    raw_body_lines.append(lines[i])
                    i += 1
                if i < n:
                    i += 1  # closing @@@
            end_i = i
            # 整段原文（含 header + @@@ ... @@@），供分块/渲染原样透传
            raw_block = "\n".join(lines[start_i:end_i]).strip("\n")
            # @@@ 内原文原样保存（保留内部换行；不做规范化）
            raw_json = "\n".join(raw_body_lines)
            data: Any = None
            if raw_json.strip():
                try:
                    data = json.loads(raw_json.strip())
                except json.JSONDecodeError:
                    data = None
            elements.append(
                _base_element(
                    counters,
                    "topology",
                    title=title,
                    text=title,
                    content=raw_json,  # @@@ 内原文（原样）
                    raw=raw_block,    # 含 header + 围栏的完整原文
                    data=data,        # 可选；解析失败则为 None
                )
            )
            continue

        m_heading = HEADING_RE.match(line)
        if m_heading:
            level = len(m_heading.group(1))
            text = m_heading.group(2).strip()
            type_name = f"h{level}"
            elements.append(_base_element(counters, type_name, text=text, content=text))
            i += 1
            continue

        if HR_RE.match(line):
            elements.append(_base_element(counters, "hr"))
            i += 1
            continue

        if QUOTE_RE.match(line):
            while i < n:
                m_quote = QUOTE_RE.match(lines[i])
                if not m_quote:
                    break
                text = m_quote.group(1).strip()
                if text:
                    elements.append(_base_element(counters, "quote", text=text, content=text))
                i += 1
            continue

        m_ul = UL_ITEM_RE.match(line)
        m_ol = OL_ITEM_RE.match(line)
        if m_ul or m_ol:
            type_name = "ul" if m_ul else "ol"
            while i < n:
                candidate = lines[i]
                mm_ul = UL_ITEM_RE.match(candidate)
                mm_ol = OL_ITEM_RE.match(candidate)
                item_text = None
                if type_name == "ul" and mm_ul:
                    item_text = mm_ul.group(2).strip()
                elif type_name == "ol" and mm_ol:
                    item_text = mm_ol.group(2).strip()
                else:
                    break
                i += 1
                if not item_text:
                    continue
                elements.append(
                    _list_item_to_element(counters, item_text, list_type=type_name)
                )
            continue

        m_event_img = EVENT_IMG_INLINE_RE.match(stripped)
        m_linked_img = LINKED_IMG_RE.match(stripped)
        m_img = IMG_INLINE_RE.match(stripped)
        m_img_html = IMG_HTML_RE.match(line)
        if (
            (m_event_img and _is_http_image_src(m_event_img.group(3)))
            or bool(m_linked_img)
            or (m_img and stripped == m_img.group(0) and _is_http_image_src(m_img.group(2)))
            or (m_img_html and _is_http_image_src(m_img_html.group(1)))
        ):
            images, next_i = _collect_consecutive_images(lines, i, n)
            if images:
                # 暂时取消 image_group：连续图片各自输出为独立 image
                # elements.append(_emit_image_or_group(counters, images))
                elements.extend(_emit_images(counters, images))
                i = next_i
                continue

        if TABLE_ROW_RE.match(line):
            table_lines = []
            while i < n and TABLE_ROW_RE.match(lines[i]):
                table_lines.append(_normalize_table_line(lines[i]))
                i += 1
            headers, rows = _parse_table(table_lines)
            elements.append(
                _base_element(
                    counters,
                    "table",
                    headers=headers,
                    rows=rows,
                    content="\n".join(table_lines),
                )
            )
            continue

        m_link = LINK_INLINE_RE.match(stripped)
        if m_link and stripped == m_link.group(0):
            label = m_link.group(1)
            href = m_link.group(2).strip()
            # ding: 开头 → film；其余 [文字](目标) 一律 → button
            type_name = "film" if FILM_HREF_RE.match(href) else "button"
            elements.append(
                _base_element(
                    counters,
                    type_name,
                    label=label,
                    href=href,
                    content=f"label:{label}, href:{href}",
                )
            )
            i += 1
            continue

        m_url = URL_LINE_RE.match(stripped)
        if m_url:
            href = m_url.group(1)
            elements.append(
                _base_element(counters, "button", label=href, href=href, content=f"label:{href}, href:{href}")
            )
            i += 1
            continue

        if ICON_ONLY_RE.match(stripped):
            text_no_space = re.sub(r"\s+", "", stripped)
            if len(text_no_space) <= ICON_MAX_CHARS:
                elements.append(_base_element(counters, "icon", text=stripped, content=stripped))
                i += 1
                continue

        para_lines = [line]
        i += 1
        while i < n:
            next_line = lines[i]
            if not next_line.strip():
                i += 1
                break
            if _is_block_start(next_line):
                break
            para_lines.append(next_line)
            i += 1

        for paragraph_line in "\n".join(para_lines).splitlines():
            if paragraph_line.strip():
                elements.append(_paragraph_element(counters, paragraph_line))

    return elements


def _demo_markdown() -> str:
    """内置测试样例，覆盖当前解析器支持的主要元素类型。"""
    return """
# 一级标题

**重点段落**

这是一个普通段落。

这是一个非常长的段落，用来测试 long_p 类型。它会重复一些内容来超过长度阈值。这是一个非常长的段落，用来测试 long_p 类型。它会重复一些内容来超过长度阈值。这是一个非常长的段落，用来测试 long_p 类型。它会重复一些内容来超过长度阈值。这是一个非常长的段落，用来测试 long_p 类型。它会重复一些内容来超过长度阈值。

https://example.com

> 引用内容 A
> 引用内容 B

- 无序项 A
- 无序项 B

1. 有序项 A
2. 有序项 B

![示例图片](https://example.com/a.png)

分隔段落后的双图会合并为 image_group：

![组图A](https://example.com/g1.png)
![组图B](https://example.com/g2.png)

再接一张独立图：

[![可点击图片](https://example.com/b.png)](https://example.com/detail)

[普通按钮](https://example.com)

[随便文字](随便目标)

[实验报告](ding://navigate-internal?action=open_smart_doc&url=file%3A%2F%2F%2Fstorage%2Fdoc%2Freport.docx&title=%E5%AE%9E%E9%AA%8C%E6%8A%A5%E5%91%8A)

| 名称 | 数值 |
|---|---|
| A | 10 |
| B | 20 |

[chart:bar|示例图表]
| 月份 | 销量 |
|---|---|
| 一月 | 100 |
| 二月 | 120 |

[Topology|title=示例知识图谱]
@@@
{"nodes":[{"id":"a","label":"概念A"}],"edges":[{"from":"a","to":"b"}]}
@@@

```python
print("hello")
```

$$
E = mc^2
$$

---
""".strip()


def _build_parse_payload(name: str, md_text: str) -> dict[str, Any]:
    """构造可落盘的完整解析结果。"""
    elements = markdown_to_elements(md_text)
    counts = Counter(str(el.get("type", "")) for el in elements)
    return {
        "source": name,
        "element_count": len(elements),
        "type_counts": dict(counts),
        "elements": elements,
    }


def _print_parse_summary(payload: dict[str, Any]) -> None:
    """打印解析结果摘要，完整内容以 JSON 文件形式输出。"""
    print(f"\n=== {payload['source']} ===")
    print(f"元素总数: {payload['element_count']}")
    print("类型统计:")
    counts = Counter(payload["type_counts"])
    for type_name, count in counts.most_common():
        print(f"  - {type_name}: {count}")

    print("\n前 3 个元素预览:")
    print(json.dumps(payload["elements"][:3], ensure_ascii=False, indent=2))


def _write_parse_payload(output_dir: Path, source_path: Path | None, payload: dict[str, Any]) -> Path:
    """把完整解析结果写入 JSON 文件。"""
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = source_path.stem if source_path is not None else "demo"
    out_path = output_dir / f"{stem}.elements.json"
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_path


def _resolve_markdown_inputs(args: list[str]) -> list[Path]:
    """将命令行输入解析为 Markdown 文件列表；目录会展开为目录下所有 .md 文件。"""
    if not args:
        return sorted(DEFAULT_TEST_DIR.glob("*.md"))

    paths: list[Path] = []
    for raw_path in args:
        path = Path(raw_path)
        if path.is_dir():
            paths.extend(sorted(path.glob("*.md")))
        else:
            paths.append(path)
    return paths


def main(argv: list[str] | None = None) -> None:
    """
    命令行测试入口。

    用法:
    - 直接运行：使用 DEFAULT_TEST_DIR 中的全部 .md 数据文件
      python src/RL_tools2/markdown_parser.py

    - 传入一个或多个 Markdown 文件 / 目录：
      python src/RL_tools2/markdown_parser.py path/to/a.md path/to/md_dir

    每个输入文件都会在 DEFAULT_OUTPUT_DIR 下生成一个 ``*.elements.json`` 完整解析结果。
    """
    args = list(sys.argv[1:] if argv is None else argv)
    input_paths = _resolve_markdown_inputs(args)

    if not input_paths:
        print(f"\n[跳过] 未找到 Markdown 数据文件: {DEFAULT_TEST_DIR}")
        payload = _build_parse_payload("内置样例", _demo_markdown())
        out_path = _write_parse_payload(DEFAULT_OUTPUT_DIR, None, payload)
        _print_parse_summary(payload)
        print(f"\n完整解析结果已写入: {out_path}")
        return

    for path in input_paths:
        if not path.exists():
            print(f"\n[跳过] 文件不存在: {path}")
            continue
        md_text = path.read_text(encoding="utf-8")
        payload = _build_parse_payload(str(path), md_text)
        out_path = _write_parse_payload(DEFAULT_OUTPUT_DIR, path, payload)
        _print_parse_summary(payload)
        print(f"\n完整解析结果已写入: {out_path}")


if __name__ == "__main__":
    main()

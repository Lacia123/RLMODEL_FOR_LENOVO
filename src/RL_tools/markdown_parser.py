"""
文件说明:
- `tools2` 独立 Markdown 解析器，负责把 Markdown 转成结构化元素，或进一步转成层级化 HTML。
- 该文件是 step1/2/3 上游的统一底座，不再依赖旧 `tools/markdownP.py`。

输入:
- Markdown 文本字符串。

输出:
- `markdown_to_elements()` 输出元素列表。
- `markdown_to_html()` 输出 HTML 文本。

引用说明:
- 直接依赖: `re`、`html`。
- 主要被引用: `parser.py`，以及需要直接做 Markdown 解析的其它 `tools2` 模块。
"""

from __future__ import annotations

import re
from html import escape as html_escape


HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
HR_RE = re.compile(r"^(\s*)(---|\*\*\*)(\s*)$")
QUOTE_RE = re.compile(r"^>\s?(.*)$")
UL_ITEM_RE = re.compile(r"^\s*([-*])\s+(.*)$")
OL_ITEM_RE = re.compile(r"^\s*(\d+)\.\s+(.*)$")
IMG_INLINE_RE = re.compile(r"!\[([^\]]*)\]\s*\(([^)]+)\)")
IMG_HTML_RE = re.compile(r"^\s*<img\s+[^>]*src=['\"]([^'\"]+)['\"][^>]*>\s*$", re.IGNORECASE)
LINK_INLINE_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
BUTTON_URL_RE = re.compile(r"^\s*`?(https?://\S+)`?\s*$")
BUTTON_PREFIX_MD_RE = re.compile(
    r"^\s*(?:button|按钮|btn)\s*:\s*\[([^\]]+)\]\((https?://[^)]+)\)\s*$",
    re.IGNORECASE,
)
TABLE_ROW_RE = re.compile(r"^\s*\|.*\|\s*(?:\[[^\]]*\])?\s*\]?\s*$")
TABLE_STYLE_SUFFIX_RE = re.compile(r"\s*\[[^\]]*\]\s*$")
TABLE_STRAY_RBRACKET_RE = re.compile(r"\s*\]\s*$")
CODE_FENCE_RE = re.compile(r"^\s*```(\w+)?\s*$")
MATH_FENCE_RE = re.compile(r"^\s*\$\$\s*$")
CHART_HEADER_RE = re.compile(r"^\s*\[chart:([^\]|]+)\|([^\]]+)\](?:\s*\[event:[^\]]+\])?\s*$")
CHART_INLINE_HEADER_ROW_RE = re.compile(
    r"^\s*\[chart:([^\]|]+)\](?:\s*\[event:[^\]]+\])?\s*(\|.*\|)\s*$"
)
ICON_ONLY_RE = re.compile(r"^[\u2600-\u27BF\U0001F300-\U0001FAFF\U0001F1E6-\U0001F1FF\uFE0F\s]+$")


def _next_id(counters: dict[str, int], key: str) -> str:
    counters[key] = counters.get(key, 0) + 1
    return f"{key}_{counters[key]}"


def _inline_to_html(text: str) -> str:
    text = re.sub(r"\s{2}\n", "<br/>\n", text)

    def repl_code(m):
        return f"<code>{html_escape(m.group(1))}</code>"

    def repl_link(m):
        label, href = m.group(1), m.group(2)
        return f"<a href=\"{html_escape(href)}\">{html_escape(label)}</a>"

    def repl_img(m):
        alt, src = m.group(1), m.group(2)
        return f"<img alt=\"{html_escape(alt)}\" src=\"{html_escape(src)}\" />"

    text = IMG_INLINE_RE.sub(repl_img, text)
    text = LINK_INLINE_RE.sub(repl_link, text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"__([^_]+)__", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", text)
    text = re.sub(r"(?<!_)_([^_]+)_(?!_)", r"<em>\1</em>", text)
    text = re.sub(r"`([^`]+)`", repl_code, text)
    return text


def _parse_table(table_lines: list[str]) -> tuple[list[str], list[list[str]]]:
    if not table_lines:
        return [], []

    def split_row(row: str) -> list[str]:
        return [c.strip() for c in row.strip().strip("|").split("|")]

    rows = [split_row(r) for r in table_lines]
    if len(rows) == 1:
        return rows[0], []
    headers = rows[0]
    data_rows = []
    start_idx = 1
    if all(re.match(r"^:?-{3,}:?$", c) for c in rows[1]):
        start_idx = 2
    for r in rows[start_idx:]:
        data_rows.append(r)
    return headers, data_rows


def _normalize_table_line(line: str) -> str:
    # 兼容部分上游脏数据：
    # 1) 表格行尾部样式后缀，如 [background:...]
    # 2) 孤立的右中括号，如 "| 张三 | 9| ]"
    out = TABLE_STYLE_SUFFIX_RE.sub("", line)
    out = TABLE_STRAY_RBRACKET_RE.sub("", out)
    return out


def markdown_to_elements(md_text: str) -> list[dict]:
    lines = md_text.splitlines()
    i = 0
    n = len(lines)
    counters: dict[str, int] = {}
    elements: list[dict] = []

    def _split_sentences(text: str) -> list[str]:
        parts: list[str] = []
        for seg in text.splitlines():
            t = seg.strip()
            if t:
                parts.append(t)
        return parts

    while i < n:
        line = lines[i]
        if not line.strip():
            i += 1
            continue

        m_code = CODE_FENCE_RE.match(line)
        if m_code:
            lang = (m_code.group(1) or "").strip()
            i += 1
            buf = []
            while i < n and not CODE_FENCE_RE.match(lines[i]):
                buf.append(lines[i])
                i += 1
            if i < n:
                i += 1
            elements.append(
                {"id": _next_id(counters, "code"), "type": "code", "language": lang, "content": "\n".join(buf)}
            )
            continue

        if MATH_FENCE_RE.match(line):
            i += 1
            buf = []
            while i < n and not MATH_FENCE_RE.match(lines[i]):
                buf.append(lines[i])
                i += 1
            if i < n:
                i += 1
            elements.append({"id": _next_id(counters, "math"), "type": "math", "content": "\n".join(buf)})
            continue

        m_chart = CHART_HEADER_RE.match(line)
        if m_chart:
            chart_type = m_chart.group(1).strip()
            chart_title = m_chart.group(2).strip()
            i += 1
            table_lines = []
            while i < n and TABLE_ROW_RE.match(lines[i]):
                table_lines.append(_normalize_table_line(lines[i]))
                i += 1
            headers, rows = _parse_table(table_lines)
            elements.append(
                {
                    "id": _next_id(counters, "chart"),
                    "type": "chart",
                    "chart_type": chart_type,
                    "title": chart_title,
                    "headers": headers,
                    "rows": rows,
                    "content": "\n".join(table_lines),
                }
            )
            continue

        m_chart_inline = CHART_INLINE_HEADER_ROW_RE.match(line)
        if m_chart_inline:
            chart_type = m_chart_inline.group(1).strip()
            chart_title = ""
            i += 1
            table_lines = [_normalize_table_line(m_chart_inline.group(2))]
            while i < n and TABLE_ROW_RE.match(lines[i]):
                table_lines.append(_normalize_table_line(lines[i]))
                i += 1
            headers, rows = _parse_table(table_lines)
            elements.append(
                {
                    "id": _next_id(counters, "chart"),
                    "type": "chart",
                    "chart_type": chart_type,
                    "title": chart_title,
                    "headers": headers,
                    "rows": rows,
                    "content": "\n".join(table_lines),
                }
            )
            continue

        m_h = HEADING_RE.match(line)
        if m_h:
            level = len(m_h.group(1))
            text = m_h.group(2).strip()
            elements.append({"id": _next_id(counters, f"h{level}"), "type": f"h{level}", "text": text})
            i += 1
            continue

        if HR_RE.match(line):
            elements.append({"id": _next_id(counters, "hr"), "type": "hr"})
            i += 1
            continue

        m_q = QUOTE_RE.match(line)
        if m_q:
            buf = [m_q.group(1)]
            i += 1
            while i < n:
                m_cont = QUOTE_RE.match(lines[i])
                if not m_cont:
                    break
                buf.append(m_cont.group(1))
                i += 1
            for seg in buf:
                for sent in _split_sentences(seg):
                    elements.append({"id": _next_id(counters, "quote"), "type": "quote", "text": sent})
            continue

        m_ul = UL_ITEM_RE.match(line)
        m_ol = OL_ITEM_RE.match(line)
        if m_ul or m_ol:
            kind = "ul" if m_ul else "ol"
            items = []
            while i < n:
                l = lines[i]
                mm_ul = UL_ITEM_RE.match(l)
                mm_ol = OL_ITEM_RE.match(l)
                text_content = None
                if kind == "ul" and mm_ul:
                    text_content = mm_ul.group(2).strip()
                    i += 1
                elif kind == "ol" and mm_ol:
                    text_content = mm_ol.group(2).strip()
                    i += 1
                else:
                    break
                if text_content:
                    items.append(text_content)
            if items:
                elements.append({"id": _next_id(counters, "ul"), "type": "ul", "items": items, "list_type": kind})
            continue

        m_img = IMG_INLINE_RE.match(line.strip())
        if m_img and line.strip() == m_img.group(0):
            elements.append(
                {"id": _next_id(counters, "image"), "type": "image", "alt": m_img.group(1), "src": m_img.group(2)}
            )
            i += 1
            continue

        m_img_html = IMG_HTML_RE.match(line)
        if m_img_html:
            elements.append(
                {"id": _next_id(counters, "image"), "type": "image", "alt": "", "src": m_img_html.group(1)}
            )
            i += 1
            continue

        m_btn_pref = BUTTON_PREFIX_MD_RE.match(line.strip())
        if m_btn_pref:
            label, href = m_btn_pref.group(1), m_btn_pref.group(2)
            elements.append({"id": _next_id(counters, "button"), "type": "button", "label": label, "href": href})
            i += 1
            continue

        if TABLE_ROW_RE.match(line):
            table_lines = []
            while i < n and TABLE_ROW_RE.match(lines[i]):
                table_lines.append(_normalize_table_line(lines[i]))
                i += 1
            headers, rows = _parse_table(table_lines)
            elements.append(
                {
                    "id": _next_id(counters, "table"),
                    "type": "table",
                    "headers": headers,
                    "rows": rows,
                    "content": "\n".join(table_lines),
                }
            )
            continue

        m_link_line = LINK_INLINE_RE.match(line.strip())
        if m_link_line and line.strip() == m_link_line.group(0):
            elements.append(
                {"id": _next_id(counters, "link"), "type": "link", "label": m_link_line.group(1), "href": m_link_line.group(2)}
            )
            i += 1
            continue

        m_url_line = BUTTON_URL_RE.match(line.strip())
        if m_url_line:
            href = m_url_line.group(1)
            elements.append({"id": _next_id(counters, "link"), "type": "link", "label": href, "href": href})
            i += 1
            continue

        line_strip = line.strip()
        if line_strip and ICON_ONLY_RE.match(line_strip):
            text_no_space = re.sub(r"\s+", "", line_strip)
            if len(text_no_space) <= 6:
                elements.append({"id": _next_id(counters, "icon"), "type": "icon", "text": line_strip})
                i += 1
                continue

        para_buf = [line]
        i += 1
        while i < n:
            l = lines[i]
            ls = l.strip()
            if not l.strip():
                i += 1
                break
            if (
                HEADING_RE.match(l)
                or CODE_FENCE_RE.match(l)
                or MATH_FENCE_RE.match(l)
                or QUOTE_RE.match(l)
                or UL_ITEM_RE.match(l)
                or OL_ITEM_RE.match(l)
                or TABLE_ROW_RE.match(l)
                or HR_RE.match(l)
                or CHART_HEADER_RE.match(l)
                or CHART_INLINE_HEADER_ROW_RE.match(l)
                or IMG_HTML_RE.match(l)
                or BUTTON_PREFIX_MD_RE.match(ls)
                or BUTTON_URL_RE.match(ls)
                or (IMG_INLINE_RE.match(ls) and IMG_INLINE_RE.match(ls).group(0) == ls)
                or (LINK_INLINE_RE.match(ls) and LINK_INLINE_RE.match(ls).group(0) == ls)
            ):
                break
            para_buf.append(l)
            i += 1
        for sent in _split_sentences("\n".join(para_buf)):
            elements.append({"id": _next_id(counters, "p"), "type": "paragraph", "text": sent})

    return elements


def markdown_to_html(md_text: str) -> str:
    elements = markdown_to_elements(md_text)
    doc_title = "Document"
    for el in elements:
        if el.get("type") == "h1":
            doc_title = el.get("text", "Document").strip() or "Document"
            break

    def indent_lines(s: str, level: int) -> str:
        prefix = "  " * level
        return "\n".join(prefix + line if line else "" for line in s.splitlines())

    def el_to_html(el: dict) -> str:
        t = el.get("type")
        eid = html_escape(el.get("id", ""))
        if t == "paragraph":
            return f"<p data-id=\"{eid}\">{_inline_to_html(html_escape(el.get('text','')))}</p>"
        if t == "quote":
            inner = f"<p>{_inline_to_html(html_escape(el.get('text','')))}</p>"
            return "<blockquote data-id=\"%s\">\n%s\n</blockquote>" % (eid, indent_lines(inner, 1))
        if t == "ul":
            li_html = "\n".join([f"<li>{_inline_to_html(html_escape(x))}</li>" for x in el.get("items", [])])
            return "<ul data-id=\"%s\">\n%s\n</ul>" % (eid, indent_lines(li_html, 1))
        if t == "ol":
            li_html = "\n".join([f"<li>{_inline_to_html(html_escape(x))}</li>" for x in el.get("items", [])])
            return "<ol data-id=\"%s\">\n%s\n</ol>" % (eid, indent_lines(li_html, 1))
        if t == "code":
            lang = html_escape(el.get("language", ""))
            content = html_escape(el.get("content", ""))
            cls = f" class=\"language-{lang}\"" if lang else ""
            data_lang = f" data-lang=\"{lang}\"" if lang else ""
            inner = f"<code{cls}{data_lang}>{content}</code>"
            return "<pre data-id=\"%s\">\n%s\n</pre>" % (eid, indent_lines(inner, 1))
        if t == "image":
            alt = html_escape(el.get("alt", ""))
            src = html_escape(el.get("src", ""))
            lines = [f"<img alt=\"{alt}\" src=\"{src}\" />"]
            if alt:
                lines.append(f"<figcaption>{alt}</figcaption>")
            return "<figure data-id=\"%s\">\n%s\n</figure>" % (eid, indent_lines("\n".join(lines), 1))
        if t == "link":
            label = html_escape(el.get("label", ""))
            href = html_escape(el.get("href", ""))
            return f"<p data-id=\"{eid}\"><a href=\"{href}\">{label}</a></p>"
        if t == "button":
            label = html_escape(el.get("label", ""))
            href = html_escape(el.get("href", ""))
            return f"<p class=\"button\" data-id=\"{eid}\"><a class=\"button\" role=\"button\" href=\"{href}\">{label}</a></p>"
        if t == "table":
            headers = [html_escape(h) for h in el.get("headers", [])]
            rows = el.get("rows", [])
            thead = "" if not headers else f"<thead><tr>{''.join([f'<th>{_inline_to_html(h)}</th>' for h in headers])}</tr></thead>"
            tbody_rows = []
            for r in rows:
                tbody_rows.append(f"<tr>{''.join([f'<td>{_inline_to_html(html_escape(c))}</td>' for c in r])}</tr>")
            lines = [f"<table role=\"table\" data-id=\"{eid}\">"]
            if thead:
                lines.append(indent_lines(thead, 1))
            lines.append("  <tbody>")
            if tbody_rows:
                lines.append(indent_lines("\n".join(tbody_rows), 2))
            lines.append("  </tbody>")
            lines.append("</table>")
            return "\n".join(lines)
        if t == "hr":
            return f"<hr data-id=\"{eid}\"/>"
        if t == "math":
            inner = "\n".join(["$$", html_escape(el.get("content", "")), "$$"])
            return "<div class=\"math\" data-type=\"block\" data-id=\"%s\">\n%s\n</div>" % (eid, indent_lines(inner, 1))
        if t == "chart":
            chart_type = html_escape(el.get("chart_type", ""))
            title = html_escape(el.get("title", ""))
            headers = [html_escape(h) for h in el.get("headers", [])]
            rows = el.get("rows", [])
            thead = "" if not headers else f"<thead><tr>{''.join([f'<th>{_inline_to_html(h)}</th>' for h in headers])}</tr></thead>"
            tbody_rows = []
            for r in rows:
                tbody_rows.append(f"<tr>{''.join([f'<td>{_inline_to_html(html_escape(c))}</td>' for c in r])}</tr>")
            table_lines = ["<table>"]
            if thead:
                table_lines.append(indent_lines(thead, 1))
            table_lines.append("  <tbody>")
            if tbody_rows:
                table_lines.append(indent_lines("\n".join(tbody_rows), 2))
            table_lines.append("  </tbody>")
            table_lines.append("</table>")
            inner = "\n".join([f"<figcaption>{title}</figcaption>", indent_lines("\n".join(table_lines), 1)])
            return "<figure class=\"chart\" data-type=\"%s\" data-id=\"%s\">\n%s\n</figure>" % (
                chart_type,
                eid,
                indent_lines(inner, 1),
            )
        text = el.get("text") or el.get("content") or ""
        return f"<p data-id=\"{eid}\">{_inline_to_html(html_escape(text))}</p>"

    root_children = []
    section_stack = []

    def flush_top_section():
        if not section_stack:
            return
        sec = section_stack.pop()
        level = sec["level"]
        label = html_escape(sec.get("label", ""))
        sec_html = "\n".join(
            [f"<section data-level=\"{level}\" aria-label=\"{label}\">", indent_lines("\n".join(sec["children"]), 1), "</section>"]
        )
        if section_stack:
            section_stack[-1]["children"].append(sec_html)
        else:
            root_children.append(sec_html)

    def append_html(h: str):
        if section_stack:
            section_stack[-1]["children"].append(h)
        else:
            root_children.append(h)

    for el in elements:
        t = el.get("type")
        if t in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            level = int(t[1])
            while section_stack and section_stack[-1]["level"] >= level:
                flush_top_section()
            heading_text = el.get("text", "")
            heading_id = html_escape(el.get("id", ""))
            heading_html = f"<h{level} id=\"sec-h{level}-{heading_id}\" data-id=\"{heading_id}\">{_inline_to_html(html_escape(heading_text))}</h{level}>"
            section_stack.append({"level": level, "label": heading_text, "children": [heading_html]})
        else:
            append_html(el_to_html(el))

    while section_stack:
        flush_top_section()

    body_inner = "\n".join(root_children)
    doc_lines = [
        "<!DOCTYPE html>",
        "<html lang=\"zh-CN\">",
        "<head>",
        "  <meta charset=\"utf-8\"/>",
        "  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\"/>",
        f"  <title>{html_escape(doc_title)}</title>",
        "</head>",
        "<body>",
        "  <article>",
        indent_lines(body_inner, 2),
        "  </article>",
        "</body>",
        "</html>",
    ]
    return "\n".join(doc_lines)

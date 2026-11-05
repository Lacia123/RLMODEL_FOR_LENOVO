import re


_HEADING_LINE_RE = re.compile(r"^\s{0,3}(#{1,6})\s*(.*)$")
_MD_LINK_RE = re.compile(r"^\[([^\]]+)\]\(([^)]+)\)\s*$")
_LEADING_NUM_PUNCT_RE = re.compile(
    r"^\s*(?:"
    r"(?:\d{1,3}(?:\.\d{1,3})+)|"
    r"(?:\d{1,3})|"
    r"(?:[一二三四五六七八九十]{1,3})"
    r")\s*(?:[、\-:：]|[)）]|\.(?!\d))\s*"
)
_LEADING_DOTTED_NOSEP_RE = re.compile(r"^\s*\d{1,3}(?:\.\d{1,3})+\s*")
_LEADING_NUM_SPACE_RE = re.compile(
    r"^\s*(?:"
    r"(?:\d{1,3}(?:\.\d{1,3})+)|"
    r"(?:\d{1,3})"
    r")\s+"
)
_PAREN_NUM_RE = re.compile(r"^\s*[（(]\s*(\d{1,3}|[一二三四五六七八九十]{1,3})\s*[）)]\s*")
_PURE_INDEX_RE = re.compile(r"^\s*(?:\d{1,3}|[一二三四五六七八九十]{1,3}|[（(]\s*(?:\d{1,3}|[一二三四五六七八九十]{1,3})\s*[）)])\s*$")


def _strip_heading_prefix(text: str) -> str:
    t = (text or "").strip()
    if not t:
        return ""
    t2 = _PAREN_NUM_RE.sub("", t, count=1)
    if t2 != t:
        return t2.strip()
    t2 = _LEADING_NUM_PUNCT_RE.sub("", t, count=1)
    if t2 != t:
        return t2.strip()
    t2 = _LEADING_DOTTED_NOSEP_RE.sub("", t, count=1)
    if t2 != t:
        return t2.strip()
    t2 = _LEADING_NUM_SPACE_RE.sub("", t, count=1)
    return t2.strip()


def _is_pure_index(text: str) -> bool:
    return bool(_PURE_INDEX_RE.match((text or "").strip()))


def preprocess_markdown(md_text: str) -> str:
    if not md_text:
        return md_text
    out_lines: list[str] = []
    for line in md_text.splitlines():
        m = _HEADING_LINE_RE.match(line)
        if not m:
            out_lines.append(line)
            continue
        hashes, title = m.group(1), m.group(2)
        if _is_pure_index(title):
            continue
        cleaned = _strip_heading_prefix(title)
        if not cleaned:
            continue
        out_lines.append(f"{hashes} {cleaned}")
    return "\n".join(out_lines)


def preprocess_elements(elements: list[dict]) -> list[dict]:
    if not elements:
        return []
    out: list[dict] = []
    for el in elements:
        t = str(el.get("type", "") or "")
        # 兼容旧解析：残留 ul/ol + items[] → 拆成单项
        if t in {"ul", "ol"}:
            items = el.get("items")
            if not isinstance(items, list) or not items:
                raw = (el.get("content") or el.get("text") or "").strip()
                items = [ln.strip() for ln in raw.splitlines() if ln.strip()] if raw else []
            list_type = str(el.get("list_type") or t).lower()
            if list_type not in {"ul", "ol"}:
                list_type = t
            emitted = 0
            for it in items:
                text = str(it).strip() if it is not None else ""
                if not text:
                    continue
                emitted += 1
                m = _MD_LINK_RE.match(text)
                if m and text == m.group(0):
                    label, href = m.group(1), m.group(2).strip()
                    et = "film" if href.lower().startswith("ding:") else "button"
                    out.append({
                        "type": et,
                        "label": label,
                        "href": href,
                        "content": f"label:{label}, href:{href}",
                        "list_type": list_type,
                        "from_list": True,
                    })
                else:
                    out.append({
                        "type": "li",
                        "text": text,
                        "content": text,
                        "list_type": list_type,
                        "from_list": True,
                    })
            if emitted == 0:
                out.append(el)
            continue
        if isinstance(t, str) and t.startswith("h"):
            title = el.get("text", "")
            if _is_pure_index(title):
                continue
            cleaned = _strip_heading_prefix(title)
            if not cleaned:
                continue
            if cleaned != title:
                el = dict(el)
                el["text"] = cleaned
        out.append(el)
    return out


if __name__ == "__main__":
    md = "#### 3.2 需求完成情况分析\n"
    print("INPUT:")
    print(md.rstrip("\n"))
    print("OUTPUT:")
    print(preprocess_markdown(md).rstrip("\n"))

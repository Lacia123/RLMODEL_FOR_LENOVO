import re


_HEADING_LINE_RE = re.compile(r"^\s{0,3}(#{1,6})\s*(.*)$")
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
        t = el.get("type", "")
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

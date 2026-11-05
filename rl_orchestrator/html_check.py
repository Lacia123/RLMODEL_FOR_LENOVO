"""用 RL_env 返回的 HTML 检测：块内原始 element 是否出现在页面中。"""

from __future__ import annotations

import html as html_lib
import re
from dataclasses import dataclass, field
from typing import Any, Iterable

from .fill import FillResult

_TAG_RE = re.compile(r"<[^>]+>", re.S)
_SPACE_RE = re.compile(r"\s+")
_STYLE_SCRIPT_RE = re.compile(r"<(script|style)[^>]*>[\s\S]*?</\1>", re.I)
_ELLIPSIS_RE = re.compile(r"[…\.]+$")
_MD_MATH_RE = re.compile(r"\$\$[\s\S]*?\$\$|\$[^$]+\$|\\\([\s\S]*?\\\)|\\\[[\s\S]*?\\\]")
_MD_EMPH_RE = re.compile(r"[*_`]+")
_MD_IMG_RE = re.compile(r"!\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_MD_LINKED_IMG_RE = re.compile(
    r"\[!\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)\]\(([^)\s]+)\)"
)
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")


@dataclass
class ElementHtmlHit:
    """单个原始 element 对照 HTML 的结果。"""

    index: int
    type: str
    ok: bool
    found: list[str] = field(default_factory=list)  # 如 text / src / href
    missing: list[str] = field(default_factory=list)  # 缺失的 kind 与摘要
    preview: str = ""  # 用于报告的元素摘要


@dataclass
class HtmlCheckReport:
    """HTML 对照检测报告（以原始 element 为准）。"""

    ok: bool
    hard_errors: list[str] = field(default_factory=list)
    soft_warnings: list[str] = field(default_factory=list)
    found: list[str] = field(default_factory=list)  # 命中摘要 elem[i]:kind
    missing: list[str] = field(default_factory=list)  # 缺失摘要
    element_results: list[ElementHtmlHit] = field(default_factory=list)
    html_len: int = 0


def _strip_md_noise(text: str) -> str:
    """去掉公式/强调标记，便于与 KaTeX 渲染后的可见文本对照。"""
    t = _MD_MATH_RE.sub(" ", text or "")
    t = _MD_EMPH_RE.sub("", t)
    return _SPACE_RE.sub(" ", t).strip()


def _visible_text(raw_html: str) -> str:
    """去掉 script/style/标签后得到可见文本。"""
    cleaned = _STYLE_SCRIPT_RE.sub(" ", raw_html or "")
    cleaned = _TAG_RE.sub(" ", cleaned)
    cleaned = html_lib.unescape(cleaned)
    return _SPACE_RE.sub(" ", cleaned).strip()


def _norm_needle(text: str) -> str:
    """规范化待匹配针：反转义、压空白、去尾部省略号。"""
    t = html_lib.unescape((text or "").strip())
    t = _SPACE_RE.sub(" ", t)
    t = _ELLIPSIS_RE.sub("", t).strip()
    return t


def _prose_chunks(text: str) -> list[str]:
    """按公式切开，留下可与可见文本对照的散文片段。"""
    parts = _MD_MATH_RE.split(text or "")
    chunks: list[str] = []
    for p in parts:
        c = _SPACE_RE.sub(" ", _MD_EMPH_RE.sub("", p)).strip(" ,;:.-")
        if len(c) >= 8:
            chunks.append(c)
    return chunks


def _text_variants(text: str) -> list[str]:
    """生成若干用于匹配的文本变体（原文 / 散文片段）。"""
    base = _norm_needle(text)
    if not base:
        return []
    out: list[str] = [base[:80].rstrip() if len(base) > 80 else base]
    for chunk in _prose_chunks(base):
        if len(chunk) > 80:
            chunk = chunk[:80].rstrip()
        out.append(chunk)
    stripped = _strip_md_noise(base)
    if stripped:
        for sent in re.split(r"[.!?]\s+", stripped):
            s = sent.strip(" ,;:")
            if len(s) >= 8:
                out.append(s[:80])
        # 短文本整段也作为候选（标题/标签）
        if 1 <= len(stripped) < 8:
            out.append(stripped)
    elif 1 <= len(base) < 8:
        out.append(base)
    seen: set[str] = set()
    uniq: list[str] = []
    for v in out:
        key = v.lower()
        if key in seen or len(v) < 1:
            continue
        seen.add(key)
        uniq.append(v)
    return uniq


def _element_text(el: dict[str, Any]) -> str:
    """取 element 可用于对照的主文本。"""
    if str(el.get("type", "")) == "topology":
        return str(el.get("title") or el.get("text") or "").strip()
    return str(
        el.get("text") or el.get("content") or el.get("label") or el.get("alt") or el.get("title") or ""
    ).strip()


def _element_preview(el: dict[str, Any], *, limit: int = 60) -> str:
    """短摘要，便于报告阅读。"""
    t = _element_text(el).replace("\n", "\\n")
    bits: list[str] = []
    if t:
        bits.append(t if len(t) <= limit else t[: limit - 1] + "…")
    src = str(el.get("src") or "").strip()
    href = str(el.get("href") or "").strip()
    if src:
        bits.append(f"src={src if len(src) <= 40 else src[:39] + '…'}")
    if href:
        bits.append(f"href={href if len(href) <= 40 else href[:39] + '…'}")
    return " | ".join(bits) if bits else "(空)"


def _needles_for_element(el: dict[str, Any]) -> list[tuple[str, str]]:
    """从原始 element 抽出 [(kind, needle), ...]；kind=text|src|href。"""
    out: list[tuple[str, str]] = []
    src = str(el.get("src") or "").strip()
    href = str(el.get("href") or "").strip()
    text = _element_text(el)

    if src:
        out.append(("src", src))
    if href:
        out.append(("href", href))

    # 段落内嵌 Markdown 图 / 链接：也要能在 HTML 里找到
    if text:
        for m in _MD_LINKED_IMG_RE.finditer(text):
            if m.group(1):
                out.append(("src", m.group(1).strip()))
            if m.group(2):
                out.append(("href", m.group(2).strip()))
        for m in _MD_IMG_RE.finditer(text):
            if m.group(1):
                out.append(("src", m.group(1).strip()))
        for m in _MD_LINK_RE.finditer(text):
            # 跳过图片链接（上面已处理）
            if m.group(0).startswith("[!"):
                continue
            label = (m.group(1) or "").strip()
            link = (m.group(2) or "").strip()
            if label:
                for v in _text_variants(label):
                    out.append(("text", v))
            if link and not link.startswith("#"):
                out.append(("href", link))

        for v in _text_variants(text):
            out.append(("text", v))

    # 去重保序
    seen: set[tuple[str, str]] = set()
    uniq: list[tuple[str, str]] = []
    for item in out:
        key = (item[0], item[1].lower())
        if key in seen:
            continue
        seen.add(key)
        uniq.append(item)
    return uniq


def _hit_any(needles: list[str], *, visible_l: str, html_l: str) -> bool:
    return any(n.lower() in visible_l or n.lower() in html_l for n in needles)


def check_html_against_elements(
    html: str,
    elements: list[dict[str, Any]],
    *,
    min_html_len: int = 200,
) -> HtmlCheckReport:
    """对照块内原始 elements：每个元素的 text/src/href 是否出现在 HTML 中。"""
    hard: list[str] = []
    soft: list[str] = []
    found: list[str] = []
    missing: list[str] = []
    element_results: list[ElementHtmlHit] = []

    if not html or not str(html).strip():
        return HtmlCheckReport(ok=False, hard_errors=["empty_html"], html_len=0)

    html_s = str(html)
    html_len = len(html_s)
    if html_len < min_html_len:
        soft.append(f"short_html:{html_len}")

    visible = _visible_text(html_s)
    visible_l = visible.lower()
    html_l = html_s.lower()

    if not elements:
        soft.append("no_elements_to_check")
        return HtmlCheckReport(ok=True, soft_warnings=soft, html_len=html_len)

    for i, el in enumerate(elements):
        etype = str(el.get("type", "") or "")
        preview = _element_preview(el)
        needles = _needles_for_element(el)
        if not needles:
            soft.append(f"empty_element:[{i}]{etype}")
            element_results.append(
                ElementHtmlHit(
                    index=i,
                    type=etype,
                    ok=True,
                    found=[],
                    missing=[],
                    preview=preview,
                )
            )
            continue

        text_needles = [n for k, n in needles if k == "text"]
        other = [(k, n) for k, n in needles if k != "text"]
        hit_kinds: list[str] = []
        miss_parts: list[str] = []

        if text_needles:
            key = f"elem[{i}]:text"
            if _hit_any(text_needles, visible_l=visible_l, html_l=html_l):
                hit_kinds.append("text")
                found.append(key)
            else:
                detail = f"{key}:{text_needles[0][:60]}"
                miss_parts.append(f"text:{text_needles[0][:60]}")
                missing.append(detail)
                hard.append(f"missing_in_html:{detail}")

        # 同 kind 多条 needle（如多个 src）：任一命中即算该 kind 命中
        by_kind: dict[str, list[str]] = {}
        for kind, needle in other:
            by_kind.setdefault(kind, []).append(needle)
        for kind, ns in by_kind.items():
            key = f"elem[{i}]:{kind}"
            if any(n.lower() in html_l for n in ns):
                hit_kinds.append(kind)
                found.append(key)
            else:
                detail = f"{key}:{ns[0][:60]}"
                miss_parts.append(f"{kind}:{ns[0][:60]}")
                missing.append(detail)
                hard.append(f"missing_in_html:{detail}")

        element_results.append(
            ElementHtmlHit(
                index=i,
                type=etype,
                ok=len(miss_parts) == 0,
                found=hit_kinds,
                missing=miss_parts,
                preview=preview,
            )
        )

    return HtmlCheckReport(
        ok=len(hard) == 0,
        hard_errors=hard,
        soft_warnings=soft,
        found=found,
        missing=missing,
        element_results=element_results,
        html_len=html_len,
    )


def check_html_against_fill(
    html: str,
    fill: FillResult,
    *,
    min_html_len: int = 200,
) -> HtmlCheckReport:
    """兼容旧接口：把已填槽折成伪 element 再检测。

    新逻辑请优先用 ``check_html_against_elements``。
    """
    pseudo: list[dict[str, Any]] = []
    for s in fill.slots:
        el: dict[str, Any] = {"type": f"slot:{s.name}"}
        if s.text:
            el["text"] = s.text
        if s.src:
            el["src"] = s.src
        if s.href:
            el["href"] = s.href
        if s.alt:
            el["alt"] = s.alt
        pseudo.append(el)
    return check_html_against_elements(html, pseudo, min_html_len=min_html_len)


def check_markdown_render(
    markdown: str,
    elements: list[dict[str, Any]],
    *,
    fetch_html_fn=None,
    **fetch_kwargs,
) -> tuple[str, HtmlCheckReport]:
    """POST 渲染 + 按原始 elements 做 HTML 检测。返回 (html, report)。"""
    from .rl_env_client import fetch_html as _fetch

    fetcher = fetch_html_fn or _fetch
    html = fetcher(markdown, **fetch_kwargs)
    return html, check_html_against_elements(html, elements)


def summarize_checks(reports: Iterable[HtmlCheckReport]) -> dict[str, int]:
    """汇总多份 HtmlCheckReport 的 ok/fail/hard 计数。"""
    reps = list(reports)
    return {
        "n": len(reps),
        "ok": sum(1 for r in reps if r.ok),
        "fail": sum(1 for r in reps if not r.ok),
        "hard": sum(len(r.hard_errors) for r in reps),
        "missing_elems": sum(
            sum(1 for e in r.element_results if not e.ok) for r in reps
        ),
    }

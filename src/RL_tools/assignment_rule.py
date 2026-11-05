"""
文件说明:
- 规则版 Step3 分配模块，负责 group 文本/元素构建、文本匹配、weighted 匹配和 `group_lib` 构建。
- 该文件只关注规则推断，不负责模型预测。

输入:
- 分组结果、渲染序列、元素序列、XML card 数据。

输出:
- `assigned_tags`、`group_lib`、规则匹配所需的候选结构。

引用说明:
- 直接依赖: `card_xml.py`、`grouping.py`、`markdown_parser.py`、`runtime.py`。
- 主要被引用: `pipeline.py`、`run_rule.py`。
"""

from __future__ import annotations

import difflib
import json
import os
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .card_xml import TAG_RE, load_xml_cards, normalize_text, strip_card_tag_lines, strip_layout_lines
from .grouping import to_json_element
from .markdown_parser import markdown_to_elements
from .runtime import DEFAULT_XML_DIR, iter_xml_files


COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)


def similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    if a in b or b in a:
        return 1.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def build_group_chunks(rendering_mod, seq, grouped_result):
    # 仅提取“可分配 group 块”的文本切片（排除已固定 card 的片段），用于 text 相似度匹配。
    chunks = []
    p = 0
    for item in grouped_result:
        pattern, card_name = rendering_mod.item_to_pattern(item)
        s = rendering_mod.find_match_start(seq, p, pattern)
        if s > p:
            p = s
        chunk = []
        for k in range(len(pattern)):
            if p + k < len(seq):
                chunk.append(rendering_mod.parse_content_to_line(seq[p + k]))
        p += len(pattern)
        if isinstance(item, list) and card_name is None:
            chunks.append(chunk)
    return chunks


def build_group_elements(rendering_mod, type_seq, element_seq, grouped_result):
    # 与 build_group_chunks 对应，但保留结构化元素，供 weighted(type 序列)匹配使用。
    seq = [{"type": t} for t in type_seq]
    chunks = []
    p = 0
    for item in grouped_result:
        pattern, card_name = rendering_mod.item_to_pattern(item)
        s = rendering_mod.find_match_start(seq, p, pattern)
        if s > p:
            p = s
        chunk = []
        for k in range(len(pattern)):
            if p + k < len(element_seq):
                chunk.append(element_seq[p + k])
        p += len(pattern)
        if isinstance(item, list) and card_name is None:
            chunks.append(chunk)
    return chunks


def assign_cards_to_groups(group_chunks, xml_cards, window=6, threshold=0.18):
    # 文本匹配策略：按顺序在滑窗内找最相似 xml card，避免全局回溯导致错位。
    xml_texts = [normalize_text("\n".join(c["lines"])) for c in xml_cards]
    assignments = []
    j = 0
    for chunk in group_chunks:
        gtext = normalize_text("\n".join(chunk))
        best_score = 0.0
        best_k = None
        for k in range(j, min(j + window, len(xml_cards))):
            score = similarity(gtext, xml_texts[k])
            if score > best_score:
                best_score = score
                best_k = k
        if best_k is not None and best_score >= threshold:
            assignments.append(xml_cards[best_k]["tag"])
            j = best_k + 1
        else:
            assignments.append(None)
    return assignments


def _clean_text(text: Any) -> str:
    s = str(text or "")
    s = COMMENT_RE.sub("", s)
    s = s.replace("<br>", " ").replace("<br/>", " ").replace("<br />", " ")
    return s.strip()


def _is_noise_text(text: Any) -> bool:
    # 统一噪声判定，减少空白/分隔符对结构库与匹配结果的干扰。
    s = _clean_text(text)
    if not s:
        return True
    compact = re.sub(r"\s+", "", s).lower()
    return compact in {"", "-", "--", "---", "pagestart"}


def _should_filter_by_source_text(el_type: str) -> bool:
    return el_type not in {"image", "link", "button", "chart"}


def _extract_raw_text(el_type: str, el: Dict[str, Any], json_el: Dict[str, Any]) -> str:
    # 将不同元素类型归一到可比较文本；媒体/链接/图表使用可读的结构化串。
    if el_type in {"ul", "ol"}:
        return _clean_text("\n".join(el.get("items", []) or []))
    if el_type == "image":
        return _clean_text(f"alt:{el.get('alt', '')}, src:{el.get('src', '')}")
    if el_type in {"link", "button"}:
        return _clean_text(f"label:{el.get('label', '')}, href:{el.get('href', '')}")
    if el_type == "chart":
        chart_type = _clean_text(el.get("chart_type", ""))
        title = _clean_text(el.get("title", ""))
        content = _clean_text(el.get("content", "") or json_el.get("content", ""))
        if chart_type and title:
            chart_head = f"[chart:{chart_type}|{title}]"
        elif chart_type:
            chart_head = f"[chart:{chart_type}]"
        elif title:
            chart_head = f"[chart|{title}]"
        else:
            chart_head = "[chart]"
        return f"{chart_head}\n{content}".strip() if content else chart_head
    return _clean_text(el.get("text", "") or el.get("content", "") or json_el.get("content", ""))


def build_group_lib_candidates(group_lib_data: Dict[str, Any]):
    # 只从 type_only 构建候选，保证 weighted 匹配仅依赖结构序列，不受文本噪声影响。
    candidates: List[Dict[str, Any]] = []
    type_only = group_lib_data.get("type_only", {}) if isinstance(group_lib_data, dict) else {}
    for filename, groups in type_only.items():
        for idx, g in enumerate(groups):
            if not (isinstance(g, list) and len(g) == 2 and isinstance(g[0], list) and isinstance(g[1], list) and g[1]):
                continue
            types = [str(x) for x in g[0]]
            tag = str(g[1][0])
            candidates.append({"tag": tag, "types": types, "src_file": filename, "src_idx": idx})
    return candidates


def _levenshtein_distance(a: Sequence[str], b: Sequence[str]) -> int:
    n = len(a)
    m = len(b)
    if n == 0:
        return m
    if m == 0:
        return n
    dp = list(range(m + 1))
    for i in range(1, n + 1):
        prev_diag = dp[0]
        dp[0] = i
        for j in range(1, m + 1):
            tmp = dp[j]
            if a[i - 1] == b[j - 1]:
                dp[j] = prev_diag
            else:
                dp[j] = min(prev_diag, dp[j], dp[j - 1]) + 1
            prev_diag = tmp
    return dp[m]


def _type_sequence_similarity(a: Sequence[str], b: Sequence[str]) -> float:
    # 归一化编辑距离: 1.0 完全一致，0.0 完全不相似。
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    dist = _levenshtein_distance(a, b)
    denom = max(len(a), len(b), 1)
    return max(0.0, 1.0 - (dist / denom))


def assign_cards_to_groups_weighted_by_lib(group_elements, lib_candidates, threshold=0.18):
    # weighted 匹配：对每个 group 选择最相似候选 tag，并按阈值决定是否落空。
    if not lib_candidates:
        return [None for _ in group_elements]
    assignments = []
    for elems in group_elements:
        g_types = [str(el.get("type")) for el in (elems or []) if el.get("type")]
        best_score = -1.0
        best_k = None
        for k, cand in enumerate(lib_candidates):
            score = _type_sequence_similarity(g_types, cand["types"])
            if score > best_score:
                best_score = score
                best_k = k
        if best_k is not None and best_score >= threshold:
            assignments.append(lib_candidates[best_k]["tag"])
        else:
            assignments.append(None)
    return assignments


def get_group_lib(xml_dir: Optional[str] = None):
    # 从 XML 卡片库构建双视图:
    # - type_only: 仅结构序列，供 weighted 匹配
    # - with_raw_text: 结构+文本，供排查与人工核验
    def normalize_segment_lines(lines: List[str]) -> List[str]:
        out: List[str] = []
        prev_blank = False
        for line in lines:
            s = (line or "").rstrip()
            is_blank = s.strip() == ""
            if is_blank:
                if prev_blank:
                    continue
                prev_blank = True
                out.append("")
            else:
                prev_blank = False
                out.append(s)
        while out and out[0] == "":
            out.pop(0)
        while out and out[-1] == "":
            out.pop()
        return out

    def parse_xml_segments(xml_text: str):
        # 按 card-like 标签切分“卡片内/卡片外”段落，保留段级 tag 语义。
        def is_card_like(tag_name: str) -> bool:
            lower = (tag_name or "").lower()
            return lower.startswith("card:") or ("card" in lower)

        lines = strip_layout_lines(xml_text.splitlines())
        segments: List[Tuple[str, List[str]]] = []
        outside_buf: List[str] = []
        inside_buf: List[str] = []
        in_card = False
        card_tag = "none"
        depth = 0

        def flush_outside():
            nonlocal outside_buf
            cleaned = normalize_segment_lines(outside_buf)
            if cleaned:
                segments.append(("none", cleaned))
            outside_buf = []

        def flush_inside():
            nonlocal inside_buf, card_tag
            cleaned = normalize_segment_lines(inside_buf)
            if cleaned:
                segments.append((card_tag or "none", cleaned))
            inside_buf = []
            card_tag = "none"

        for line in lines:
            tags = TAG_RE.findall(line)
            if not in_card:
                opened = False
                for slash, name in tags:
                    if not slash and is_card_like(name):
                        flush_outside()
                        in_card = True
                        card_tag = name
                        inside_buf = [line]
                        depth = 0
                        for s, _ in tags:
                            depth += -1 if s else 1
                        if depth == 0:
                            flush_inside()
                            in_card = False
                        opened = True
                        break
                if not opened:
                    outside_buf.append(line)
            else:
                inside_buf.append(line)
                for s, _ in tags:
                    depth += -1 if s else 1
                if depth == 0:
                    flush_inside()
                    in_card = False
        if in_card and inside_buf:
            flush_inside()
        if outside_buf:
            flush_outside()
        return segments

    def segment_to_types(md_text: str) -> List[str]:
        # 段落 -> 元素类型序列（过滤噪声元素与空内容）。
        raw_elements = markdown_to_elements(md_text)
        type_seq: List[str] = []
        for el in raw_elements:
            el_type = el.get("type")
            if el_type in ["br", "newline", "hr"]:
                continue
            el_text = el.get("text", "") or el.get("content", "")
            if _should_filter_by_source_text(str(el_type or "")) and _is_noise_text(el_text):
                continue
            json_el = to_json_element(el)
            if _is_noise_text(json_el.get("content", "")):
                continue
            type_seq.append(json_el["type"])
        return type_seq

    def segment_to_type_text_items(md_text: str) -> List[Dict[str, str]]:
        # 段落 -> [{type, raw_text}]，用于构建可解释的 with_raw_text 视图。
        raw_elements = markdown_to_elements(md_text)
        items: List[Dict[str, str]] = []
        for el in raw_elements:
            el_type = el.get("type")
            if el_type in ["br", "newline", "hr"]:
                continue
            el_text = el.get("text", "") or el.get("content", "")
            if _should_filter_by_source_text(str(el_type or "")) and _is_noise_text(el_text):
                continue
            json_el = to_json_element(el)
            raw_text = _extract_raw_text(str(el_type or ""), el, json_el)
            if _is_noise_text(raw_text):
                continue
            items.append({"type": json_el["type"], "raw_text": raw_text})
        return items

    group_lib = {}
    group_lib_with_text = {}
    use_xml_dir = xml_dir or DEFAULT_XML_DIR
    for path in sorted(iter_xml_files(use_xml_dir)):
        filename = os.path.basename(path)
        with open(path, "r", encoding="utf-8") as f:
            xml_text = f.read()
        file_groups = []
        file_groups_with_text = []
        for tag, seg_lines in parse_xml_segments(xml_text):
            lines = strip_card_tag_lines(seg_lines) if tag != "none" else seg_lines
            lines = normalize_segment_lines(lines)
            md_text = "\n".join(lines).strip()
            if not md_text:
                continue
            types = segment_to_types(md_text)
            if not types:
                continue
            file_groups.append([types, [tag]])
            items = segment_to_type_text_items(md_text)
            file_groups_with_text.append([items, [tag]])
        group_lib[filename] = file_groups
        group_lib_with_text[filename] = file_groups_with_text
    return {"type_only": group_lib, "with_raw_text": group_lib_with_text}


def dump_group_lib(out_path: str, xml_dir: Optional[str] = None):
    # 固化 group_lib 到 JSON，便于复用和离线排查。
    data = get_group_lib(xml_dir)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return out_path

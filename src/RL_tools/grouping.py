"""
文件说明:
- Step1/2 核心算法模块，负责元素标准化、固定卡片识别、重复结构检测和主题分组。
- 该文件承接旧 `test.py` 的关键算法，现已作为 `tools2` 自身实现独立运行。

输入:
- 原始解析元素或标准化后的 `type_seq` / `element_seq`。

输出:
- `to_json_element()` 产出标准元素。
- `run_grouping_pipeline()` 产出 `fixed_seq`、`step1_seq`、`step2_seq` 等中间结果。

引用说明:
- 直接依赖: `re`。
- 主要被引用: `parser.py`、`pipeline.py`、`rendering.py`。
"""

from __future__ import annotations

import re
from typing import Any, Dict


def to_json_element(el):
    """将原始解析元素标准化为分组阶段使用的统一结构。"""
    el_type = el.get("type")
    content = ""
    extra = {}

    if el_type in ["h1", "h2", "h3", "h4", "h5", "h6", "paragraph", "quote", "code", "icon"]:
        content = el.get("text", "") or el.get("content", "")
    if el_type == "paragraph":
        text = content.strip()
        if re.fullmatch(r"\*\*[^*\n]+\*\*", text):
            return {"type": "focus_paragraph", "content": text}
        text_no_space = re.sub(r"\s+", "", text)
        if len(text_no_space) > 120:
            return {"type": "long_p", "content": text}
        if re.fullmatch(r"https?://\S+", text):
            return {"type": "link", "content": f"label:{text}, href:{text}", "label": text, "href": text}
    elif el_type in ["ul", "ol"]:
        items = el.get("items", [])
        content = "\n".join(items)
        extra["items"] = items
    elif el_type == "image":
        alt = el.get("alt", "")
        src = el.get("src", "")
        content = f"alt:{alt}, src:{src}"
        extra["alt"] = alt
        extra["src"] = src
    elif el_type in ["link", "button"]:
        label = el.get("label", "")
        href = el.get("href", "")
        content = f"label:{label}, href:{href}"
        extra["label"] = label
        extra["href"] = href
    elif el_type == "table":
        content = el.get("content", "")
        extra["headers"] = el.get("headers", [])
        extra["rows"] = el.get("rows", [])
    elif el_type == "chart":
        content = el.get("content", "")
        extra["chart_type"] = el.get("chart_type", "")
        extra["title"] = el.get("title", "")
        extra["headers"] = el.get("headers", [])
        extra["rows"] = el.get("rows", [])
    elif el_type == "math":
        content = el.get("content", "")
    elif el_type == "code":
        extra["language"] = el.get("language", "")

    result = {"type": el_type, "content": content}
    result.update(extra)
    return result


def chongfujiance(type_seq, len_seq=None, len_tol=2, min_len=3, max_len=15):
    """检测并折叠重复结构片段。

    说明:
    - 通过滑动窗口在不同片段长度 L 下寻找连续重复模式。
    - 识别到重复后，把每个重复段收敛为同一 pattern 的副本，便于后续主题分组。
    """
    n = len(type_seq)
    if len_seq is None or len(len_seq) != n:
        len_seq = [0] * n

    def get_type_token(item):
        # item 可能是普通 token，也可能是 [segment, [card_type]] 的卡片结构。
        if isinstance(item, str):
            return item
        # 设计约束：step1 后半不应再折叠“已打包固定卡片”。
        # 因此卡片结构在重复检测中一律视为不可参与 token（None）。
        return None

    def segment_match(tokens, lens, start, pattern_tokens, pattern_lens, L):
        # token 类型和近似长度都匹配，才视为同一重复段。
        if start + L > len(tokens):
            return False
        for k in range(L):
            if tokens[start + k] != pattern_tokens[k]:
                return False
            if abs(lens[start + k] - pattern_lens[k]) > len_tol:
                return False
        return True

    def pass_by_window(seq_items, seq_lens, L):
        # 单次窗口扫描：在固定 L 下做“重复段收敛”。
        tokens = [get_type_token(item) for item in seq_items]
        out_items = []
        out_lens = []
        i = 0
        m = len(seq_items)
        while i < m:
            if i + 2 * L > m:
                out_items.append(seq_items[i])
                out_lens.append(seq_lens[i])
                i += 1
                continue
            if tokens[i] in [None, "card:highlight"]:
                # 高亮卡片或未知结构不参与重复折叠，避免误合并。
                out_items.append(seq_items[i])
                out_lens.append(seq_lens[i])
                i += 1
                continue
            pattern_tokens = tokens[i : i + L]
            pattern_lens = seq_lens[i : i + L]
            if None in pattern_tokens or "card:highlight" in pattern_tokens:
                out_items.append(seq_items[i])
                out_lens.append(seq_lens[i])
                i += 1
                continue
            if L == 2 and pattern_tokens[0] == pattern_tokens[1]:
                # 避免 L=2 时出现 AB 退化成 AA 的误判。
                out_items.append(seq_items[i])
                out_lens.append(seq_lens[i])
                i += 1
                continue
            repeat = 1
            j = i + L
            while j + L <= m and segment_match(tokens, seq_lens, j, pattern_tokens, pattern_lens, L):
                repeat += 1
                j += L
            if repeat >= 2:
                pattern = seq_items[i : i + L]
                pattern_total_len = sum(pattern_lens)
                for _ in range(repeat):
                    out_items.append(pattern.copy())
                    out_lens.append(pattern_total_len)
                i = j
            else:
                out_items.append(seq_items[i])
                out_lens.append(seq_lens[i])
                i += 1
        return out_items, out_lens

    seq_items = type_seq[:]
    seq_lens = len_seq[:]
    for L in range(max_len, min_len - 1, -1):
        if len(seq_items) < 2 * L:
            continue
        seq_items, seq_lens = pass_by_window(seq_items, seq_lens, L)
    return seq_items


def zhuiti_fenzu(split_seq):
    """按照内容类型规则做主题分组。

    输入序列中可能混有“普通 token”和“已打包卡片(list)”，其中卡片保持原子性。
    """
    def token_type(token):
        if not isinstance(token, str):
            return "text"
        t = token.strip().lower()
        if re.fullmatch(r"h[1-6]", t):
            return "header"
        if t in ["ul", "ol", "list"]:
            return "list"
        if t == "table":
            return "table"
        if t in ["code", "code_fence"]:
            return "code"
        if t == "chart":
            return "chart"
        if t == "quote":
            return "quote"
        if t == "empty":
            return "empty"
        return "text"

    def split_by_rules(segment):
        # 仅对普通 token 段进行规则切分。
        if not segment:
            return []
        groups = []
        current = []
        in_table_block = False
        last_type = None
        current_nonempty = 0

        def flush_current():
            nonlocal current, current_nonempty
            if current:
                groups.append(current)
            current = []
            current_nonempty = 0

        for token in segment:
            ttype = token_type(token)
            if ttype == "header":
                # 标题天然作为新主题起点。
                flush_current()
                current.append(token)
                current_nonempty = 1
                last_type = "header"
                in_table_block = False
                continue
            if ttype == "code":
                # 代码块通常独立成段，减少与上下文语义混叠。
                if current and last_type not in ["header", "empty"]:
                    flush_current()
                current.append(token)
                current_nonempty += 1
                last_type = "code_block"
                continue
            if ttype == "table":
                # 表格进入“连续表格块”模式，直到遇到非表格内容再切段。
                if not in_table_block:
                    if current and last_type not in ["header", "chart"]:
                        flush_current()
                    in_table_block = True
                current.append(token)
                current_nonempty += 1
                last_type = "table"
                continue
            if in_table_block and ttype not in ["table", "empty"]:
                flush_current()
                in_table_block = False
                current.append(token)
                current_nonempty += 1
                last_type = ttype
                continue
            if current and ttype != "empty" and not in_table_block:
                should_split = False
                if last_type == "text" and ttype == "list":
                    should_split = True
                elif last_type in ["list", "text"] and ttype == "quote":
                    should_split = True
                elif last_type == "text" and ttype == "chart":
                    should_split = True
                if should_split and current_nonempty >= 3:
                    # 当前段已具备最小信息量时，才执行结构性切分。
                    flush_current()
            if not current and ttype == "empty":
                continue
            current.append(token)
            if ttype != "empty":
                current_nonempty += 1
                last_type = ttype
        if current:
            groups.append(current)
        return groups

    result = []
    buffer = []

    def flush_buffer():
        nonlocal buffer
        if not buffer:
            return
        for g in split_by_rules(buffer):
            result.append(g)
        buffer = []

    for item in split_seq:
        if isinstance(item, list):
            flush_buffer()
            result.append(item)
        else:
            buffer.append(item)
    flush_buffer()
    return result


def _is_card_pack(item) -> bool:
    return (
        isinstance(item, list)
        and len(item) == 2
        and isinstance(item[0], list)
        and isinstance(item[1], list)
        and len(item[1]) == 1
        and isinstance(item[1][0], str)
    )


def repeat_detect_within_step2_groups(
    step2_seq,
    len_tol: int = 100,
    repeat_min_len: int = 3,
    repeat_max_len: int = 15,
):
    """对 step2 每个普通 group 单独执行一次重复检测（仅组内）。

    当检测到重复块时，会把该 group 拆分为多个子 group：
    - 重复块（list 结构）单独成组；
    - 重复块之间的普通 token 也各自成组。
    """
    refined = []
    for item in step2_seq:
        # 固定卡片保持原子性，不做组内重复检测。
        if _is_card_pack(item):
            refined.append(item)
            continue
        if isinstance(item, list):
            detected = chongfujiance(
                item,
                len_seq=None,
                len_tol=len_tol,
                min_len=repeat_min_len,
                max_len=repeat_max_len,
            )
            has_repeat_block = any(isinstance(x, list) for x in detected)
            if not has_repeat_block:
                refined.append(detected)
                continue

            buf = []
            for tok in detected:
                if isinstance(tok, list):
                    if buf:
                        refined.append(buf)
                        buf = []
                    refined.append(tok)
                else:
                    buf.append(tok)
            if buf:
                refined.append(buf)
            continue
        refined.append(item)
    return refined


def Guding_type(type_seq, element_seq):
    """识别固定卡片模式并打包。

    返回:
    - result: 打包后的 token/card 序列
    - result_len: 与 result 对齐的长度权重，用于后续重复检测
    """
    result = []
    result_len = []
    n = len(type_seq)
    i = 0

    def pack(card_type, seg):
        # 统一卡片表示: [原始片段, [卡片类型]]。
        return [seg, [card_type]]

    def is_long_paragraph(el):
        if not isinstance(el, dict):
            return False
        if el.get("type") != "paragraph":
            return False
        text = (el.get("content", "") or "").strip()
        text_no_space = re.sub(r"\s+", "", text)
        return len(text_no_space) >= 120

    def is_strict_percent_h4(idx):
        # 仅当 h4 文本严格是百分数字符串时，判定为“百分比标题”。
        if idx < 0 or idx >= n or idx >= len(element_seq):
            return False
        if type_seq[idx] != "h4":
            return False
        el = element_seq[idx]
        if not isinstance(el, dict):
            return False
        text = (el.get("content", "") or "").strip()
        text = re.sub(r"^\*\*|\*\*$", "", text).strip()
        return re.fullmatch(r"[+-]?\d+(?:\.\d+)?%", text) is not None

    def element_len(el):
        # 长度权重用于重复检测的“近似语义长度”对齐。
        if not isinstance(el, dict):
            return 1
        if el.get("type") == "long_p":
            return 1
        if el.get("type") not in ["paragraph", "focus_paragraph"]:
            return 1
        text = (el.get("content", "") or "").strip()
        if el.get("type") == "focus_paragraph":
            text = re.sub(r"^\*\*|\*\*$", "", text).strip()
        text_no_space = re.sub(r"\s+", "", text)
        return max(1, len(text_no_space))

    source_len = [element_len(el) for el in element_seq]

    while i < n:
        if i + 1 < n and type_seq[i] == "h3" and type_seq[i + 1] == "h4":
            # 识别 h3+h4(+paragraph) 的连续百分比卡片结构。
            groups = []
            group_lens = []
            j = i
            while j + 1 < n and type_seq[j] == "h3" and type_seq[j + 1] == "h4":
                if j + 2 < n and type_seq[j + 2] == "paragraph":
                    groups.append(type_seq[j : j + 3])
                    group_lens.append(source_len[j : j + 3])
                    j += 3
                    continue
                if is_strict_percent_h4(j + 1):
                    groups.append(type_seq[j : j + 2])
                    group_lens.append(source_len[j : j + 2])
                    j += 2
                    continue
                break
            if groups:
                if len(groups) > 4:
                    # 当分组过多时拆分为多个卡片，降低单卡片过长风险。
                    for idx, g in enumerate(groups):
                        result.append(pack("card:headerPrecentCardExpe", g))
                        result_len.append(sum(group_lens[idx]))
                else:
                    merged = []
                    merged_len = []
                    for idx, g in enumerate(groups):
                        merged.extend(g)
                        merged_len.extend(group_lens[idx])
                    result.append(pack("card:headerPrecentCardExpe", merged))
                    result_len.append(sum(merged_len))
                i = j
                continue

        if i + 1 < n and type_seq[i] == "focus_paragraph" and type_seq[i + 1] == "long_p":
            result.append(pack("card:focusLongParagraph", type_seq[i : i + 2]))
            result_len.append(sum(source_len[i : i + 2]))
            i += 2
            continue

        if type_seq[i] == "chart":
            j = i
            while j < n and type_seq[j] == "chart":
                j += 1
            if j - i >= 2:
                result.append(pack("card:headerCard", type_seq[i:j]))
                result_len.append(sum(source_len[i:j]))
            else:
                result.append(type_seq[i])
                result_len.append(source_len[i])
            i = j
            continue

        if i + 2 < n and type_seq[i] == "h2" and type_seq[i + 1] == "h3" and type_seq[i + 2] == "paragraph":
            result.append(pack("card:minimalistChartCard", type_seq[i : i + 3]))
            result_len.append(sum(source_len[i : i + 3]))
            i += 3
            continue

        if (
            i + 1 < n
            and type_seq[i] == "h2"
            and type_seq[i + 1] == "paragraph"
            and i + 1 < len(element_seq)
            and is_long_paragraph(element_seq[i + 1])
        ):
            result.append(pack("card:highlight", type_seq[i : i + 2]))
            result_len.append(sum(source_len[i : i + 2]))
            i += 2
            continue

        result.append(type_seq[i])
        result_len.append(source_len[i])
        i += 1

    return result, result_len


def run_grouping_pipeline(
    type_seq,
    element_seq,
    len_tol: int = 100,
    repeat_min_len: int = 3,
    repeat_max_len: int = 15,
    enable_step2_5: bool = False,
    step2_repeat_len_tol: int = 100,
    step2_repeat_min_len: int = 3,
    step2_repeat_max_len: int = 15,
) -> Dict[str, Any]:
    """分组主流程: 固定卡片识别 -> 重复结构检测 -> 主题分组。"""
    fixed_seq, fixed_len_seq = Guding_type(type_seq, element_seq)
    step1_seq = chongfujiance(
        fixed_seq,
        fixed_len_seq,
        len_tol=len_tol,
        min_len=repeat_min_len,
        max_len=repeat_max_len,
    )
    step2_raw_seq = zhuiti_fenzu(step1_seq)
    if enable_step2_5:
        step2_5_seq = repeat_detect_within_step2_groups(
            step2_raw_seq,
            len_tol=step2_repeat_len_tol,
            repeat_min_len=step2_repeat_min_len,
            repeat_max_len=step2_repeat_max_len,
        )
    else:
        step2_5_seq = step2_raw_seq
    return {
        "type_seq": type_seq,
        "element_seq": element_seq,
        "fixed_seq": fixed_seq,
        "fixed_len_seq": fixed_len_seq,
        "step1_seq": step1_seq,
        "step2_raw_seq": step2_raw_seq,
        "step2_5_seq": step2_5_seq,
        # 兼容现有调用，step2_seq 默认指向 step2.5 结果（含组内重复检测拆分）。
        "step2_seq": step2_5_seq,
    }

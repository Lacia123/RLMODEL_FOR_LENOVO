"""
用 tools2 规则分组得到 step2，再还原每个 group 在 element_seq 上的起点下标。
"""

from __future__ import annotations

from typing import Any, Dict, List

from tools2 import rendering
from tools2.grouping import run_grouping_pipeline as run_grouping_core


def group_start_indices_from_step2(
    type_seq: List[str],
    element_seq: List[Dict[str, Any]],
    step2_seq: List[Any],
) -> List[int]:
    """将 step2 分组结果映射回 element 轴上的 group 起点下标。"""
    seq = [{"type": t} for t in type_seq]
    p = 0
    starts: List[int] = []
    for item in step2_seq:
        pattern, card_name = rendering.item_to_pattern(item)
        s = rendering.find_match_start(seq, p, pattern)
        if s > p:
            p = s
        if isinstance(item, list) and card_name is None:
            starts.append(p)
        p += len(pattern)
    return starts


def boundary_vector_from_starts(n: int, starts: List[int]) -> List[int]:
    """把起点下标列表转换为边界向量。"""
    y = [0] * n
    for s in starts:
        if 0 <= s < n:
            y[s] = 1
    if n and y[0] == 0:
        y[0] = 1
    return y


def rule_step2_boundaries(
    type_seq: List[str],
    element_seq: List[Dict[str, Any]],
    *,
    len_tol: int = 100,
    repeat_min_len: int = 3,
    repeat_max_len: int = 15,
) -> List[int]:
    """调用规则分组并导出同口径边界向量。"""
    out = run_grouping_core(
        type_seq,
        element_seq,
        len_tol=len_tol,
        repeat_min_len=repeat_min_len,
        repeat_max_len=repeat_max_len,
    )
    step2 = out["step2_seq"]
    starts = group_start_indices_from_step2(type_seq, element_seq, step2)
    return boundary_vector_from_starts(len(element_seq), starts)

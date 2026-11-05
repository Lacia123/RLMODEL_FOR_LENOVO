"""
文件说明:
- 直接接收 Markdown 字符串，按 tools2 的 step1/step2/step3 流程返回 step3 结果。
- 仅返回内存中的结果，不写入任何文件。

输入:
- markdown_text: 原始 Markdown 文本字符串。
- xml_dir/model_path: 模型加载与训练所需路径（可选）。
- len_tol/repeat_*: 分组参数。

输出:
- 返回 step3 Markdown 字符串（带 card 标签）。
"""

from __future__ import annotations

if __package__ in {None, ""}:
    import os
    import sys

    sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from RL_tools import markdown_parser, rendering
    from RL_tools.assignment_model import load_or_train_model, predict_tags_by_model
    from RL_tools.assignment_rule import build_group_elements
    from RL_tools.grouping import run_grouping_pipeline as _run_grouping_pipeline
    from RL_tools.grouping import to_json_element
    from RL_tools.parser import build_sequences_from_text
else:
    from . import markdown_parser, rendering
    from .assignment_model import load_or_train_model, predict_tags_by_model
    from .assignment_rule import build_group_elements
    from .grouping import run_grouping_pipeline as _run_grouping_pipeline
    from .grouping import to_json_element
    from .parser import build_sequences_from_text


def _build_render_seq_from_text(markdown_text: str):
    raw_elements = markdown_parser.markdown_to_elements(markdown_text)
    seq = []
    for el in raw_elements:
        el_type = el.get("type")
        if el_type in ["br", "newline", "hr"]:
            continue
        el_text = (el.get("text", "") or el.get("content", "")).strip()
        if el_text == "---":
            continue
        json_el = to_json_element(el)
        seq.append({"type": json_el["type"], "markdown": rendering.raw_to_markdown_block(el, json_el)})
    return seq


def export_step3_from_markdown(
    markdown_text: str,
    xml_dir: str | None = None,
    model_path: str | None = None,
    len_tol: int = 100,
    repeat_min_len: int = 3,
    repeat_max_len: int = 15,
    enable_step2_5: bool = True,
    step2_repeat_len_tol: int = 100,
    step2_repeat_min_len: int = 3,
    step2_repeat_max_len: int = 15,
) -> str:
    """
    输入 Markdown 字符串，返回 step3 Markdown 字符串（不写文件）。
    """
    markdown_text = markdown_text or ""
    type_seq, element_seq = build_sequences_from_text(markdown_text)
    grouped = _run_grouping_pipeline(
        type_seq,
        element_seq,
        len_tol=len_tol,
        repeat_min_len=repeat_min_len,
        repeat_max_len=repeat_max_len,
        enable_step2_5=enable_step2_5,
        step2_repeat_len_tol=step2_repeat_len_tol,
        step2_repeat_min_len=step2_repeat_min_len,
        step2_repeat_max_len=step2_repeat_max_len,
    )
    render_seq = _build_render_seq_from_text(markdown_text)
    model = load_or_train_model(xml_dir=xml_dir, model_path=model_path)
    group_elements = build_group_elements(rendering, grouped["type_seq"], grouped["element_seq"], grouped["step2_seq"])
    assigned_tags = predict_tags_by_model(group_elements, model)
    return rendering.render_with_assignments(render_seq, grouped["step2_seq"], assigned_tags)


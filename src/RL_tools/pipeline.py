"""
文件说明:
- `tools2` 统一主编排模块，串联 step1/step2/step3 的核心流程。
- 对外提供 rule、model、导出三类稳定入口函数，是 `tools2` 的主服务面。

输入:
- Markdown 输入目录、XML card 目录、模型路径、输出目录、分组参数等。

输出:
- 各阶段 Markdown 产物路径列表，以及 `group_lib.json` 等中间文件。

引用说明:
- 直接依赖: `parser.py`、`grouping.py`、`rendering.py`、`card_xml.py`、`assignment_rule.py`、`assignment_model.py`、`runtime.py`。
- 主要被引用: `run_rule.py`、`run_model.py`、`export_steps.py`、外部 Python 调用。
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict

if __package__ in {None, ""}:
    import sys

    sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from RL_tools import rendering
    from RL_tools.assignment_model import load_or_train_model, predict_tags_by_model
    from RL_tools.assignment_rule import (
        assign_cards_to_groups,
        assign_cards_to_groups_weighted_by_lib,
        build_group_chunks,
        build_group_elements,
        build_group_lib_candidates,
        dump_group_lib,
        get_group_lib,
    )
    from RL_tools.card_xml import load_xml_cards
    from RL_tools.grouping import run_grouping_pipeline as _run_grouping_pipeline
    from RL_tools.parser import build_sequences
    from RL_tools.runtime import (
        DEFAULT_INPUT_DIR,
        DEFAULT_TEMP_DIR,
        DEFAULT_XML_DIR,
        ensure_dir,
        list_md_files,
    )
else:
    from . import rendering
    from .assignment_model import load_or_train_model, predict_tags_by_model
    from .assignment_rule import (
        assign_cards_to_groups,
        assign_cards_to_groups_weighted_by_lib,
        build_group_chunks,
        build_group_elements,
        build_group_lib_candidates,
        dump_group_lib,
        get_group_lib,
    )
    from .card_xml import load_xml_cards
    from .grouping import run_grouping_pipeline as _run_grouping_pipeline
    from .parser import build_sequences
    from .runtime import DEFAULT_INPUT_DIR, DEFAULT_TEMP_DIR, DEFAULT_XML_DIR, ensure_dir, list_md_files


DEFAULT_RULE_OUT_DIR = os.path.join(DEFAULT_TEMP_DIR, "md_step3_rule")
DEFAULT_MODEL_OUT_DIR = os.path.join(DEFAULT_TEMP_DIR, "md_step3_model")
DEFAULT_RULE_BLOCKS_OUT_DIR = os.path.join(DEFAULT_TEMP_DIR, "md_step3_rule_blocks")
DEFAULT_MODEL_BLOCKS_OUT_DIR = os.path.join(DEFAULT_TEMP_DIR, "md_step3_model_blocks")
DEFAULT_EXPORT_STEP1_DIR = os.path.join(DEFAULT_TEMP_DIR, "md_step1")
DEFAULT_EXPORT_STEP2_DIR = os.path.join(DEFAULT_TEMP_DIR, "md_step2")
DEFAULT_EXPORT_STEP25_DIR = os.path.join(DEFAULT_TEMP_DIR, "md_step2_5")
DEFAULT_EXPORT_STEP3_DIR = os.path.join(DEFAULT_TEMP_DIR, "md_step3")
DEFAULT_EXPORT_STEP3_BLOCKS_DIR = os.path.join(DEFAULT_TEMP_DIR, "md_step3_blocks")
DEFAULT_GROUP_LIB_PATH = os.path.join(DEFAULT_TEMP_DIR, "group_lib.json")


def run_grouping_pipeline(
    file_path: str,
    len_tol: int = 100,
    repeat_min_len: int = 3,
    repeat_max_len: int = 15,
    enable_step2_5: bool = True,
    step2_repeat_len_tol: int = 100,
    step2_repeat_min_len: int = 3,
    step2_repeat_max_len: int = 15,
) -> Dict[str, Any]:
    type_seq, element_seq = build_sequences(file_path)
    result = _run_grouping_pipeline(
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
    result["render_seq"] = rendering.build_render_seq(file_path)
    return result


def run_rule_pipeline(
    input_dir: str = DEFAULT_INPUT_DIR,
    xml_dir: str = DEFAULT_XML_DIR,
    out_dir: str = DEFAULT_RULE_OUT_DIR,
    len_tol: int = 100,
    repeat_min_len: int = 3,
    repeat_max_len: int = 15,
    enable_step2_5: bool = True,
    step2_repeat_len_tol: int = 100,
    step2_repeat_min_len: int = 3,
    step2_repeat_max_len: int = 15,
    mode: str = "weighted",
    text_window: int = 13,
    text_threshold: float = 0.001,
    weighted_threshold: float = 0.001,
    dump_group_lib_only: bool = False,
    export_step3_blocks: bool = False,
    blocks_out_dir: str | None = None,
):
    input_dir = input_dir or DEFAULT_INPUT_DIR
    xml_dir = xml_dir or DEFAULT_XML_DIR
    out_dir = out_dir or DEFAULT_RULE_OUT_DIR
    if dump_group_lib_only:
        return [dump_group_lib(DEFAULT_GROUP_LIB_PATH, xml_dir)]

    ensure_dir(out_dir)
    if export_step3_blocks:
        blocks_out_dir = blocks_out_dir or DEFAULT_RULE_BLOCKS_OUT_DIR
        ensure_dir(blocks_out_dir)
    if mode not in {"text", "weighted"}:
        raise ValueError(f"invalid mode: {mode}")

    group_lib_data = get_group_lib(xml_dir)
    lib_candidates = build_group_lib_candidates(group_lib_data)
    if not lib_candidates and mode == "weighted":
        raise SystemExit(f"group_lib_empty: {xml_dir}")

    xml_cards = load_xml_cards(xml_dir) if mode == "text" else []
    outputs = []
    for filename in sorted(list_md_files(input_dir)):
        input_file = os.path.join(input_dir, filename)
        grouped = run_grouping_pipeline(
            input_file,
            len_tol=len_tol,
            repeat_min_len=repeat_min_len,
            repeat_max_len=repeat_max_len,
            enable_step2_5=enable_step2_5,
            step2_repeat_len_tol=step2_repeat_len_tol,
            step2_repeat_min_len=step2_repeat_min_len,
            step2_repeat_max_len=step2_repeat_max_len,
        )
        render_seq = grouped["render_seq"]
        group_chunks = build_group_chunks(rendering, render_seq, grouped["step2_seq"])
        if mode == "text":
            assigned_tags = assign_cards_to_groups(
                group_chunks,
                xml_cards,
                window=text_window,
                threshold=text_threshold,
            )
        else:
            group_elements = build_group_elements(
                rendering, grouped["type_seq"], grouped["element_seq"], grouped["step2_seq"]
            )
            assigned_tags = assign_cards_to_groups_weighted_by_lib(
                group_elements,
                lib_candidates,
                threshold=weighted_threshold,
            )
        md3 = rendering.render_with_assignments(render_seq, grouped["step2_seq"], assigned_tags)
        out_path = os.path.join(out_dir, filename)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(md3)
        if export_step3_blocks:
            blocks_json = rendering.render_blocks_json(
                grouped["type_seq"], grouped["element_seq"], grouped["step2_seq"]
            )
            blocks_name = f"{os.path.splitext(filename)[0]}.json"
            blocks_path = os.path.join(blocks_out_dir, blocks_name)
            with open(blocks_path, "w", encoding="utf-8") as f:
                json.dump(blocks_json, f, ensure_ascii=False, indent=2)
        outputs.append(out_path)
    return outputs


def run_model_pipeline(
    input_dir: str = DEFAULT_INPUT_DIR,
    xml_dir: str | None = None,
    model_path: str | None = None,
    out_dir: str = DEFAULT_MODEL_OUT_DIR,
    len_tol: int = 100,
    repeat_min_len: int = 3,
    repeat_max_len: int = 15,
    enable_step2_5: bool = True,
    step2_repeat_len_tol: int = 100,
    step2_repeat_min_len: int = 3,
    step2_repeat_max_len: int = 15,
    export_step3_blocks: bool = False,
    blocks_out_dir: str | None = None,
):
    input_dir = input_dir or DEFAULT_INPUT_DIR
    out_dir = out_dir or DEFAULT_MODEL_OUT_DIR
    model = load_or_train_model(xml_dir=xml_dir, model_path=model_path)
    ensure_dir(out_dir)
    if export_step3_blocks:
        blocks_out_dir = blocks_out_dir or DEFAULT_MODEL_BLOCKS_OUT_DIR
        ensure_dir(blocks_out_dir)
    outputs = []
    for filename in sorted(list_md_files(input_dir)):
        input_file = os.path.join(input_dir, filename)
        grouped = run_grouping_pipeline(
            input_file,
            len_tol=len_tol,
            repeat_min_len=repeat_min_len,
            repeat_max_len=repeat_max_len,
            enable_step2_5=enable_step2_5,
            step2_repeat_len_tol=step2_repeat_len_tol,
            step2_repeat_min_len=step2_repeat_min_len,
            step2_repeat_max_len=step2_repeat_max_len,
        )
        render_seq = grouped["render_seq"]
        group_elements = build_group_elements(rendering, grouped["type_seq"], grouped["element_seq"], grouped["step2_seq"])
        assigned_tags = predict_tags_by_model(group_elements, model)
        md3 = rendering.render_with_assignments(render_seq, grouped["step2_seq"], assigned_tags)
        out_path = os.path.join(out_dir, filename)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(md3)
        if export_step3_blocks:
            blocks_json = rendering.render_blocks_json(
                grouped["type_seq"], grouped["element_seq"], grouped["step2_seq"]
            )
            blocks_name = f"{os.path.splitext(filename)[0]}.json"
            blocks_path = os.path.join(blocks_out_dir, blocks_name)
            with open(blocks_path, "w", encoding="utf-8") as f:
                json.dump(blocks_json, f, ensure_ascii=False, indent=2)
        outputs.append(out_path)
    return outputs


def export_step_outputs(
    input_dir: str = DEFAULT_INPUT_DIR,
    xml_dir: str | None = None,
    model_path: str | None = None,
    step1_dir: str = DEFAULT_EXPORT_STEP1_DIR,
    step2_dir: str = DEFAULT_EXPORT_STEP2_DIR,
    step25_dir: str = DEFAULT_EXPORT_STEP25_DIR,
    step3_dir: str = DEFAULT_EXPORT_STEP3_DIR,
    step3_blocks_dir: str | None = None,
    len_tol: int = 100,
    repeat_min_len: int = 3,
    repeat_max_len: int = 15,
    enable_step2_5: bool = True,
    step2_repeat_len_tol: int = 100,
    step2_repeat_min_len: int = 3,
    step2_repeat_max_len: int = 15,
):
    input_dir = input_dir or DEFAULT_INPUT_DIR
    step1_dir = step1_dir or DEFAULT_EXPORT_STEP1_DIR
    step2_dir = step2_dir or DEFAULT_EXPORT_STEP2_DIR
    step25_dir = step25_dir or DEFAULT_EXPORT_STEP25_DIR
    step3_dir = step3_dir or DEFAULT_EXPORT_STEP3_DIR
    step3_blocks_dir = step3_blocks_dir or DEFAULT_EXPORT_STEP3_BLOCKS_DIR
    model = load_or_train_model(xml_dir=xml_dir, model_path=model_path)
    ensure_dir(step1_dir)
    ensure_dir(step2_dir)
    ensure_dir(step25_dir)
    ensure_dir(step3_dir)
    ensure_dir(step3_blocks_dir)
    outputs = {"step1": [], "step2": [], "step2.5": [], "step3": [], "step3_blocks": []}

    for filename in sorted(list_md_files(input_dir)):
        input_file = os.path.join(input_dir, filename)
        grouped = run_grouping_pipeline(
            input_file,
            len_tol=len_tol,
            repeat_min_len=repeat_min_len,
            repeat_max_len=repeat_max_len,
            enable_step2_5=enable_step2_5,
            step2_repeat_len_tol=step2_repeat_len_tol,
            step2_repeat_min_len=step2_repeat_min_len,
            step2_repeat_max_len=step2_repeat_max_len,
        )
        render_seq = grouped["render_seq"]
        md1 = rendering.render_grouped_text(render_seq, grouped["step1_seq"])
        md2 = rendering.render_grouped_text(render_seq, grouped["step2_raw_seq"])
        md25 = rendering.render_grouped_text(render_seq, grouped["step2_5_seq"])
        group_elements = build_group_elements(rendering, grouped["type_seq"], grouped["element_seq"], grouped["step2_seq"])
        assigned_tags = predict_tags_by_model(group_elements, model)
        md3 = rendering.render_with_assignments(render_seq, grouped["step2_seq"], assigned_tags)
        blocks_json = rendering.render_blocks_json(grouped["type_seq"], grouped["element_seq"], grouped["step2_seq"])

        out1 = os.path.join(step1_dir, filename)
        out2 = os.path.join(step2_dir, filename)
        out25 = os.path.join(step25_dir, filename)
        out3 = os.path.join(step3_dir, filename)
        out3_blocks = os.path.join(step3_blocks_dir, f"{os.path.splitext(filename)[0]}.json")
        with open(out1, "w", encoding="utf-8") as f:
            f.write(md1)
        with open(out2, "w", encoding="utf-8") as f:
            f.write(md2)
        with open(out25, "w", encoding="utf-8") as f:
            f.write(md25)
        with open(out3, "w", encoding="utf-8") as f:
            f.write(md3)
        with open(out3_blocks, "w", encoding="utf-8") as f:
            json.dump(blocks_json, f, ensure_ascii=False, indent=2)
        outputs["step1"].append(out1)
        outputs["step2"].append(out2)
        outputs["step2.5"].append(out25)
        outputs["step3"].append(out3)
        outputs["step3_blocks"].append(out3_blocks)
    return outputs

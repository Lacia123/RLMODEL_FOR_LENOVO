"""
极简推理脚本：只走 `md_cut -> 模型预测 -> PSUIP 组装`。

目标：
- 不复用 `test_model.py` 中的批量评测 / fallback / 渲染截图等附加流程；
- 仅保留：
  1) `preprocess_markdown`
  2) `src_slab.tools.md_cut.cut_for_rl`
  3) `CardEnv2` + 已训练模型逐块 rollout
  4) 将预测结果按原顺序包成最终 PSUIP

说明：
- 这里不引入 RL_gpt 的 page/place/mode/fill 页面规划；
- 页面组装采用保守策略：把模型输出的组件按原顺序放进
  `<layout:root><layout:column alignItems="stretch">...</layout:column></layout:root>`；
- 若连续同类组件已被 `test_model._build_labeled_md_and_blocks_from_render_units()`
  自动包成 `layout:row`，则原样保留。
"""

from __future__ import annotations

import datetime
import glob
import json
import os
import sys
from typing import Dict, List


def _ensure_workspace_root_in_syspath() -> None:
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)


_ensure_workspace_root_in_syspath()

if __package__ in {None, ""}:
    from config import DATA_DIR as DEFAULT_DATA_DIR, DEVICE as DEFAULT_DEVICE, MODEL_SAVE_PATH
    from env import CARD_ACTION_LABELS
    from preprocess import preprocess_markdown
    from rollout import _prepare_block_elements
    from test_model import (
        _build_labeled_md_and_blocks_from_render_units,
        _build_model_output_tag,
        _find_latest_model,
        _load_model,
        _normalize_device_arg,
        _run_block_rollout,
        _sanitize_name,
        _set_seeds,
    )
else:
    from .config import DATA_DIR as DEFAULT_DATA_DIR, DEVICE as DEFAULT_DEVICE, MODEL_SAVE_PATH
    from .env import CARD_ACTION_LABELS
    from .preprocess import preprocess_markdown
    from .rollout import _prepare_block_elements
    from .test_model import (
        _build_labeled_md_and_blocks_from_render_units,
        _build_model_output_tag,
        _find_latest_model,
        _load_model,
        _normalize_device_arg,
        _run_block_rollout,
        _sanitize_name,
        _set_seeds,
    )

from src_slab.tools.md_cut import cut_for_rl


# =========================
# 运行配置
# =========================
TEST2_MODEL_PATH = ""
TEST2_DATA_DIR = DEFAULT_DATA_DIR
TEST2_OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "model_test2")
TEST2_DEVICE = "auto"
TEST2_DETERMINISTIC = True
TEST2_SEED = 0
# True 时会跳过 illegal/type_mismatch 元素再组 PSUIP；False 更接近模型原始输出。
TEST2_SKIP_ILLEGAL_ELEMENTS_IN_PSUIP = False


def _indent_lines(lines: List[str], level: int = 1) -> List[str]:
    prefix = "  " * level
    return [f"{prefix}{line}" if line else "" for line in lines]


def _wrap_labeled_md_as_psuip(labeled_md: str) -> str:
    body_lines = labeled_md.strip().splitlines() if labeled_md.strip() else []
    lines: List[str] = [
        "<layout:root>",
        '  <layout:column alignItems="stretch">',
        "",
    ]
    lines.extend(_indent_lines(body_lines, 2))
    if body_lines:
        lines.append("")
    lines.extend([
        "  </layout:column>",
        "</layout:root>",
    ])
    return "\n".join(lines).replace("\n\n\n", "\n\n").strip() + "\n"


def _collect_md_files(data_dir: str) -> List[str]:
    abs_path = os.path.abspath(str(data_dir))
    if os.path.isfile(abs_path):
        return [abs_path] if abs_path.lower().endswith(".md") else []
    if os.path.isdir(abs_path):
        return sorted(glob.glob(os.path.join(abs_path, "**", "*.md"), recursive=True))
    return []


def _run_single_file(model, device, md_path: str, deterministic: bool) -> Dict:
    with open(md_path, "r", encoding="utf-8") as f:
        raw_md_text = f.read()

    md_proc = preprocess_markdown(raw_md_text)
    rl_blocks = cut_for_rl(md_proc)
    file_flags_cache: Dict[str, object] = {}
    render_units: List[Dict] = []
    block_results: List[Dict] = []
    skipped_blocks = 0

    file_steps = 0
    file_reward = 0.0
    file_illegal = 0
    file_tm = 0

    for block_index, block in enumerate(rl_blocks):
        card_type = str(block.card_type).strip()
        if card_type not in CARD_ACTION_LABELS:
            skipped_blocks += 1
            continue

        elements, _ = _prepare_block_elements(
            block.block_text,
            file_flags_cache,
            elements=block.elements,
        )
        if not elements:
            skipped_blocks += 1
            continue

        block_result = _run_block_rollout(
            model=model,
            device=device,
            card_type=card_type,
            block_text=block.block_text,
            elements=elements,
            deterministic=deterministic,
        )
        block_result["block_index"] = int(block_index)
        block_result["md_cut_score"] = float(block.score)
        block_result["md_cut_reason"] = str(block.reason)

        block_results.append(block_result)
        render_units.append({"kind": "model_block", "block_result": block_result})
        file_steps += int(block_result["step_count"])
        file_reward += float(block_result["total_reward"])
        file_illegal += int(block_result["illegal_repeat_steps"])
        file_tm += int(block_result["type_mismatch_steps"])

    labeled_md, exported_blocks, _ = _build_labeled_md_and_blocks_from_render_units(
        render_units,
        skip_illegal_in_md=bool(TEST2_SKIP_ILLEGAL_ELEMENTS_IN_PSUIP),
        apply_image_label_fallback=False,
    )
    psuip_text = _wrap_labeled_md_as_psuip(labeled_md)

    return {
        "file": os.path.basename(md_path),
        "file_path": os.path.abspath(md_path),
        "block_count": len(exported_blocks),
        "step_count": int(file_steps),
        "total_reward": float(file_reward),
        "avg_reward": float(file_reward / file_steps) if file_steps > 0 else 0.0,
        "illegal_repeat_rate": float(file_illegal / file_steps) if file_steps > 0 else 0.0,
        "type_mismatch_rate": float(file_tm / file_steps) if file_steps > 0 else 0.0,
        "skipped_blocks": int(skipped_blocks),
        "blocks": exported_blocks,
        "labeled_md": labeled_md,
        "psuip_text": psuip_text,
    }


def test_model2(
    model_path: str,
    data_dir: str,
    output_dir: str,
    device,
    deterministic: bool,
) -> Dict:
    model = _load_model(model_path, device)
    md_files = _collect_md_files(data_dir)
    if not md_files:
        raise FileNotFoundError(f"未找到可测试的 .md 文件: {data_dir}")

    os.makedirs(output_dir, exist_ok=True)
    per_file_json_dir = os.path.join(output_dir, "per_file_json")
    per_file_psuip_dir = os.path.join(output_dir, "psuip")
    per_file_labeled_dir = os.path.join(output_dir, "labeled_md")
    os.makedirs(per_file_json_dir, exist_ok=True)
    os.makedirs(per_file_psuip_dir, exist_ok=True)
    os.makedirs(per_file_labeled_dir, exist_ok=True)

    details: List[Dict] = []
    grand_steps = 0
    grand_reward = 0.0
    grand_illegal = 0
    grand_tm = 0
    grand_skipped_blocks = 0

    for md_path in md_files:
        file_result = _run_single_file(
            model=model,
            device=device,
            md_path=md_path,
            deterministic=deterministic,
        )
        safe_stem = _sanitize_name(os.path.splitext(os.path.basename(md_path))[0])
        json_path = os.path.join(per_file_json_dir, f"{safe_stem}.result.json")
        psuip_path = os.path.join(per_file_psuip_dir, f"{safe_stem}.psuip.md")
        labeled_path = os.path.join(per_file_labeled_dir, f"{safe_stem}.labeled.md")

        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(file_result, f, ensure_ascii=False, indent=2)
        with open(psuip_path, "w", encoding="utf-8") as f:
            f.write(str(file_result["psuip_text"]))
        with open(labeled_path, "w", encoding="utf-8") as f:
            f.write(str(file_result["labeled_md"]))

        details.append(
            {
                **file_result,
                "per_file_json_path": os.path.abspath(json_path),
                "psuip_path": os.path.abspath(psuip_path),
                "labeled_md_path": os.path.abspath(labeled_path),
            }
        )

        grand_steps += int(file_result["step_count"])
        grand_reward += float(file_result["total_reward"])
        grand_illegal += int(round(file_result["illegal_repeat_rate"] * file_result["step_count"]))
        grand_tm += int(round(file_result["type_mismatch_rate"] * file_result["step_count"]))
        grand_skipped_blocks += int(file_result["skipped_blocks"])

    summary = {
        "model_path": os.path.abspath(model_path),
        "model_tag": _build_model_output_tag(model_path),
        "data_dir": os.path.abspath(data_dir),
        "output_dir": os.path.abspath(output_dir),
        "device": str(device),
        "deterministic": bool(deterministic),
        "tested_files": len(details),
        "grand_steps": int(grand_steps),
        "grand_total_reward": float(grand_reward),
        "grand_avg_reward": float(grand_reward / grand_steps) if grand_steps > 0 else 0.0,
        "grand_illegal_repeat_rate": float(grand_illegal / grand_steps) if grand_steps > 0 else 0.0,
        "grand_type_mismatch_rate": float(grand_tm / grand_steps) if grand_steps > 0 else 0.0,
        "skipped_blocks": int(grand_skipped_blocks),
        "per_file_json_dir": os.path.abspath(per_file_json_dir),
        "per_file_psuip_dir": os.path.abspath(per_file_psuip_dir),
        "per_file_labeled_md_dir": os.path.abspath(per_file_labeled_dir),
        "skip_illegal_elements_in_psuip": bool(TEST2_SKIP_ILLEGAL_ELEMENTS_IN_PSUIP),
    }

    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    summary_path = os.path.join(output_dir, f"summary_{ts}.json")
    details_path = os.path.join(output_dir, f"details_{ts}.json")
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    with open(details_path, "w", encoding="utf-8") as f:
        json.dump(details, f, ensure_ascii=False, indent=2)

    print("\n===== Test Model2 Summary =====")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Summary saved: {summary_path}")
    print(f"Details saved: {details_path}")
    return summary


def main() -> None:
    model_path = str(TEST2_MODEL_PATH).strip()
    if not model_path:
        model_path = _find_latest_model(MODEL_SAVE_PATH) or ""
    if not model_path or not os.path.isfile(model_path):
        raise FileNotFoundError(f"Model file not found: {model_path or MODEL_SAVE_PATH}")

    device = _normalize_device_arg(str(TEST2_DEVICE))
    _set_seeds(int(TEST2_SEED))
    model_tag = _build_model_output_tag(model_path)
    output_dir = os.path.join(str(TEST2_OUTPUT_DIR), model_tag)
    test_model2(
        model_path=model_path,
        data_dir=str(TEST2_DATA_DIR),
        output_dir=output_dir,
        device=device,
        deterministic=bool(TEST2_DETERMINISTIC),
    )


if __name__ == "__main__":
    main()

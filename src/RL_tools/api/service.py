from __future__ import annotations

import os
import re
import shutil
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Callable, Dict

if __package__ in {None, ""}:
    _here = Path(__file__).resolve()
    _repo = next((p for p in _here.parents if (p / "src" / "utils" / "RL_tools").is_dir()), _here.parents[4])
    if str(_repo) not in sys.path:
        sys.path.insert(0, str(_repo))
    from src.utils.RL_tools import rendering
    from src.utils.RL_tools.api.schemas import OutputPayload, ProcessRequest, ProcessResponse
    from src.utils.RL_tools.pipeline import run_grouping_pipeline, run_model_pipeline, run_rule_pipeline
    from src.utils.RL_tools.runtime import DEFAULT_MODEL_PATH, DEFAULT_XML_DIR
else:
    from .. import rendering
    from ..pipeline import run_grouping_pipeline, run_model_pipeline, run_rule_pipeline
    from ..runtime import DEFAULT_MODEL_PATH, DEFAULT_XML_DIR
    from .schemas import OutputPayload, ProcessRequest, ProcessResponse


API_DIR = Path(__file__).resolve().parent
WORKSPACE_DIR = API_DIR / "workspace"
MAX_WORKSPACES = 50


def process_markdown(request: ProcessRequest) -> ProcessResponse:
    started = time.perf_counter()
    _validate_request(request)

    request_id = uuid.uuid4().hex
    workspace, cleanup_workspace = _prepare_runtime_workspace(request_id, request.save_artifacts)
    try:
        input_file = _write_input_markdown(workspace["input_dir"], request.filename, request.markdown_text)

        outputs = OutputPayload(input_markdown=request.markdown_text)
        errors: list[str] = []
        warnings: list[str] = []
        paths = _build_paths_map(workspace, input_file) if request.save_artifacts else {}

        try:
            grouped = run_grouping_pipeline(
                str(input_file),
                len_tol=request.len_tol,
                repeat_min_len=request.repeat_min_len,
                repeat_max_len=request.repeat_max_len,
                enable_step2_5=request.enable_step2_5,
                step2_repeat_len_tol=request.step2_repeat_len_tol,
                step2_repeat_min_len=request.step2_repeat_min_len,
                step2_repeat_max_len=request.step2_repeat_max_len,
            )
            render_seq = grouped["render_seq"]
            outputs.step1 = rendering.render_grouped_text(render_seq, grouped["step1_seq"])
            outputs.step2 = rendering.render_grouped_text(render_seq, grouped["step2_raw_seq"])
            outputs.step2_5 = rendering.render_grouped_text(render_seq, grouped["step2_5_seq"])
            outputs.step3_blocks = rendering.render_blocks_json(
                grouped["type_seq"],
                grouped["element_seq"],
                grouped["step2_seq"],
            )
        except Exception as exc:  # pragma: no cover - runtime protection
            raise RuntimeError(f"基础分组流程执行失败: {exc}") from exc

        if request.run_target in {"all", "rule"}:
            try:
                outputs.step3_rule = _run_rule_output(request, workspace["input_dir"], workspace["rule_out_dir"])
                if request.save_artifacts:
                    paths["step3_rule_dir"] = str(workspace["rule_out_dir"])
            except Exception as exc:  # pragma: no cover - runtime protection
                errors.append(f"规则版 Step3 执行失败: {exc}")

        if request.run_target in {"all", "model"}:
            try:
                outputs.step3_model = _run_model_output(
                    request,
                    workspace["input_dir"],
                    workspace["model_out_dir"],
                )
                if request.save_artifacts:
                    paths["step3_model_dir"] = str(workspace["model_out_dir"])
            except Exception as exc:  # pragma: no cover - runtime protection
                errors.append(f"模型版 Step3 执行失败: {exc}")

        if request.run_target == "rule":
            warnings.append("当前运行模式为规则版，模型版 Step3 未执行。")
        elif request.run_target == "model":
            warnings.append("当前运行模式为模型版，规则版 Step3 未执行。")
        if not request.save_artifacts:
            warnings.append("当前未保存流程产物到 workspace。")

        duration_ms = int((time.perf_counter() - started) * 1000)
        return ProcessResponse(
            request_id=request_id,
            run_target=request.run_target,
            config={
                "filename": input_file.name,
                "save_artifacts": request.save_artifacts,
                "xml_dir": request.xml_dir or DEFAULT_XML_DIR,
                "model_path": request.model_path or DEFAULT_MODEL_PATH,
                "rule_mode": request.rule_mode,
                "enable_step2_5": request.enable_step2_5,
                "len_tol": request.len_tol,
                "repeat_min_len": request.repeat_min_len,
                "repeat_max_len": request.repeat_max_len,
                "step2_repeat_len_tol": request.step2_repeat_len_tol,
                "step2_repeat_min_len": request.step2_repeat_min_len,
                "step2_repeat_max_len": request.step2_repeat_max_len,
                "text_window": request.text_window,
                "text_threshold": request.text_threshold,
                "weighted_threshold": request.weighted_threshold,
            },
            outputs=outputs,
            paths=paths,
            errors=errors,
            warnings=warnings,
            duration_ms=duration_ms,
        )
    finally:
        cleanup_workspace()


def _validate_request(request: ProcessRequest) -> None:
    if not request.markdown_text.strip():
        raise ValueError("Markdown 输入不能为空。")
    if request.repeat_min_len > request.repeat_max_len:
        raise ValueError("repeat_min_len 不能大于 repeat_max_len。")
    if request.step2_repeat_min_len > request.step2_repeat_max_len:
        raise ValueError("step2_repeat_min_len 不能大于 step2_repeat_max_len。")


def _prepare_workspace(request_id: str) -> Dict[str, Path]:
    WORKSPACE_DIR.mkdir(parents=True, exist_ok=True)
    _cleanup_old_workspaces()
    root = WORKSPACE_DIR / request_id
    input_dir = root / "input"
    rule_out_dir = root / "step3_rule"
    model_out_dir = root / "step3_model"
    for path in (input_dir, rule_out_dir, model_out_dir):
        path.mkdir(parents=True, exist_ok=True)
    return {
        "root": root,
        "input_dir": input_dir,
        "rule_out_dir": rule_out_dir,
        "model_out_dir": model_out_dir,
    }


def _prepare_runtime_workspace(request_id: str, save_artifacts: bool) -> tuple[Dict[str, Path], Callable[[], None]]:
    if save_artifacts:
        return _prepare_workspace(request_id), _noop_cleanup

    root = Path(tempfile.mkdtemp(prefix=f"rl-tools-api-{request_id[:8]}-"))
    input_dir = root / "input"
    rule_out_dir = root / "step3_rule"
    model_out_dir = root / "step3_model"
    for path in (input_dir, rule_out_dir, model_out_dir):
        path.mkdir(parents=True, exist_ok=True)

    return (
        {
            "root": root,
            "input_dir": input_dir,
            "rule_out_dir": rule_out_dir,
            "model_out_dir": model_out_dir,
        },
        lambda: shutil.rmtree(root, ignore_errors=True),
    )


def _cleanup_old_workspaces() -> None:
    workspaces = [path for path in WORKSPACE_DIR.iterdir() if path.is_dir()]
    if len(workspaces) < MAX_WORKSPACES:
        return
    stale = sorted(workspaces, key=lambda item: item.stat().st_mtime)[: len(workspaces) - MAX_WORKSPACES + 1]
    for path in stale:
        shutil.rmtree(path, ignore_errors=True)


def _noop_cleanup() -> None:
    return None


def _write_input_markdown(input_dir: Path, filename: str, markdown_text: str) -> Path:
    safe_name = _sanitize_filename(filename)
    input_file = input_dir / safe_name
    input_file.write_text(markdown_text, encoding="utf-8")
    return input_file


def _sanitize_filename(filename: str) -> str:
    base = (filename or "input.md").strip()
    if not base.lower().endswith(".md"):
        base = f"{base}.md"
    base = Path(base).name
    sanitized = re.sub(r"[^0-9A-Za-z._-]+", "_", base)
    return sanitized[:120] or "input.md"


def _run_rule_output(request: ProcessRequest, input_dir: Path, out_dir: Path) -> str:
    outputs = run_rule_pipeline(
        input_dir=str(input_dir),
        xml_dir=request.xml_dir or DEFAULT_XML_DIR,
        out_dir=str(out_dir),
        len_tol=request.len_tol,
        repeat_min_len=request.repeat_min_len,
        repeat_max_len=request.repeat_max_len,
        enable_step2_5=request.enable_step2_5,
        step2_repeat_len_tol=request.step2_repeat_len_tol,
        step2_repeat_min_len=request.step2_repeat_min_len,
        step2_repeat_max_len=request.step2_repeat_max_len,
        mode=request.rule_mode,
        text_window=request.text_window,
        text_threshold=request.text_threshold,
        weighted_threshold=request.weighted_threshold,
    )
    return _read_first_text_output(outputs, "规则版 Step3 没有生成输出。")


def _run_model_output(request: ProcessRequest, input_dir: Path, out_dir: Path) -> str:
    outputs = run_model_pipeline(
        input_dir=str(input_dir),
        xml_dir=request.xml_dir or DEFAULT_XML_DIR,
        model_path=request.model_path or DEFAULT_MODEL_PATH,
        out_dir=str(out_dir),
        len_tol=request.len_tol,
        repeat_min_len=request.repeat_min_len,
        repeat_max_len=request.repeat_max_len,
        enable_step2_5=request.enable_step2_5,
        step2_repeat_len_tol=request.step2_repeat_len_tol,
        step2_repeat_min_len=request.step2_repeat_min_len,
        step2_repeat_max_len=request.step2_repeat_max_len,
    )
    return _read_first_text_output(outputs, "模型版 Step3 没有生成输出。")


def _read_first_text_output(outputs: list[str], empty_message: str) -> str:
    if not outputs:
        raise RuntimeError(empty_message)
    output_path = Path(outputs[0])
    if not output_path.exists():
        raise RuntimeError(f"输出文件不存在: {output_path}")
    return output_path.read_text(encoding="utf-8")


def _build_paths_map(workspace: Dict[str, Path], input_file: Path) -> Dict[str, str]:
    return {
        "workspace_root": str(workspace["root"]),
        "input_dir": str(workspace["input_dir"]),
        "input_file": str(input_file),
    }

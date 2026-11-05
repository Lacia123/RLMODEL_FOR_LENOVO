from __future__ import annotations

import importlib.util
import json
import os
import sys
import threading
import time
import types
import uuid
from pathlib import Path
from typing import Any, Dict, cast

if __package__ in {None, ""}:
    _here = Path(__file__).resolve()
    _repo = next((p for p in _here.parents if (p / "src" / "utils" / "RL_tools").is_dir()), _here.parents[4])
    if str(_repo) not in sys.path:
        sys.path.insert(0, str(_repo))
    from src.utils.RL_tools.api.schemas import RenderBlocksOutputPayload, RenderBlocksRequest, RenderBlocksResponse
    from src.utils.RL_tools.api.service import _prepare_runtime_workspace, _sanitize_filename
    from src.utils.RL_tools.rules_cheak import restore_parsed_result_to_markdown, rule_cheak_list
else:
    from .schemas import RenderBlocksOutputPayload, RenderBlocksRequest, RenderBlocksResponse
    from .service import _prepare_runtime_workspace, _sanitize_filename
    from ..rules_cheak import restore_parsed_result_to_markdown, rule_cheak_list


API_DIR = Path(__file__).resolve().parent
# RL 推理环境与权重与 `src/utils/new_card_utils2` 对齐（原 `rl_core(env2)`）。
RL_MODEL_ENV_DIR = API_DIR.parent.parent / "new_card_utils2"
TEST_MODEL_FILE = RL_MODEL_ENV_DIR / "test_model.py"
DEFAULT_RL_MODEL_PATH = RL_MODEL_ENV_DIR / "Model" / "model2_epoch_16500.pth"
_TEST_MODEL_MODULE: types.ModuleType | None = None
_MODEL_CACHE: dict[tuple[str, str], Any] = {}
_MODEL_CACHE_LOCK = threading.Lock()


def render_block_markdown(request: RenderBlocksRequest) -> RenderBlocksResponse:
    started = time.perf_counter()
    _validate_request(request)
    test_model_module = _load_test_model_module()

    request_id = uuid.uuid4().hex
    workspace, cleanup_workspace = _prepare_runtime_workspace(request_id, request.save_artifacts)
    try:
        input_file = workspace["root"] / _sanitize_filename(request.filename)
        output_file = workspace["root"] / f"{input_file.stem}.rl.labeled.md"
        summary_file = workspace["root"] / f"{input_file.stem}.rl.summary.json"
        input_file.write_text(request.markdown_text, encoding="utf-8")

        model_path = _resolve_model_path(request, test_model_module)
        device = test_model_module._normalize_device_arg(str(request.device or "auto"))
        test_model_module._set_seeds(int(request.seed))
        model, model_cache_hit = _get_or_load_cached_model(model_path, device, test_model_module)

        block_items = test_model_module._extract_blocks_with_passthrough(request.markdown_text)
        render_units: list[dict[str, Any]] = []
        file_blocks: list[dict[str, Any]] = []
        file_steps = 0
        file_reward = 0.0
        file_illegal = 0
        file_tm = 0
        skipped_blocks = 0
        warnings: list[str] = []

        for item in block_items:
            kind = str(item.get("kind", ""))
            if kind == "raw_text":
                raw_text = str(item.get("text", "")).strip("\n")
                if raw_text:
                    render_units.append({"kind": "raw_text", "text": raw_text})
                continue

            if kind != "tag_block":
                continue

            card_type = str(item.get("supported_card", "")).strip()
            raw_block = str(item.get("raw_block", "")).strip("\n")
            raw_inner = str(item.get("inner_text", ""))
            raw_tag = str(item.get("raw_tag", "")).strip()

            if card_type not in test_model_module.CARD_ACTION_LABELS:
                skipped_blocks += 1
                if raw_block:
                    render_units.append({"kind": "raw_block", "text": raw_block})
                if raw_tag:
                    warnings.append(f"标签 `{raw_tag}` 不是 RL 环境支持的卡片类型，已原样透传。")
                continue

            block_text = test_model_module.preprocess_markdown(raw_inner)
            file_flags_cache: Dict[str, object] = {}
            elements, _ = test_model_module._prepare_block_elements(block_text, file_flags_cache)
            elements = test_model_module.expand_ul_ol_to_li_elements(elements)
            test_model_module._ensure_semantic_flags_for_elements(elements, file_flags_cache)
            if not elements:
                skipped_blocks += 1
                if raw_block:
                    render_units.append({"kind": "raw_block", "text": raw_block})
                warnings.append(f"卡片 `{raw_tag or card_type}` 没有可用元素，已原样保留。")
                continue

            block_result = test_model_module._run_block_rollout(
                model=model,
                device=device,
                card_type=card_type,
                block_text=block_text,
                elements=elements,
                deterministic=bool(request.deterministic),
            )
            file_blocks.append(block_result)
            file_steps += int(block_result["step_count"])
            file_reward += float(block_result["total_reward"])
            file_illegal += int(block_result["illegal_repeat_steps"])
            file_tm += int(block_result["type_mismatch_steps"])
            render_units.append({"kind": "model_block", "block_result": block_result})

        final_markdown, final_blocks, correction_count = test_model_module._build_labeled_md_and_blocks_from_render_units(
            render_units,
            skip_illegal_in_md=bool(request.skip_illegal_in_md),
            apply_image_label_fallback=bool(request.apply_image_label_fallback),
        )

        rl_labeled_markdown = final_markdown
        try:
            rules_check = rule_cheak_list(rl_labeled_markdown)
            markdown_after_rules = restore_parsed_result_to_markdown(rules_check)
        except Exception as exc:
            warnings.append(f"规则检查（rule_cheak_list / restore）未完全执行: {exc}")
            rules_check = {"block_count": 0, "blocks": [], "error": str(exc)}
            markdown_after_rules = ""

        if markdown_after_rules.strip():
            output_markdown = markdown_after_rules
        else:
            output_markdown = rl_labeled_markdown
            if rules_check.get("error") is None:
                warnings.append("规则还原结果为空，主输出已回退为 RL 原始 labeled markdown。")

        if request.save_artifacts:
            output_file.write_text(output_markdown, encoding="utf-8")
        summary = {
            "model_path": os.path.abspath(model_path),
            "model_tag": test_model_module._build_model_output_tag(model_path),
            "device": str(device),
            "model_cache_hit": bool(model_cache_hit),
            "deterministic": bool(request.deterministic),
            "block_count": len(final_blocks),
            "step_count": int(file_steps),
            "total_reward": float(file_reward),
            "avg_reward": float(file_reward / file_steps) if file_steps > 0 else 0.0,
            "illegal_repeat_rate": float(file_illegal / file_steps) if file_steps > 0 else 0.0,
            "type_mismatch_rate": float(file_tm / file_steps) if file_steps > 0 else 0.0,
            "skipped_blocks": int(skipped_blocks),
            "image_label_fallback_enabled": bool(request.apply_image_label_fallback),
            "image_label_fallback_corrections": int(correction_count),
            "supported_card_types": sorted(list(test_model_module.CARD_ACTION_LABELS.keys())),
            "rules_check_block_count": int(rules_check.get("block_count", 0)),
        }
        if request.save_artifacts:
            summary_file.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        else:
            warnings.append("当前未保存流程产物到 workspace。")

        duration_ms = int((time.perf_counter() - started) * 1000)
        return RenderBlocksResponse(
            request_id=request_id,
            config={
                "filename": input_file.name,
                "save_artifacts": request.save_artifacts,
                "model_path": os.path.abspath(model_path),
                "device": str(device),
                "model_cache_hit": bool(model_cache_hit),
                "deterministic": bool(request.deterministic),
                "seed": int(request.seed),
                "skip_illegal_in_md": bool(request.skip_illegal_in_md),
                "apply_image_label_fallback": bool(request.apply_image_label_fallback),
            },
            summary=summary,
            outputs=RenderBlocksOutputPayload(
                input_markdown=request.markdown_text,
                final_markdown=output_markdown,
                blocks=cast(list[dict[str, Any]], final_blocks),
                rl_labeled_markdown=rl_labeled_markdown,
                rules_check=rules_check,
            ),
            paths={
                "workspace_root": str(workspace["root"]),
                "input_file": str(input_file),
                "final_markdown_file": str(output_file),
                "summary_file": str(summary_file),
                "source_test_model": str(TEST_MODEL_FILE),
            }
            if request.save_artifacts
            else {},
            errors=[],
            warnings=_dedupe_keep_order(warnings),
            duration_ms=duration_ms,
        )
    finally:
        cleanup_workspace()


def list_rl_models() -> Dict[str, Any]:
    test_model_module = _load_test_model_module()
    models_root = Path(getattr(test_model_module, "MODEL_SAVE_PATH", RL_MODEL_ENV_DIR / "Model"))
    configured_model_path = str(DEFAULT_RL_MODEL_PATH if DEFAULT_RL_MODEL_PATH.is_file() else getattr(test_model_module, "TEST_MODEL_PATH", "") or "").strip()
    configured_model_abs = os.path.abspath(configured_model_path) if configured_model_path else ""

    options: list[dict[str, Any]] = []
    grouped_options: dict[str, list[dict[str, Any]]] = {}
    for model_path in sorted(_iter_model_paths(models_root), key=lambda item: os.path.getmtime(item), reverse=True):
        abs_path = os.path.abspath(model_path)
        rel_path = os.path.relpath(abs_path, str(models_root))
        rel_parts = Path(rel_path).parts
        group_label = rel_parts[0] if rel_parts else "ungrouped"
        item = {
            "label": rel_path.replace("\\", "/"),
            "short_label": Path(abs_path).name,
            "value": abs_path,
            "mtime_ms": int(os.path.getmtime(abs_path) * 1000),
            "group": group_label,
            "is_configured_default": bool(configured_model_abs and abs_path == configured_model_abs),
        }
        options.append(item)
        grouped_options.setdefault(group_label, []).append(item)

    groups = [
        {
            "group": group_name,
            "count": len(items),
            "options": items,
        }
        for group_name, items in grouped_options.items()
    ]

    return {
        "models_root": str(models_root),
        "configured_model_path": configured_model_abs,
        "configured_model_exists": bool(configured_model_abs and os.path.isfile(configured_model_abs)),
        "options": options,
        "groups": groups,
    }


def preload_default_rl_model() -> Dict[str, Any]:
    test_model_module = _load_test_model_module()
    model_path = _resolve_default_model_path(test_model_module)
    if not model_path:
        raise FileNotFoundError(f"未找到可预热的 RL 模型文件: {getattr(test_model_module, 'MODEL_SAVE_PATH', RL_MODEL_ENV_DIR / 'Model')}")
    device = test_model_module._normalize_device_arg("auto")
    _, cache_hit = _get_or_load_cached_model(model_path, device, test_model_module)
    return {
        "model_path": os.path.abspath(model_path),
        "device": str(device),
        "cache_hit": bool(cache_hit),
    }


def _validate_request(request: RenderBlocksRequest) -> None:
    if not request.markdown_text.strip():
        raise ValueError("已分块 Markdown 输入不能为空。")


def _load_test_model_module() -> types.ModuleType:
    global _TEST_MODEL_MODULE
    if _TEST_MODEL_MODULE is not None:
        return _TEST_MODEL_MODULE

    if not TEST_MODEL_FILE.exists():
        raise FileNotFoundError(f"未找到 test_model.py: {TEST_MODEL_FILE}")

    module_dir = str(TEST_MODEL_FILE.parent)
    if module_dir not in sys.path:
        sys.path.insert(0, module_dir)

    spec = importlib.util.spec_from_file_location("rl_env2_test_model_runtime", str(TEST_MODEL_FILE))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"无法加载模块: {TEST_MODEL_FILE}")

    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    _TEST_MODEL_MODULE = module
    return module


def _resolve_default_model_path(test_model_module: types.ModuleType) -> str:
    if DEFAULT_RL_MODEL_PATH.is_file():
        return str(DEFAULT_RL_MODEL_PATH)

    model_path = str(getattr(test_model_module, "TEST_MODEL_PATH", "") or "").strip()
    if not model_path:
        model_path = str(test_model_module._find_latest_model(test_model_module.MODEL_SAVE_PATH) or "").strip()
    return model_path


def _resolve_model_path(request: RenderBlocksRequest, test_model_module: types.ModuleType) -> str:
    model_path = str(request.model_path or "").strip()
    if not model_path:
        model_path = _resolve_default_model_path(test_model_module)
    if not model_path or not os.path.isfile(model_path):
        raise FileNotFoundError(f"RL 模型文件不存在: {model_path or test_model_module.MODEL_SAVE_PATH}")
    return model_path


def _get_or_load_cached_model(
    model_path: str,
    device: object,
    test_model_module: types.ModuleType,
) -> tuple[Any, bool]:
    normalized_path = os.path.abspath(model_path)
    cache_key = (normalized_path, str(device))

    with _MODEL_CACHE_LOCK:
        cached_model = _MODEL_CACHE.get(cache_key)
    if cached_model is not None:
        return cached_model, True

    loaded_model = test_model_module._load_model(normalized_path, device)
    with _MODEL_CACHE_LOCK:
        existing_model = _MODEL_CACHE.get(cache_key)
        if existing_model is not None:
            return existing_model, True
        _MODEL_CACHE[cache_key] = loaded_model
    return loaded_model, False


def _iter_model_paths(models_root: Path) -> list[str]:
    if not models_root.exists():
        return []
    results: list[str] = []
    for cur, _, files in os.walk(models_root):
        for name in files:
            if name.lower().endswith(".pth"):
                results.append(os.path.join(cur, name))
    return results


def _dedupe_keep_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            ordered.append(item)
    return ordered

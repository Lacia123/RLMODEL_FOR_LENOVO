from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import List, Optional

import joblib
import numpy as np

# ========= 可改参数 =========
MODEL_PATH = Path(
    r"c:\songql\songql2\MY_test_lab\topic_clustering\rl\env_online_data\rl\tools2\experiment_split_cardd\models\boundary_lr.joblib"
)
INPUT_MD_DIR = Path(
    r"c:\songql\songql2\MY_test_lab\topic_clustering\rl\env_online_data\real_data\new_card\md"
)
OUTPUT_GROUP_DIR = Path(
    r"c:\songql\songql2\MY_test_lab\topic_clustering\rl\env_online_data\rl\tools2\experiment_split_cardd\output_grouped_md"
)
PROB_THRESHOLD = 0.5
OVERWRITE = True
# ==========================


def _bootstrap_imports() -> None:
    """保证可导入 experiment_split_cardd/lib 和 tools2。"""
    exp_root = Path(__file__).resolve().parents[1]
    if str(exp_root) not in sys.path:
        sys.path.insert(0, str(exp_root))
    from lib.bootstrap import ensure_tools2_importable

    ensure_tools2_importable()


_bootstrap_imports()

from lib.features import build_feature_vector
from lib.semantic_embedding import SemanticFeatureBuilder
from tools2 import rendering
from tools2.parser import parse_markdown_file_with_types


def _load_meta_for_model(model_path: Path) -> dict:
    meta_path = model_path.with_suffix(".meta.json")
    if not meta_path.exists():
        return {}
    return json.loads(meta_path.read_text(encoding="utf-8"))


def _predict_boundaries_with_features(
    model,
    element_seq: List[dict],
    sem_builder: Optional[SemanticFeatureBuilder],
) -> List[int]:
    sem_mat = sem_builder.encode_elements(element_seq) if sem_builder is not None else None
    feats: List[List[float]] = []
    for i in range(len(element_seq)):
        f = build_feature_vector(i, element_seq)
        if sem_builder is not None and sem_mat is not None and sem_mat.shape[0] > 0:
            f = f + sem_builder.build_for_position(sem_mat, i)
        feats.append(f)
    X = np.asarray(feats, dtype=np.float64)
    if len(X) == 0:
        return []
    if hasattr(model, "predict_proba"):
        prob = model.predict_proba(X)[:, 1]
        pred = (prob >= PROB_THRESHOLD).astype(np.int64).tolist()
    else:
        pred = model.predict(X).astype(np.int64).tolist()
    # 约束：首元素必须是分组起点。
    pred[0] = 1
    return pred


def _boundaries_to_groups(render_seq: List[dict], boundary: List[int]) -> List[List[str]]:
    groups: List[List[str]] = []
    current: List[str] = []
    for i, el in enumerate(render_seq):
        if i < len(boundary) and boundary[i] == 1 and current:
            groups.append(current)
            current = []
        current.append(rendering.parse_content_to_line(el))
    if current:
        groups.append(current)
    return groups


def _groups_to_text(groups: List[List[str]]) -> str:
    parts: List[str] = []
    for g in groups:
        body = "\n\n".join([x for x in g if str(x).strip()])
        parts.append(f"<group>\n{body}\n</group>")
    return "\n\n".join(parts).strip() + "\n"


def _safe_prepare_output_dir(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    if OVERWRITE:
        for p in out_dir.glob("*.grouped.md"):
            p.unlink()


def _process_one_file(md_path: Path, model, out_dir: Path, sem_builder: Optional[SemanticFeatureBuilder]) -> Path:
    _, element_seq = parse_markdown_file_with_types(str(md_path))
    render_seq = rendering.build_render_seq(str(md_path))

    # 解析链路理论上对齐；若出现不一致，按最短长度截断，避免越界。
    n = min(len(element_seq), len(render_seq))
    element_seq = element_seq[:n]
    render_seq = render_seq[:n]

    boundary = _predict_boundaries_with_features(model, element_seq, sem_builder)
    groups = _boundaries_to_groups(render_seq, boundary)
    text = _groups_to_text(groups)

    out_path = out_dir / f"{md_path.stem}.grouped.md"
    out_path.write_text(text, encoding="utf-8")
    return out_path


def main() -> None:
    if not MODEL_PATH.exists():
        raise FileNotFoundError(f"模型不存在: {MODEL_PATH}")
    if not INPUT_MD_DIR.exists():
        raise FileNotFoundError(f"输入目录不存在: {INPUT_MD_DIR}")

    model = joblib.load(MODEL_PATH)
    meta = _load_meta_for_model(MODEL_PATH)
    use_sem = bool(meta.get("use_semantic_embedding"))
    emb_model = str(meta.get("embedding_model_name") or "").strip()
    sem_builder = SemanticFeatureBuilder(emb_model) if (use_sem and emb_model) else None
    _safe_prepare_output_dir(OUTPUT_GROUP_DIR)

    md_files = sorted(INPUT_MD_DIR.glob("*.md"))
    if not md_files:
        raise FileNotFoundError(f"未找到 md 文件: {INPUT_MD_DIR}")

    outputs: List[Path] = []
    for p in md_files:
        out = _process_one_file(p, model, OUTPUT_GROUP_DIR, sem_builder)
        outputs.append(out)
        print(f"wrote: {out}")
    print(f"done: {len(outputs)} files -> {OUTPUT_GROUP_DIR}")


if __name__ == "__main__":
    main()


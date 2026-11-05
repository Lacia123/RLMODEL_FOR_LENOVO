from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional, Set

_EXP = Path(__file__).resolve().parents[1]
if str(_EXP) not in sys.path:
    sys.path.insert(0, str(_EXP))

from lib.bootstrap import ensure_tools2_importable

ensure_tools2_importable()

from lib.features import build_feature_vector
from lib.rule_baseline import rule_step2_boundaries

import joblib
import numpy as np
from sklearn.metrics import f1_score


def main() -> None:
    """评估模型边界 F1，并与规则 step2 边界进行对比。"""
    ap = argparse.ArgumentParser()
    ap.add_argument("--records-dir", type=Path, required=True)
    ap.add_argument("--model", type=Path, required=True, help=".joblib from train_boundary")
    ap.add_argument("--meta", type=Path, default=None, help="默认与 model 同前缀 .meta.json")
    ap.add_argument("--len-tol", type=int, default=100)
    ap.add_argument("--repeat-min-len", type=int, default=3)
    ap.add_argument("--repeat-max-len", type=int, default=15)
    args = ap.parse_args()

    meta_path = args.meta
    if meta_path is None:
        meta_path = args.model.with_suffix(".meta.json")
    val_files: Optional[Set[str]] = None
    restrict_val = False
    if meta_path.exists():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        v = meta.get("val_files")
        if isinstance(v, list) and len(v) > 0:
            # 若存在训练元信息，默认只评估验证集文件，避免乐观偏差。
            val_files = set(v)
            restrict_val = True

    clf = joblib.load(args.model)

    f1_m_list: list[float] = []
    f1_r_list: list[float] = []
    for path in sorted(args.records_dir.glob("*.json")):
        r = json.loads(path.read_text(encoding="utf-8"))
        if restrict_val and val_files is not None and r["source_file"] not in val_files:
            continue
        elems = r["element_seq"]
        gold = np.array(r["boundary"], dtype=np.int64)
        X = np.array([build_feature_vector(i, elems) for i in range(len(elems))], dtype=np.float64)
        pred_m = clf.predict(X)

        types = r["type_seq"]
        # 规则基线输出统一转换为边界向量，与模型输出同口径比较。
        pred_r = np.array(
            rule_step2_boundaries(
                types,
                elems,
                len_tol=args.len_tol,
                repeat_min_len=args.repeat_min_len,
                repeat_max_len=args.repeat_max_len,
            ),
            dtype=np.int64,
        )

        f1_m_list.append(float(f1_score(gold, pred_m, pos_label=1, zero_division=0)))
        f1_r_list.append(float(f1_score(gold, pred_r, pos_label=1, zero_division=0)))

    if not f1_m_list:
        raise SystemExit("无评估样本（检查 val_files 或 records）")

    print("mean F1 model:", float(np.mean(f1_m_list)))
    print("mean F1 rule :", float(np.mean(f1_r_list)))
    print("docs:", len(f1_m_list))


if __name__ == "__main__":
    main()

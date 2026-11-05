from __future__ import annotations

"""训练边界分类模型（LogisticRegression，变量配置版）。"""

import json
import random
import sys
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

_EXP = Path(__file__).resolve().parents[1]
if str(_EXP) not in sys.path:
    sys.path.insert(0, str(_EXP))

from lib.bootstrap import ensure_tools2_importable
from lib.features import build_feature_vector, feature_names
from lib.semantic_embedding import SemanticFeatureBuilder

ensure_tools2_importable()

import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, f1_score

# ========= 训练参数（直接改这里） =========
RECORDS_DIR = Path(
    r"c:\songql\songql2\MY_test_lab\topic_clustering\rl\env_online_data\rl\tools2\experiment_split_cardd\data\records_ready"
)
OUT_PREFIX = Path(
    r"c:\songql\songql2\MY_test_lab\topic_clustering\rl\env_online_data\rl\tools2\experiment_split_cardd\models\boundary_lr"
)
TRAIN_RATIO = 0.8
SEED = 42
C_VALUE = 1.0

# sklearn 固定参数
MAX_ITER = 300
CLASS_WEIGHT = "balanced"
SOLVER = "lbfgs"

# 语义向量特征开关（推荐开启做 AB 对比）
USE_SEMANTIC_EMBEDDING = True
EMBEDDING_MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
# =====================================


def load_records(records_dir: Path) -> List[Dict[str, Any]]:
    """加载数据集记录（每个 JSON 对应一篇文档）。"""
    rows: List[Dict[str, Any]] = []
    for path in sorted(records_dir.glob("*.json")):
        # 每个 json 对应一篇文档，统一读入内存，便于后续按文档切分。
        rows.append(json.loads(path.read_text(encoding="utf-8")))
    if not rows:
        raise SystemExit(f"无 json: {records_dir}")
    return rows


def main() -> None:
    """训练边界分类模型并导出模型/元信息。"""

    records = load_records(RECORDS_DIR)
    sem_builder = SemanticFeatureBuilder(EMBEDDING_MODEL_NAME) if USE_SEMANTIC_EMBEDDING else None
    # 文档级切分，避免同文档样本泄漏到训练和验证两侧。
    names = sorted({r["source_file"] for r in records})
    rng = random.Random(SEED)
    rng.shuffle(names)
    k = max(1, int(len(names) * TRAIN_RATIO))
    train_files: Set[str] = set(names[:k])
    val_files: Set[str] = set(names[k:]) if k < len(names) else set()

    def expand(file_set: Set[str]) -> Tuple[np.ndarray, np.ndarray]:
        # 把“文档级记录”展开为“位置级样本”。
        X: List[List[float]] = []
        y: List[int] = []
        for r in records:
            if r["source_file"] not in file_set:
                continue
            elems = r["element_seq"]
            b = r["boundary"]
            sem_mat = sem_builder.encode_elements(elems) if sem_builder is not None else None
            for i in range(len(elems)):
                # 每个元素位置 i 产出一个样本:
                # feature = 局部窗口特征，label = 该位置是否为组边界。
                dense_feat = build_feature_vector(i, elems)
                if sem_builder is not None and sem_mat is not None and sem_mat.shape[0] > 0:
                    dense_feat = dense_feat + sem_builder.build_for_position(sem_mat, i)
                X.append(dense_feat)
                y.append(int(b[i]))
        return np.asarray(X, dtype=np.float64), np.asarray(y, dtype=np.int64)

    X_train, y_train = expand(train_files)
    X_val, y_val = expand(val_files)

    clf = LogisticRegression(
        max_iter=MAX_ITER,
        # 边界正样本通常更少，使用 balanced 自动做类别权重修正。
        class_weight=CLASS_WEIGHT,
        solver=SOLVER,
        C=C_VALUE,
    )
    clf.fit(X_train, y_train)

    OUT_PREFIX.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(clf, str(OUT_PREFIX) + ".joblib")

    meta = {
        # 保存特征名和切分信息，保证评估与复现实验可追溯。
        "feature_names": feature_names(),
        "train_files": sorted(train_files),
        "val_files": sorted(val_files),
        "train_ratio": TRAIN_RATIO,
        "seed": SEED,
        "C": C_VALUE,
        "max_iter": MAX_ITER,
        "class_weight": CLASS_WEIGHT,
        "solver": SOLVER,
        "use_semantic_embedding": USE_SEMANTIC_EMBEDDING,
        "embedding_model_name": EMBEDDING_MODEL_NAME if USE_SEMANTIC_EMBEDDING else "",
    }
    Path(str(OUT_PREFIX) + ".meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # 训练集指标用于观察拟合能力；验证集指标用于观察泛化能力。
    y_tr_pred = clf.predict(X_train)
    print("=== train ===")
    print(classification_report(y_train, y_tr_pred, digits=4))
    print("train boundary F1:", f1_score(y_train, y_tr_pred, pos_label=1, zero_division=0))

    if len(val_files) and X_val.shape[0]:
        y_va_pred = clf.predict(X_val)
        print("=== val ===")
        print(classification_report(y_val, y_va_pred, digits=4))
        print("val boundary F1:", f1_score(y_val, y_va_pred, pos_label=1, zero_division=0))
    else:
        # 当数据很少时可能没有验证集文件，此时仅输出训练指标。
        print("val skipped: 验证集为空（请调小 train-ratio 或增加数据）")

    print("saved", str(OUT_PREFIX) + ".joblib")


if __name__ == "__main__":
    main()

# 落盘清单（复制为真实文件）

以下文件均应位于：

`topic_clustering/rl/env_online_data/rl/tools2/experiment_split_cardd/`

---

## `requirements.txt`

```
scikit-learn>=1.3.0
numpy>=1.24.0
joblib>=1.3.0
```

---

## `configs/default.json`

```json
{
  "len_tol": 100,
  "repeat_min_len": 3,
  "repeat_max_len": 15,
  "xml_dir": "data/raw",
  "records_dir": "data/records",
  "model_prefix": "models/boundary_lr"
}
```

---

## `lib/__init__.py`

```python
# experiment_split_cardd.lib
```

---

## `lib/bootstrap.py`

```python
"""
将 `rl` 目录加入 sys.path，以便 `import tools2.xxx`。

`lib/bootstrap.py` 的 parents：lib -> experiment_split_cardd -> tools2 -> rl
"""

from __future__ import annotations

import sys
from pathlib import Path


def ensure_tools2_importable() -> Path:
    """返回已加入 path 的 rl 根目录。"""
    here = Path(__file__).resolve()
    rl_root = here.parents[3]
    s = str(rl_root)
    if s not in sys.path:
        sys.path.insert(0, s)
    return rl_root
```

---

## `lib/step3_xml.py`

```python
"""
将 Step3 标注 XML 切成有序 segment，逻辑对齐 assignment_rule.get_group_lib 中的 parse_xml_segments。
"""

from __future__ import annotations

from typing import List, Tuple

from tools2.card_xml import TAG_RE, strip_card_tag_lines, strip_layout_lines


def _normalize_segment_lines(lines: List[str]) -> List[str]:
    out: List[str] = []
    prev_blank = False
    for line in lines:
        s = (line or "").rstrip()
        is_blank = s.strip() == ""
        if is_blank:
            if prev_blank:
                continue
            prev_blank = True
            out.append("")
        else:
            prev_blank = False
            out.append(s)
    while out and out[0] == "":
        out.pop(0)
    while out and out[-1] == "":
        out.pop()
    return out


def _is_card_like(tag_name: str) -> bool:
    lower = (tag_name or "").lower()
    return lower.startswith("card:") or ("card" in lower)


def split_step3_xml_to_tagged_segments(xml_text: str) -> List[Tuple[str, List[str]]]:
    """
    返回 [(tag, lines), ...]。
    tag 为 card 标签名或 "none"；lines 为该区间的原始行（card 内仍含标签行，后续再 strip）。
    """
    lines = strip_layout_lines(xml_text.splitlines())
    segments: List[Tuple[str, List[str]]] = []
    outside_buf: List[str] = []
    inside_buf: List[str] = []
    in_card = False
    card_tag = "none"
    depth = 0

    def flush_outside() -> None:
        nonlocal outside_buf
        cleaned = _normalize_segment_lines(outside_buf)
        if cleaned:
            segments.append(("none", cleaned))
        outside_buf = []

    def flush_inside() -> None:
        nonlocal inside_buf, card_tag
        cleaned = _normalize_segment_lines(inside_buf)
        if cleaned:
            segments.append((card_tag or "none", cleaned))
        inside_buf = []
        card_tag = "none"

    for line in lines:
        tags = TAG_RE.findall(line)
        if not in_card:
            opened = False
            for slash, name in tags:
                if not slash and _is_card_like(name):
                    flush_outside()
                    in_card = True
                    card_tag = name
                    inside_buf = [line]
                    depth = 0
                    for s, _ in tags:
                        depth += -1 if s else 1
                    if depth == 0:
                        flush_inside()
                        in_card = False
                    opened = True
                    break
            if not opened:
                outside_buf.append(line)
        else:
            inside_buf.append(line)
            for s, _ in tags:
                depth += -1 if s else 1
            if depth == 0:
                flush_inside()
                in_card = False
    if in_card and inside_buf:
        flush_inside()
    if outside_buf:
        flush_outside()
    return segments


def segment_to_markdown_lines(tag: str, seg_lines: List[str]) -> List[str]:
    """与 group_lib 一致：card 段去掉标签行；none 段保留。"""
    if tag != "none":
        return strip_card_tag_lines(seg_lines)
    return list(seg_lines)


def segment_to_markdown_text(tag: str, seg_lines: List[str]) -> str:
    lines = segment_to_markdown_lines(tag, seg_lines)
    lines = _normalize_segment_lines(lines)
    return "\n".join(lines).strip()
```

---

## `lib/dataset_doc.py`

```python
"""
单文档：segment 序列 -> 拼接 element_seq 与 boundary 标签。
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

from tools2.parser import parse_markdown_text_with_types

from .step3_xml import segment_to_markdown_text, split_step3_xml_to_tagged_segments


def build_document_record(xml_path: str, xml_text: str) -> Dict[str, Any]:
    """
    返回 dict:
    - source_file: 文件名
    - full_markdown: 各 segment markdown 用双换行拼接，供规则基线 parse
    - element_seq, type_seq, boundary: 对齐长度
    """
    segs = split_step3_xml_to_tagged_segments(xml_text)
    all_elements: List[Dict] = []
    all_types: List[str] = []
    boundary: List[int] = []
    md_parts: List[str] = []

    for tag, seg_lines in segs:
        md = segment_to_markdown_text(tag, seg_lines)
        if not md:
            continue
        md_parts.append(md)
        types_i, elems_i = parse_markdown_text_with_types(md)
        if not elems_i:
            continue
        n = len(elems_i)
        boundary.extend([1] + [0] * (n - 1))
        all_elements.extend(elems_i)
        all_types.extend(types_i)

    full_md = "\n\n".join(md_parts).strip()
    return {
        "source_file": xml_path.replace("\\", "/").split("/")[-1],
        "full_markdown": full_md,
        "type_seq": all_types,
        "element_seq": all_elements,
        "boundary": boundary,
    }


def assert_alignment(rec: Dict[str, Any]) -> None:
    n = len(rec["element_seq"])
    if len(rec["boundary"]) != n or len(rec["type_seq"]) != n:
        raise ValueError("type_seq / element_seq / boundary 长度不一致")
    if n and rec["boundary"][0] != 1:
        raise ValueError("首元素必须为边界 1")
```

---

## `lib/features.py`

```python
"""
位置 i 上的窗口特征 -> 定长 float 向量（可读、可复现）。
"""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List

# 与 tools2 常见类型对齐；未见类型归到 __other__
KNOWN_TYPES: List[str] = [
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "paragraph",
    "focus_paragraph",
    "long_p",
    "quote",
    "code",
    "icon",
    "image",
    "link",
    "button",
    "ul",
    "ol",
    "table",
    "chart",
    "math",
    "__other__",
]


def _type_bucket(t: str) -> str:
    t = (t or "").strip().lower()
    return t if t in KNOWN_TYPES else "__other__"


def _heading_level(t: str) -> int:
    t = (t or "").strip().lower()
    if len(t) == 2 and t[0] == "h" and t[1].isdigit():
        return int(t[1])
    return 0


def _content_len_no_space(el: Dict[str, Any]) -> int:
    c = (el.get("content", "") or "").strip()
    return len(re.sub(r"\s+", "", c))


def feature_names() -> List[str]:
    names: List[str] = []
    for slot in ("m1", "0", "p1"):
        for kt in KNOWN_TYPES:
            names.append(f"type_{slot}_{kt}")
    names.extend(
        [
            "log_len_cur",
            "is_heading_cur",
            "level_cur",
            "is_heading_m1",
            "level_m1",
            "level_drop_from_m1",
            "pos_ratio",
            "bias",
        ]
    )
    return names


def build_feature_vector(i: int, elements: List[Dict[str, Any]]) -> List[float]:
    n = len(elements)
    names = feature_names()
    cur = elements[i] if 0 <= i < n else {}
    m1 = elements[i - 1] if i - 1 >= 0 else {}
    p1 = elements[i + 1] if i + 1 < n else {}

    def one_hot(slot: str, t: str) -> List[float]:
        b = _type_bucket(str(t or ""))
        return [1.0 if b == kt else 0.0 for kt in KNOWN_TYPES]

    vec: List[float] = []
    vec.extend(one_hot("m1", m1.get("type", "")))
    vec.extend(one_hot("0", cur.get("type", "")))
    vec.extend(one_hot("p1", p1.get("type", "")))

    log_len = math.log1p(_content_len_no_space(cur))
    lv_cur = _heading_level(str(cur.get("type", "")))
    lv_m1 = _heading_level(str(m1.get("type", "")))
    vec.extend(
        [
            log_len,
            1.0 if lv_cur else 0.0,
            float(lv_cur),
            1.0 if lv_m1 else 0.0,
            float(lv_m1),
            float(lv_m1 - lv_cur) if lv_m1 and lv_cur else 0.0,
            float(i) / float(max(n - 1, 1)),
            1.0,
        ]
    )
    if len(vec) != len(names):
        raise RuntimeError("特征维度与 feature_names 不一致")
    return vec
```

---

## `lib/rule_baseline.py`

```python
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
```

---

## `scripts/build_dataset.py`

```python
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_EXP = Path(__file__).resolve().parents[1]
if str(_EXP) not in sys.path:
    sys.path.insert(0, str(_EXP))

from lib.bootstrap import ensure_tools2_importable

ensure_tools2_importable()

from lib.dataset_doc import assert_alignment, build_document_record


def main() -> None:
    p = argparse.ArgumentParser(description="从 Step3 XML 构建边界训练 JSON（每文档一条）")
    p.add_argument("--xml-dir", type=Path, required=True)
    p.add_argument("--out-dir", type=Path, required=True)
    args = p.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)

    xml_files = sorted(args.xml_dir.glob("*.xml"))
    if not xml_files:
        raise SystemExit(f"未找到 xml: {args.xml_dir}")

    for path in xml_files:
        text = path.read_text(encoding="utf-8")
        rec = build_document_record(str(path), text)
        assert_alignment(rec)
        out_path = args.out_dir / f"{path.stem}.json"
        out_path.write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
        print("wrote", out_path, "n=", len(rec["element_seq"]))


if __name__ == "__main__":
    main()
```

---

## `scripts/train_boundary.py`

```python
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

_EXP = Path(__file__).resolve().parents[1]
if str(_EXP) not in sys.path:
    sys.path.insert(0, str(_EXP))

from lib.bootstrap import ensure_tools2_importable
from lib.features import build_feature_vector, feature_names

ensure_tools2_importable()

import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, f1_score


def load_records(records_dir: Path) -> list[dict]:
    rows = []
    for path in sorted(records_dir.glob("*.json")):
        rows.append(json.loads(path.read_text(encoding="utf-8")))
    if not rows:
        raise SystemExit(f"无 json: {records_dir}")
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--records-dir", type=Path, required=True)
    ap.add_argument("--out-prefix", type=Path, required=True)
    ap.add_argument("--train-ratio", type=float, default=0.8)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--C", type=float, default=1.0)
    args = ap.parse_args()

    records = load_records(args.records_dir)
    names = sorted({r["source_file"] for r in records})
    rng = random.Random(args.seed)
    rng.shuffle(names)
    k = max(1, int(len(names) * args.train_ratio))
    train_files = set(names[:k])
    val_files = set(names[k:]) if k < len(names) else set()

    def expand(file_set: set[str]):
        X, y = [], []
        for r in records:
            if r["source_file"] not in file_set:
                continue
            elems = r["element_seq"]
            b = r["boundary"]
            for i in range(len(elems)):
                X.append(build_feature_vector(i, elems))
                y.append(int(b[i]))
        return np.asarray(X, dtype=np.float64), np.asarray(y, dtype=np.int64)

    X_train, y_train = expand(train_files)
    X_val, y_val = expand(val_files)

    clf = LogisticRegression(
        max_iter=300,
        class_weight="balanced",
        solver="lbfgs",
        C=args.C,
    )
    clf.fit(X_train, y_train)

    args.out_prefix.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(clf, str(args.out_prefix) + ".joblib")

    meta = {
        "feature_names": feature_names(),
        "train_files": sorted(train_files),
        "val_files": sorted(val_files),
        "train_ratio": args.train_ratio,
        "seed": args.seed,
        "C": args.C,
    }
    Path(str(args.out_prefix) + ".meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    y_tr_pred = clf.predict(X_train)
    print("=== train ===")
    print(classification_report(y_train, y_tr_pred, digits=4))
    print("train boundary F1:", f1_score(y_train, y_tr_pred, pos_label=1, zero_division=0))

    if len(val_files) and X_val.shape[0]:
        y_va_pred = clf.predict(X_val)
        print("=== val ===")
        print(classification_report(y_val, y_va_pred, digits=4))
        print("val boundary F1:", f1_score(y_val, y_va_pred, pos_label=1, zero_division=0))

    print("saved", str(args.out_prefix) + ".joblib")


if __name__ == "__main__":
    main()
```

---

## `scripts/eval_compare_rule.py`

```python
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
            val_files = set(v)
            restrict_val = True

    clf = joblib.load(args.model)

    f1_m_list, f1_r_list = [], []
    for path in sorted(args.records_dir.glob("*.json")):
        r = json.loads(path.read_text(encoding="utf-8"))
        if restrict_val and val_files is not None and r["source_file"] not in val_files:
            continue
        elems = r["element_seq"]
        gold = np.array(r["boundary"], dtype=np.int64)
        X = np.array([build_feature_vector(i, elems) for i in range(len(elems))], dtype=np.float64)
        pred_m = clf.predict(X)

        types = r["type_seq"]
        # 规则基线需要与标注同一 markdown 解析链；full_markdown 与 element_seq 一致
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

        f1_m_list.append(f1_score(gold, pred_m, pos_label=1, zero_division=0))
        f1_r_list.append(f1_score(gold, pred_r, pos_label=1, zero_division=0))

    if not f1_m_list:
        raise SystemExit("无评估样本（检查 val_files 或 records）")

    print("mean F1 model:", float(np.mean(f1_m_list)))
    print("mean F1 rule :", float(np.mean(f1_r_list)))
    print("docs:", len(f1_m_list))


if __name__ == "__main__":
    main()
```

---

## 空目录占位

创建 `data/raw/.gitkeep`、`data/records/.gitkeep`、`models/.gitkeep`（空文件即可）。

---

## 自检说明

1. `build_document_record` 产出的 `full_markdown` 与各 segment 拼接一致；`parse_markdown_text_with_types(full_markdown)` 的元素数可能与拼接序列略有差异（规则基线对比时 eval 使用记录内的 `type_seq`/`element_seq`，与 gold 对齐）。  
2. 若需 **严格同一全文再解析**，可后续改为：仅对整篇 `full_markdown` 解析一次，再用 segment 边界在元素轴上映射标签（第二期优化）。当前实现以「每段独立 parse」与 group_lib 训练习惯一致。

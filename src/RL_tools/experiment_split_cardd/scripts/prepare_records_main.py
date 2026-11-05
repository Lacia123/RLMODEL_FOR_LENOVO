from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Dict, List

# ========= 可改参数（按你的数据集修改） =========
# 支持两种输入：
# 1) XML 数据集目录（*.xml） -> 转 records
# 2) 已有 records 目录（*.json） -> 做校验并复制到目标目录
INPUT_MODE = "xml"  # 可选: "xml" | "records"

XML_DATASET_DIR = Path(
    r"c:\songql\songql2\MY_test_lab\topic_clustering\rl\env_online_data\real_data\new_card\card_xml"
)
RECORDS_DATASET_DIR = Path(
    r"c:\songql\songql2\MY_test_lab\topic_clustering\rl\env_online_data\rl\tools2\experiment_split_cardd\data\records"
)

OUTPUT_RECORDS_DIR = Path(
    r"c:\songql\songql2\MY_test_lab\topic_clustering\rl\env_online_data\rl\tools2\experiment_split_cardd\data\records_ready"
)
OVERWRITE_OUTPUT = True
# ============================================


def _bootstrap_imports() -> None:
    """保证可导入 experiment_split_cardd/lib 与 tools2。"""
    exp_root = Path(__file__).resolve().parents[1]
    if str(exp_root) not in sys.path:
        sys.path.insert(0, str(exp_root))
    from lib.bootstrap import ensure_tools2_importable

    ensure_tools2_importable()


def _ensure_clean_output(out_dir: Path, overwrite: bool) -> None:
    if out_dir.exists() and overwrite:
        for p in out_dir.glob("*.json"):
            p.unlink()
    out_dir.mkdir(parents=True, exist_ok=True)


def _validate_record_shape(rec: Dict) -> None:
    """校验记录是否可直接用于训练。"""
    required = ["source_file", "type_seq", "element_seq", "boundary"]
    for k in required:
        if k not in rec:
            raise ValueError(f"record 缺少字段: {k}")
    n = len(rec["element_seq"])
    if len(rec["type_seq"]) != n or len(rec["boundary"]) != n:
        raise ValueError("type_seq / element_seq / boundary 长度不一致")
    if n > 0 and int(rec["boundary"][0]) != 1:
        raise ValueError("首元素 boundary 必须为 1")


def _build_from_xml(xml_dir: Path, out_dir: Path) -> List[Path]:
    from lib.dataset_doc import assert_alignment, build_document_record

    xml_files = sorted(xml_dir.glob("*.xml"))
    if not xml_files:
        raise FileNotFoundError(f"未找到 xml 文件: {xml_dir}")

    outputs: List[Path] = []
    for x in xml_files:
        text = x.read_text(encoding="utf-8")
        rec = build_document_record(str(x), text)
        # 复用现有对齐校验，保证训练数据稳定。
        assert_alignment(rec)
        _validate_record_shape(rec)
        out_path = out_dir / f"{x.stem}.json"
        out_path.write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
        outputs.append(out_path)
    return outputs


def _normalize_from_records(records_dir: Path, out_dir: Path) -> List[Path]:
    json_files = sorted(records_dir.glob("*.json"))
    if not json_files:
        raise FileNotFoundError(f"未找到 record 文件: {records_dir}")

    outputs: List[Path] = []
    for f in json_files:
        rec = json.loads(f.read_text(encoding="utf-8"))
        _validate_record_shape(rec)
        out_path = out_dir / f.name
        out_path.write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
        outputs.append(out_path)
    return outputs


def main() -> None:
    _bootstrap_imports()
    _ensure_clean_output(OUTPUT_RECORDS_DIR, OVERWRITE_OUTPUT)

    if INPUT_MODE == "xml":
        outputs = _build_from_xml(XML_DATASET_DIR, OUTPUT_RECORDS_DIR)
    elif INPUT_MODE == "records":
        outputs = _normalize_from_records(RECORDS_DATASET_DIR, OUTPUT_RECORDS_DIR)
    else:
        raise ValueError(f"INPUT_MODE 非法: {INPUT_MODE}")

    print(f"done: {len(outputs)} records -> {OUTPUT_RECORDS_DIR}")


if __name__ == "__main__":
    main()


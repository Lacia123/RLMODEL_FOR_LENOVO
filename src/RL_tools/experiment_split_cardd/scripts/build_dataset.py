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
    """CLI: Step3 XML -> 训练记录 JSON（每文档一条）。"""
    p = argparse.ArgumentParser(description="从 Step3 XML 构建边界训练 JSON（每文档一条）")
    p.add_argument("--xml-dir", type=Path, required=True)
    p.add_argument("--out-dir", type=Path, required=True)
    args = p.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)

    xml_files = sorted(args.xml_dir.glob("*.xml"))
    if not xml_files:
        raise SystemExit(f"未找到 xml: {args.xml_dir}")

    for path in xml_files:
        # 每个 XML 独立构建一个 record，便于文档级切分训练/验证集。
        text = path.read_text(encoding="utf-8")
        rec = build_document_record(str(path), text)
        # 强制校验标签与元素序列对齐，避免静默数据错误进入训练阶段。
        assert_alignment(rec)
        out_path = args.out_dir / f"{path.stem}.json"
        out_path.write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
        print("wrote", out_path, "n=", len(rec["element_seq"]))


if __name__ == "__main__":
    main()

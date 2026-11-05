"""
文件说明:
- `tools2` 规则版 Step3 命令行入口。
- 负责解析参数并调用 `pipeline.run_rule_pipeline()`。

输入:
- 命令行参数：`input_dir`、`xml_dir`、`out_dir`、`mode`、`window`、`threshold`、`dump_group_lib_only` 等。

输出:
- 规则版 Step3 Markdown 文件或 `group_lib.json`。

引用说明:
- 直接依赖: `pipeline.py`。
- 主要被引用: 命令行执行与批处理脚本。
"""

from __future__ import annotations

import argparse

if __package__ in {None, ""}:
    import os
    import sys

    sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from tools2.pipeline import run_rule_pipeline
else:
    from .pipeline import run_rule_pipeline


def main():
    parser = argparse.ArgumentParser(description="Run rule-based step3 pipeline via tools2.")
    parser.add_argument("--input_dir", type=str, default=None)
    parser.add_argument("--xml_dir", type=str, default=None)
    parser.add_argument("--out_dir", type=str, default=None)
    parser.add_argument("--len_tol", type=int, default=100)
    parser.add_argument("--repeat_min_len", type=int, default=3)
    parser.add_argument("--repeat_max_len", type=int, default=15)
    parser.add_argument("--disable_step2_5", action="store_true")
    parser.add_argument("--step2_repeat_len_tol", type=int, default=100)
    parser.add_argument("--step2_repeat_min_len", type=int, default=3)
    parser.add_argument("--step2_repeat_max_len", type=int, default=15)
    parser.add_argument("--mode", type=str, default="weighted", choices=["weighted", "text"])
    parser.add_argument("--text_window", type=int, default=10)
    parser.add_argument("--text_threshold", type=float, default=0.001)
    parser.add_argument("--weighted_threshold", type=float, default=0.001)
    parser.add_argument("--dump_group_lib_only", action="store_true")
    args = parser.parse_args()

    outputs = run_rule_pipeline(
        input_dir=args.input_dir or None,
        xml_dir=args.xml_dir or None,
        out_dir=args.out_dir or None,
        len_tol=args.len_tol,
        repeat_min_len=args.repeat_min_len,
        repeat_max_len=args.repeat_max_len,
        enable_step2_5=not args.disable_step2_5,
        step2_repeat_len_tol=args.step2_repeat_len_tol,
        step2_repeat_min_len=args.step2_repeat_min_len,
        step2_repeat_max_len=args.step2_repeat_max_len,
        mode=args.mode,
        text_window=args.text_window,
        text_threshold=args.text_threshold,
        weighted_threshold=args.weighted_threshold,
        dump_group_lib_only=args.dump_group_lib_only,
    )
    for out in outputs:
        try:
            print(out)
        except UnicodeEncodeError:
            pass


if __name__ == "__main__":
    main()

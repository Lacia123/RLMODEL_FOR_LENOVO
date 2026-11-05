"""
文件说明:
- `tools2` step1/step2/step3 导出函数入口（参数调用）。
- 主要用于调试和对比各阶段输出，不参与核心算法实现。

输入:
- 函数参数：输入目录、模型路径、各阶段输出目录、分组容差。

输出:
- `md_step1`、`md_step2`、`md_step3` 三类导出文件。

引用说明:
- 直接依赖: `pipeline.py`。
- 主要被引用: Python 调试调用与结果核对流程。
"""

from __future__ import annotations

if __package__ in {None, ""}:
    import os
    import sys

    sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from RL_tools.pipeline import export_step_outputs
else:
    from .pipeline import export_step_outputs


def main(
    #input_dir: str | None = r"C:\songql\songql2\MY_test_lab\topic_clustering\rl\env_online_data\real_data\new_card\md",
    #input_dir: str | None = r"C:\songql\songql2\MY_test_lab\topic_clustering\rl\env_online_data\real_data\gen_md",
    input_dir : str | None = r"C:\songql\songql2\aigui3\src\api\endpoints\temp",
    xml_dir: str | None = None,
    model_path: str | None = None,
    step1_dir: str | None = None,
    step2_dir: str | None = None,
    step25_dir: str | None = None,
    step3_dir: str | None = None,
    step3_blocks_dir: str | None = None,
    len_tol: int = 100,
    repeat_min_len: int = 3,
    repeat_max_len: int = 15,
    enable_step2_5: bool = True,
    step2_repeat_len_tol: int = 100,
    step2_repeat_min_len: int = 3,
    step2_repeat_max_len: int = 15,
):
    outputs = export_step_outputs(
        input_dir=input_dir or None,
        xml_dir=xml_dir or None,
        model_path=model_path or None,
        step1_dir=step1_dir or None,
        step2_dir=step2_dir or None,
        step25_dir=step25_dir or None,
        step3_dir=step3_dir or None,
        step3_blocks_dir=step3_blocks_dir or None,
        len_tol=len_tol,
        repeat_min_len=repeat_min_len,
        repeat_max_len=repeat_max_len,
        enable_step2_5=enable_step2_5,
        step2_repeat_len_tol=step2_repeat_len_tol,
        step2_repeat_min_len=step2_repeat_min_len,
        step2_repeat_max_len=step2_repeat_max_len,
    )
    for group in ["step1", "step2", "step2.5", "step3", "step3_blocks"]:
        for out in outputs[group]:
            try:
                print(out)
            except UnicodeEncodeError:
                pass
    return outputs


if __name__ == "__main__":
    main()

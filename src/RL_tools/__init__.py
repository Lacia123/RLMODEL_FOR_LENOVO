"""
文件说明:
- `tools2` 核心包入口，统一导出 step1/2/3 的主流程接口。

输入:
- 无直接命令行输入，由外部 Python 调用导入。

输出:
- 导出 `run_grouping_pipeline`、`run_rule_pipeline`、`run_model_pipeline`、`export_step_outputs`，
- 以及直接面向业务使用的 Markdown 元素处理接口。

引用说明:
- 直接依赖: `pipeline.py`。
- 主要被引用: 外部脚本、交互调试、后续训练/评估代码。
"""

from .parser import (
    parse_markdown_file,
    parse_markdown_file_with_types,
    parse_markdown_text,
    parse_markdown_text_with_types,
)
from .export_step3_text import export_step3_from_markdown
from .pipeline import export_step_outputs, run_grouping_pipeline, run_model_pipeline, run_rule_pipeline

__all__ = [
    "parse_markdown_file",
    "parse_markdown_file_with_types",
    "parse_markdown_text",
    "parse_markdown_text_with_types",
    "export_step3_from_markdown",
    "export_step_outputs",
    "run_grouping_pipeline",
    "run_model_pipeline",
    "run_rule_pipeline",
]

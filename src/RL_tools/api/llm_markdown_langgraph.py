"""兼容入口：实现位于 ``llm_markdown_agent``（LangGraph + LangChain，独立于 ``llm_markdown_service``）。"""

from __future__ import annotations

import sys
from pathlib import Path

if __package__ in {None, ""}:
    _here = Path(__file__).resolve()
    _repo = next((p for p in _here.parents if (p / "src" / "utils" / "RL_tools").is_dir()), _here.parents[4])
    if str(_repo) not in sys.path:
        sys.path.insert(0, str(_repo))
    from src.utils.RL_tools.api.llm_markdown_agent import (
        build_llm_markdown_deep_graph,
        build_llm_markdown_graph,
        run_llm_markdown_agent,
        run_llm_markdown_deep_agent,
    )
else:
    from .llm_markdown_agent import (
        build_llm_markdown_deep_graph,
        build_llm_markdown_graph,
        run_llm_markdown_agent,
        run_llm_markdown_deep_agent,
    )

run_llm_markdown_langgraph = run_llm_markdown_agent

__all__ = [
    "build_llm_markdown_deep_graph",
    "build_llm_markdown_graph",
    "run_llm_markdown_agent",
    "run_llm_markdown_deep_agent",
    "run_llm_markdown_langgraph",
]

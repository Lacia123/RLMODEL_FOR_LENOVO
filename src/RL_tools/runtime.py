"""
文件说明:
- 统一维护 `tools2` 的路径常量、默认输入输出位置和基础文件系统工具。
- 不包含业务算法，只负责运行时公共支撑。

输入:
- 文件目录路径、XML 目录路径、模型目录路径等字符串参数。

输出:
- 标准路径常量、文件列表、确保目录存在后的路径。

引用说明:
- 直接依赖: `os`。
- 主要被引用: `pipeline.py`、`assignment_model.py`、`card_xml.py` 等全部核心模块。
"""

from __future__ import annotations

import os
from typing import List


CUR_DIR = os.path.dirname(os.path.abspath(__file__))
TEST2_DIR = os.path.dirname(CUR_DIR)
TOOLS_DIR = os.path.dirname(TEST2_DIR)
MODELS_DIR = os.path.join(CUR_DIR, "models")
CONFIG_PATH = os.path.join(CUR_DIR, "model_config.json")

DEFAULT_INPUT_DIR = os.path.join(CUR_DIR, "temp", "input_md")
DEFAULT_XML_DIR = os.path.join(CUR_DIR, "card_xml")
DEFAULT_TEMP_DIR = os.path.join(CUR_DIR, "temp")
DEFAULT_MODEL_PATH = os.path.join(MODELS_DIR, "linear_model.json")


def list_md_files(input_dir: str) -> List[str]:
    if not os.path.exists(input_dir):
        return []
    return [f for f in os.listdir(input_dir) if f.endswith(".md")]


def iter_xml_files(xml_dir: str) -> List[str]:
    if not os.path.exists(xml_dir):
        return []
    return [os.path.join(xml_dir, f) for f in os.listdir(xml_dir) if f.endswith(".xml")]


def ensure_dir(path: str) -> str:
    os.makedirs(path, exist_ok=True)
    return path

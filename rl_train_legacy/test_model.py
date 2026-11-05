"""
rl_core(env2) 推理/评测脚本（离线批测）。

用途
- 对训练得到的策略网络（EnhancedTokenActorCriticV7）做离线推理与指标汇总。
- 输入为 md_step3 目录（或单个 .md 文件），文件内包含已分组的 <card>...</card> 块。
- 对环境支持的卡片类型调用 RL 环境 CardEnv2 逐步 rollout，生成标签化输出（labeled.md），并写入 JSON 指标。
- 可选将 labeled.md 送入渲染服务生成整页 PNG 便于人工质检。

模型调用位置（便于协作时快速定位）
- 权重加载：test_model() -> _load_model()；网络结构定义见 _build_model()
- 策略网络前向：_run_block_rollout() 的 while 循环内：logits, _ = model(batch, card_type)

输入约定
- data_dir:
  - 目录：读取该目录下所有 .md（默认 TEST_DATA_DIR）
  - 单文件：仅测试该 .md
- 每个 .md 中的 <xxx>...</xxx> 视为“tag_block”；若 xxx 不是环境支持的卡片类型，则原样透传。

输出约定（默认输出到 TEST_OUTPUT_DIR/<model_tag>/）
- per_file_json/*.result.json：每文件明细（含每步 action/pred_label/reward/违规标记等）
- labeled_md/*.labeled.md：每文件标签化后的 Markdown（可用于回归或渲染）
- summary_<ts>.json / details_<ts>.json：本次批测汇总与全量明细
- rendered_pages/*.png：可选的整页渲染截图（需要渲染服务可用）
- image_label_fallback/*：可选的兜底纠正版本输出（见 TEST_ENABLE_IMAGE_LABEL_FALLBACK）

确定性
- TEST_DETERMINISTIC=True 时按 argmax 推理（便于复现实验/回归）；False 时按分布采样（便于观察策略多样性）。

环境对齐
- 推理时复用 rollout/_prepare_block_elements 与 state 构建逻辑，减少 train/test 解析漂移。
- step() 返回的 info 可能包含 prior_debug、episode_reward_addon（末步）、new_item_aligned（feedListCard）、
  mismatch_etype（类型错配时）等字段，均会被写入 per-step 记录，便于定位长尾错误。
"""
import datetime
import glob
import hashlib
import html
import json
import os
import random
import re
import sys
from collections import Counter
from copy import deepcopy
from typing import Dict, List, Optional, Set, Tuple
from urllib.parse import unquote

import numpy as np
import torch
from torch.distributions import Categorical


def _ensure_package_importable() -> None:
    """确保仓库根与本包目录在 sys.path。"""
    pkg_root = os.path.abspath(os.path.dirname(__file__))
    repo_root = os.path.abspath(os.path.join(pkg_root, ".."))
    for path in (repo_root, pkg_root):
        if path not in sys.path:
            sys.path.insert(0, path)


_ensure_package_importable()

if __package__ in {None, ""}:
    # 直接运行脚本时使用同级导入。
    from env import CardEnv2, CARD_ACTION_LABELS, is_multi_item_card, split_nested_action_label, split_mistakes_action_label
    from collate import collate_states_v7
    from config import DATA_DIR as DEFAULT_DATA_DIR, DEVICE as DEFAULT_DEVICE, MODEL_SAVE_PATH
    from model2 import EnhancedTokenActorCriticV7
    from preprocess import preprocess_elements, preprocess_markdown
    from rollout import _extract_training_blocks, _prepare_block_elements
    from state_rl import TYPE_LIST, _compute_embedding_flags, element_text
    from tools.parser import parse_markdown_text
    from tools.md_cut import tag_to_card_type, is_passthrough_card, cut_for_rl, passthrough_block_text
else:
    # 作为包模块运行时使用相对导入。
    from .env import CardEnv2, CARD_ACTION_LABELS, is_multi_item_card, split_nested_action_label, split_mistakes_action_label
    from .collate import collate_states_v7
    from .config import DATA_DIR as DEFAULT_DATA_DIR, DEVICE as DEFAULT_DEVICE, MODEL_SAVE_PATH
    from .model2 import EnhancedTokenActorCriticV7
    from .preprocess import preprocess_elements, preprocess_markdown
    from .rollout import _extract_training_blocks, _prepare_block_elements
    from .state_rl import TYPE_LIST, _compute_embedding_flags, element_text
    from .tools.parser import parse_markdown_text
    from .tools.md_cut import tag_to_card_type, is_passthrough_card, cut_for_rl, passthrough_block_text

try:
    from RL_tools.get_page_image import (
        base64_to_image,
        gen_base_64,
    )
except ImportError:  # pragma: no cover
    gen_base_64 = None  # type: ignore
    base64_to_image = None  # type: ignore

# =========================
# 运行配置（直接改这里）
# =========================
# 留空时自动使用 MODEL_SAVE_PATH 下最新 .pth
# 注意：旧权重（如 model2_epoch_16500.pth）与当前 19 卡动作空间不兼容，勿再硬编码。
TEST_MODEL_PATH = ""
# 默认沿用 config.DATA_DIR（普通 md 走 cut_for_rl；含子目录）
TEST_DATA_DIR = DEFAULT_DATA_DIR
# 输出目录
TEST_OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "model_test","")
# 设备：auto/cpu/cuda/cuda:0
TEST_DEVICE = "auto"
# True=argmax 推理，False=按概率采样
TEST_DETERMINISTIC = True
# True：严格复用 train/rollout 的 block 提取与元素准备链路
# - 统一走 preprocess_markdown -> _extract_training_blocks -> _prepare_block_elements
# - 不再额外对 ul/ol 做 li 展开
# - 已标注 <card>...</card> 也交给 _extract_training_blocks 统一处理
TEST_STRICT_TRAIN_PIPELINE = True
# 0 表示不固定随机种子
TEST_SEED = 0
# 生成 labeled.md 时，是否跳过非法元素：
# - True: 若 is_illegal_repeat 或 is_type_mismatch 为 True，则不写入该元素
# - False: 保留全部元素
TEST_SKIP_ILLEGAL_ELEMENTS_IN_MD = True
# 对处理好的 labeled.md 做后处理：
# - True: 若有连续两个同类型 group，则包裹为 <layout:row>...</layout:row>
# - False: 不做该后处理
TEST_WRAP_CONSECUTIVE_SAME_GROUPS_IN_ROW = True
# layout:row 结构相似度阈值（0~1）：
# - 同类型 group 还需内部标签结构相似度达到阈值才会包裹
TEST_LAYOUT_ROW_MIN_STRUCT_SIMILARITY = 0.5
# True：每个文件处理完后，将最终 labeled.md 全文 POST 到 markdown-evaluate，保存整页 PNG。
# 需本地启动渲染服务（默认 localhost:3001）；可用环境变量 MARKDOWN_EVALUATE_URL 覆盖。
TEST_RENDER_LABELED_MD_TO_IMAGE = False
# 截图保存目录：位于本次模型测试 output_dir 下（与 labeled_md 同级）
TEST_RENDER_IMAGES_SUBDIR = "rendered_pages"
# 兜底开关：模型处理后对 image/image-like 元素纠正标签
TEST_ENABLE_IMAGE_LABEL_FALLBACK = True
# 兜底开关：文本误入按钮标签（cta*）时，根据 env 期望标签纠正
TEST_ENABLE_TEXT_IN_BUTTON_FALLBACK = True
# 兜底结果单独输出子目录（位于本次 output_dir 下）
TEST_IMAGE_LABEL_FALLBACK_SUBDIR = "image_label_fallback"


def _sanitize_name(name: str) -> str:
    """
    将文件名/标题规整为适合作为 Windows 文件名的安全字符串。

    - 替换不允许的字符为下划线
    - 去掉末尾点号与空白
    - 空结果兜底为 "unnamed"
    """
    bad = '<>:"/\\|?*'
    out = "".join("_" if ch in bad else ch for ch in str(name))
    out = out.strip().strip(".")
    return out or "unnamed"


_TAG_OPEN_RE = re.compile(r"^\s*<([A-Za-z][\w:-]*)\s*>\s*$")
_TAG_CLOSE_RE = re.compile(r"^\s*</([A-Za-z][\w:-]*)\s*>\s*$")


def _normalize_tag_to_supported_card(tag_name: str) -> str:
    """将原始标签名归一化到 CARD_ACTION_LABELS；不支持则返回空串。"""
    if tag_to_card_type is not None:
        card = tag_to_card_type(tag_name)
        return card if card in CARD_ACTION_LABELS else ""
    if not tag_name:
        return ""
    low = str(tag_name).strip().lower()
    if low.startswith("card:"):
        low = low.split(":", 1)[1]
    for key in CARD_ACTION_LABELS.keys():
        if key.lower() == low:
            return key
    return ""


def _extract_blocks_with_passthrough(md_text: str) -> List[Dict]:
    """
    从原文中提取块并保留顺序：
    - raw_text: 非卡片块文本（原样透传）
    - tag_block: <xxx>...</xxx> 结构，包含 raw_block 与 inner_text
    """
    lines = str(md_text).splitlines()
    n = len(lines)
    i = 0
    items: List[Dict] = []
    text_buf: List[str] = []

    def flush_text_buf() -> None:
        if text_buf:
            items.append({"kind": "raw_text", "text": "\n".join(text_buf)})
            text_buf.clear()

    while i < n:
        line = lines[i]
        m_open = _TAG_OPEN_RE.fullmatch(line.strip())
        if not m_open:
            text_buf.append(line)
            i += 1
            continue

        # 命中标签块起始，先把之前积累的 raw_text 刷出。
        flush_text_buf()

        raw_tag = m_open.group(1)
        open_line_idx = i
        i += 1
        inner_lines: List[str] = []
        found_close = False
        while i < n:
            m_close = _TAG_CLOSE_RE.fullmatch(lines[i].strip())
            if m_close and m_close.group(1).lower() == raw_tag.lower():
                found_close = True
                break
            inner_lines.append(lines[i])
            i += 1

        if found_close:
            close_line_idx = i
            block_lines = lines[open_line_idx: close_line_idx + 1]
            items.append(
                {
                    "kind": "tag_block",
                    "raw_tag": raw_tag,
                    "supported_card": _normalize_tag_to_supported_card(raw_tag),
                    "inner_text": "\n".join(inner_lines),
                    "raw_block": "\n".join(block_lines),
                }
            )
            i += 1
        else:
            # 未闭合标签，按普通文本原样保留。
            text_buf.append(lines[open_line_idx])
            text_buf.extend(inner_lines)
            break

    flush_text_buf()
    return items


def _render_flat_tag_lines(
    *,
    label: str,
    content: str,
    elem_type: str,
    image_src: str,
    image_alt: str,
    struct_label: str,
    struct_href: str,
    parsed_label: str,
    parsed_href: str,
    indent: str = "  ",
) -> List[str]:
    """将一步预测渲染为扁平 XML 行（label 即为最终标签名）。"""
    rendered: List[str] = []

    if label in _CTA_LABELS:
        href = struct_href or parsed_href
        lb = struct_label or parsed_label
        if href:
            lb_norm = str(lb or "").strip()
            href_norm = str(href or "").strip()
            src_norm = str(image_src or "").strip()
            label_is_url_echo = bool(lb_norm) and (
                lb_norm == href_norm
                or (src_norm and lb_norm == src_norm)
            )
            if elem_type in {"link", "button", "a"} and (not lb_norm or label_is_url_echo):
                lb = "查看详情"
            inner = _xml_escape_text(lb) if lb else _xml_escape_text(href)
            rendered.append(
                f'{indent}<{label} href="{_xml_escape_attr(href)}">{inner}</{label}>'
            )
            return rendered
        if elem_type in {"link", "button", "a"} and content:
            btn_text = content.strip() or "查看详情"
            rendered.append(f"{indent}<{label}>{_xml_escape_text(btn_text)}</{label}>")
            return rendered

    if label in _IMAGE_SRC_LABELS or label == "image":
        if image_src:
            safe_src = _xml_escape_attr(image_src)
            safe_href = _xml_escape_attr(struct_href or parsed_href)
            href_attr = f' href="{safe_href}"' if safe_href else ""
            alt_attr = ""
            if image_alt and label == "image":
                alt_attr = f' alt="{_xml_escape_attr(image_alt)}"'
            rendered.append(f'{indent}<{label} src="{safe_src}"{alt_attr}{href_attr}></{label}>')
            return rendered
        if elem_type in {"image", "img"}:
            rendered.append(f"{indent}<{label}></{label}>")
            return rendered

    if _should_downgrade_film_visual(label, elem_type, struct_href or parsed_href, image_src):
        href = struct_href or parsed_href
        inner_text = struct_label or parsed_label or content
        rendered.append(
            f'{indent}<title href="{_xml_escape_attr(href)}">{_xml_escape_text(inner_text)}</title>'
        )
        return rendered

    if elem_type == "film":
        href = struct_href or parsed_href
        if href:
            inner_text = struct_label or parsed_label or content
            rendered.append(
                f'{indent}<{label} href="{_xml_escape_attr(href)}">{_xml_escape_text(inner_text)}</{label}>'
            )
            return rendered

    if "\n" in content:
        esc = _xml_escape_text(content)
        rendered.append(f"{indent}<{label}>\n{esc}\n{indent}</{label}>")
    else:
        inner = _xml_escape_text(content) if content else ""
        rendered.append(f"{indent}<{label}>{inner}</{label}>")
    return rendered


def _flush_showcase_item(lines: List[str], parent: str, child_lines: List[tuple], mistakes_type: Optional[str] = None) -> None:
    """将 Parent-child / mistakesCardItem 条目写成嵌套 XML。child_lines: [(child_name, [xml_lines]), ...]"""
    if not parent or not child_lines:
        return
    if parent == "mistakesCardItem" and mistakes_type:
        lines.append(f'  <mistakesCardItem type="{mistakes_type}">')
        for _, ls in child_lines:
            lines.extend(ls)
        lines.append("  </mistakesCardItem>")
        return
    lines.append(f"  <{parent}>")
    if parent == "commonListItem":
        icon_parts = [(c, ls) for c, ls in child_lines if c == "icon"]
        other_parts = [(c, ls) for c, ls in child_lines if c != "icon"]
        for _, ls in icon_parts:
            lines.extend(ls)
        if other_parts:
            lines.append("    <layout:column>")
            for _, ls in other_parts:
                lines.extend(ls)
            lines.append("    </layout:column>")
    else:
        for _, ls in child_lines:
            lines.extend(ls)
    lines.append(f"  </{parent}>")


def _render_labeled_block_md(block_result: Dict, skip_illegal_in_md: bool = False) -> List[str]:
    """
    将单个 block 的预测结果渲染成"附标签"的文本片段。
    - CTA 类：<cta_primary href="...">文案</cta_primary>（与 card 样例一致）
    - 图片类：<avatar src="..."></avatar> / <cover_image src="..."></cover_image>
    - showcase 条目：Parent-child 动作名还原为嵌套 XML（如 commonListItem-icon）
    - 其余：<label>content</label>
    - feedListCard：与 train.generate_xml_from_block 一致，按每步 action（new_item）与
      title/subtitle 切换插入 <items> / </items>，与策略动作对齐。
    """
    card_type = str(block_result.get("card_type", "unknownCard"))
    # 以 '[' 开头的 card（如 [table:commonStyle]）用方括号标签，不加 <>
    if card_type.startswith("["):
        tag_open = card_type
        tag_close = f"[/{card_type}]"
    else:
        tag_open = f"<{card_type}>"
        tag_close = f"</{card_type}>"
    steps = block_result.get("steps", []) or []

    if card_type in _COMMON_STYLE_SINGLE_CARD_COLUMN_LABELS:
        column_labels = _COMMON_STYLE_SINGLE_CARD_COLUMN_LABELS[card_type]
        lines: List[str] = [tag_open]
        icon_lines: List[str] = []
        column_lines: List[str] = []
        tail_lines: List[str] = []

        for step in steps:
            label = _normalize_output_label(str(step.get("pred_label", "")).strip() or "unknown_label")
            skip_body = skip_illegal_in_md and (
                bool(step.get("is_illegal_repeat", False)) or bool(step.get("is_type_mismatch", False))
            )
            if skip_body:
                continue

            content = str(step.get("element_text", "")).strip()
            elem_type = str(step.get("element_type", "")).strip().lower()
            image_src = str(step.get("element_src", "") or "").strip()
            struct_label = str(step.get("element_label", "") or "").strip()
            struct_href = str(step.get("element_href", "") or "").strip()
            if not image_src:
                image_src = _extract_image_src_from_text(content)

            parsed_label = ""
            parsed_href = ""
            if not struct_href:
                parsed_label, parsed_href = _parse_label_href_from_content(content)

            indent = "    " if label in column_labels else "  "
            rendered = _render_flat_tag_lines(
                label=label,
                content=content,
                elem_type=elem_type,
                image_src=image_src,
                image_alt=str(step.get("element_alt", "") or "").strip(),
                struct_label=struct_label,
                struct_href=struct_href,
                parsed_label=parsed_label,
                parsed_href=parsed_href,
                indent=indent,
            )

            if label == "icon":
                icon_lines.extend(rendered)
            elif label in column_labels:
                column_lines.extend(rendered)
            else:
                tail_lines.extend(rendered)

        lines.extend(icon_lines)
        if column_lines:
            lines.append("  <layout:column>")
            lines.extend(column_lines)
            lines.append("  </layout:column>")
        lines.extend(tail_lines)
        lines.append(tag_close)
        return lines

    lines: List[str] = [tag_open]
    in_items = False
    pending_parent: Optional[str] = None
    pending_mistakes_type: Optional[str] = None
    pending_children: List[tuple] = []  # (child_name, [xml_lines])

    def _feedlist_apply_items_state(label: str, action: object) -> None:
        nonlocal in_items
        av = action
        is_new_item = (av[0] == 1) if isinstance(av, (list, tuple)) and len(av) >= 1 else False
        is_card_level = label in ("title", "subtitle")
        if is_card_level:
            if in_items:
                lines.append("  </items>")
                in_items = False
            return
        if is_new_item:
            if in_items:
                lines.append("  </items>")
            lines.append("  <items>")
            in_items = True
        elif not in_items:
            lines.append("  <items>")
            in_items = True

    def _flush_pending_item() -> None:
        nonlocal pending_parent, pending_children, pending_mistakes_type
        _flush_showcase_item(
            lines,
            pending_parent or "",
            pending_children,
            mistakes_type=pending_mistakes_type,
        )
        pending_parent = None
        pending_mistakes_type = None
        pending_children = []

    def _should_start_new_item(parent: str, child: str, mistakes_type: Optional[str] = None) -> bool:
        if pending_parent is None:
            return False
        if pending_parent != parent:
            return True
        if parent == "mistakesCardItem" and pending_mistakes_type != mistakes_type:
            return True
        existing = [c for c, _ in pending_children]
        if parent == "doubleImageItem" and child == "image":
            return existing.count("image") >= 2
        return child in existing

    for step in steps:
        label = _normalize_output_label(str(step.get("pred_label", "")).strip() or "unknown_label")
        if is_multi_item_card(card_type):
            _feedlist_apply_items_state(label, step.get("action"))

        skip_body = skip_illegal_in_md and (
            bool(step.get("is_illegal_repeat", False)) or bool(step.get("is_type_mismatch", False))
        )
        if skip_body:
            continue

        content = str(step.get("element_text", "")).strip()
        elem_type = str(step.get("element_type", "")).strip().lower()
        image_src = str(step.get("element_src", "") or "").strip()
        image_alt = str(step.get("element_alt", "") or "").strip()
        struct_label = str(step.get("element_label", "") or "").strip()
        struct_href = str(step.get("element_href", "") or "").strip()
        if not image_src:
            image_src = _extract_image_src_from_text(content)

        parsed_label = ""
        parsed_href = ""
        if not struct_href:
            parsed_label, parsed_href = _parse_label_href_from_content(content)

        mistakes = split_mistakes_action_label(label)
        if mistakes:
            sev, field = mistakes
            if _should_start_new_item("mistakesCardItem", field, mistakes_type=sev):
                _flush_pending_item()
            child_lines = _render_flat_tag_lines(
                label=field,
                content=content,
                elem_type=elem_type,
                image_src=image_src,
                image_alt=image_alt,
                struct_label=struct_label,
                struct_href=struct_href,
                parsed_label=parsed_label,
                parsed_href=parsed_href,
                indent="    ",
            )
            pending_parent = "mistakesCardItem"
            pending_mistakes_type = sev
            pending_children.append((field, child_lines))
            continue

        parent, child = split_nested_action_label(label)
        if parent:
            if _should_start_new_item(parent, child):
                _flush_pending_item()
            # image_group 一步展开为多张 image 子标签
            group_images = step.get("element_images") or []
            if (
                parent in {"doubleImageItem", "imageTextItem"}
                and child == "image"
                and isinstance(group_images, list)
                and len(group_images) >= 2
            ):
                for im in group_images:
                    if not isinstance(im, dict):
                        continue
                    if _should_start_new_item(parent, child):
                        _flush_pending_item()
                    im_src = str(im.get("src") or "").strip()
                    im_alt = str(im.get("alt") or "").strip()
                    im_href = str(im.get("href") or "").strip()
                    child_lines = _render_flat_tag_lines(
                        label=child,
                        content="",
                        elem_type="image",
                        image_src=im_src,
                        image_alt=im_alt,
                        struct_label="",
                        struct_href=im_href,
                        parsed_label="",
                        parsed_href="",
                        indent="    ",
                    )
                    pending_parent = parent
                    pending_children.append((child, child_lines))
                continue

            child_indent = "      " if parent == "commonListItem" and child != "icon" else "    "
            child_lines = _render_flat_tag_lines(
                label=child,
                content=content,
                elem_type=elem_type,
                image_src=image_src,
                image_alt=image_alt,
                struct_label=struct_label,
                struct_href=struct_href,
                parsed_label=parsed_label,
                parsed_href=parsed_href,
                indent=child_indent,
            )
            pending_parent = parent
            pending_children.append((child, child_lines))
            continue

        _flush_pending_item()
        lines.extend(
            _render_flat_tag_lines(
                label=label,
                content=content,
                elem_type=elem_type,
                image_src=image_src,
                image_alt=image_alt,
                struct_label=struct_label,
                struct_href=struct_href,
                parsed_label=parsed_label,
                parsed_href=parsed_href,
                indent="  ",
            )
        )

    _flush_pending_item()
    if is_multi_item_card(card_type) and in_items:
        lines.append("  </items>")
    lines.append(tag_close)
    return lines


def _build_labeled_file_markdown(file_name: str, file_result: Dict) -> str:
    """
    构建单文件 labeled markdown：
    - 顶部写文件级统计
    - 每个 block 输出预测后的标签化内容
    """
    lines: List[str] = []
    # lines.append(f"# Labeled Output - {file_name}")
    # lines.append("")
    # lines.append(f"- block_count: {file_result.get('block_count', 0)}")
    # lines.append(f"- step_count: {file_result.get('step_count', 0)}")
    # lines.append(f"- total_reward: {file_result.get('total_reward', 0.0)}")
    # lines.append(f"- avg_reward: {file_result.get('avg_reward', 0.0)}")
    # lines.append(f"- illegal_repeat_rate: {file_result.get('illegal_repeat_rate', 0.0)}")
    # lines.append(f"- type_mismatch_rate: {file_result.get('type_mismatch_rate', 0.0)}")
    #lines.append("")

    blocks = file_result.get("blocks", []) or []
    for bi, block in enumerate(blocks):
        # lines.append(
        #     f"## Block {bi} | card={block.get('card_type')} | "
        #     f"steps={block.get('step_count', 0)} | avg_reward={block.get('avg_reward', 0.0):.4f}"
        # )
        lines.append("")
        lines.extend(_render_labeled_block_md(block))
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _join_labeled_output(parts: List[str]) -> str:
    """
    将按顺序收集的输出片段合并为最终 labeled markdown。
    """
    out = "\n".join([p for p in parts if p is not None])
    return out.rstrip() + "\n"


def _try_save_labeled_md_as_rendered_png(labeled_md: str, png_path: str) -> Tuple[bool, str]:
    """
    调用 get_page_image：将 labeled_md 发到渲染服务并写入 png_path。
    仅在 TEST_RENDER_LABELED_MD_TO_IMAGE 为 True 时由上层调用。

    Returns:
        (True, 说明) 成功；(False, 错误信息) 失败。
    """
    if gen_base_64 is None or base64_to_image is None:
        return False, "get_page_image 未导入（检查 topic_clustering...tools2.get_page_image）"
    result = gen_base_64(labeled_md)
    if not result.get("base64Image"):
        err = str(result.get("error", "empty base64Image"))
        if result.get("hint"):
            err = f"{err}\n{result['hint']}"
        return False, err
    parent = os.path.dirname(os.path.abspath(png_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    n = base64_to_image(result, png_path)
    if n < 0:
        return False, "base64 解码或写文件失败"
    return True, f"wrote {n} bytes"


def _item_to_text(item: Dict) -> str:
    """
    将 _extract_blocks_with_passthrough 产出的结构单元还原为可拼接的 Markdown 文本片段。
    """
    if item.get("kind") == "raw_text":
        return str(item.get("text", ""))
    if item.get("kind") == "tag_block":
        return str(item.get("raw_block", ""))
    return ""


def _wrap_consecutive_same_groups_with_row(md_text: str) -> str:
    """
    对已生成的 labeled markdown 做后处理：
    - 若存在“连续两个同类型 group”（中间允许空白行），
      则将这两个 group 包裹为 <layout:row>...</layout:row>。
    """
    items = _extract_blocks_with_passthrough(md_text)
    out_parts: List[str] = []
    i = 0
    n = len(items)

    while i < n:
        cur = items[i]
        if cur.get("kind") != "tag_block":
            out_parts.append(_item_to_text(cur))
            i += 1
            continue

        j = i + 1
        has_blank_gap = False
        if j < n and items[j].get("kind") == "raw_text" and str(items[j].get("text", "")).strip() == "":
            has_blank_gap = True
            j += 1

        if (
            j < n
            and items[j].get("kind") == "tag_block"
            and str(cur.get("raw_tag", "")).lower() == str(items[j].get("raw_tag", "")).lower()
            and _is_group_structure_similar(
                cur,
                items[j],
                min_similarity=float(TEST_LAYOUT_ROW_MIN_STRUCT_SIMILARITY),
            )
        ):
            out_parts.append("<layout:row>")
            out_parts.append(str(cur.get("raw_block", "")).strip("\n"))
            if has_blank_gap:
                out_parts.append("")
            out_parts.append(str(items[j].get("raw_block", "")).strip("\n"))
            out_parts.append("</layout:row>")
            out_parts.append("")
            i = j + 1
            continue

        out_parts.append(_item_to_text(cur))
        i += 1

    return _join_labeled_output(out_parts)


def _extract_inner_tag_sequence(inner_text: str) -> List[str]:
    """
    提取 group 内部标签序列，例如:
    <image ...></image><title>..</title> -> ["image","title"]。
    """
    s = str(inner_text or "")
    return [m.group(1).lower() for m in re.finditer(r"<([A-Za-z][\w:-]*)\b[^>]*>", s)]


def _multiset_jaccard(a: List[str], b: List[str]) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    ca, cb = Counter(a), Counter(b)
    keys = set(ca.keys()) | set(cb.keys())
    inter = sum(min(ca.get(k, 0), cb.get(k, 0)) for k in keys)
    union = sum(max(ca.get(k, 0), cb.get(k, 0)) for k in keys)
    return float(inter) / float(union) if union > 0 else 0.0


def _positional_similarity(a: List[str], b: List[str]) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    m = min(len(a), len(b))
    mx = max(len(a), len(b))
    same_pos = sum(1 for i in range(m) if a[i] == b[i])
    return float(same_pos) / float(mx) if mx > 0 else 0.0


def _is_group_structure_similar(item_a: Dict, item_b: Dict, min_similarity: float) -> bool:
    """
    判断两个同类型 group 的内部结构是否相似。
    综合考虑：
    - 位置相似度（同位置标签一致比例）
    - 标签组成相似度（多重集合 Jaccard）
    """
    seq_a = _extract_inner_tag_sequence(str(item_a.get("inner_text", "")))
    seq_b = _extract_inner_tag_sequence(str(item_b.get("inner_text", "")))
    if not seq_a or not seq_b:
        return False
    score = max(_positional_similarity(seq_a, seq_b), _multiset_jaccard(seq_a, seq_b))
    return score >= float(min_similarity)


def _extract_image_src_from_text(text: str) -> str:
    """
    从文本中兜底提取图片 URL，兼容两种常见格式：
    1) parser 文本: "alt:..., src:https://..."
    2) markdown: "![alt](https://...)"
    """
    s = str(text or "").strip()
    if not s:
        return ""
    m = re.search(r"src:\s*(https?://[^\s>]+)", s, flags=re.IGNORECASE)
    if m:
        return m.group(1).strip().rstrip(")")
    m = re.search(r"!\[[^\]]*\]\((https?://[^)\s]+)\)", s)
    if m:
        return m.group(1).strip()
    return ""


# 与 card 规范一致：CTA 用 href 属性，正文为按钮文案
_CTA_LABELS = frozenset({
    "cta_primary", "cta_secondary", "cta",
    "primaryAction", "secondaryAction", "commit", "commitWide",
    "cornerIconAction", "link", "button",
})

_IMAGE_SRC_LABELS = frozenset({
    "image", "cover_image", "preview", "topImage", "backgroundImage",
    "visual", "primary_image", "secondary_image",
    "imageTextItem-image", "doubleImageItem-image",
    "item_image", "double_image",
})

_IMAGE_FILE_EXTENSIONS = (
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg", ".avif", ".heic",
)

_COMMON_STYLE_SINGLE_CARD_COLUMN_LABELS = {
    "commonStyleServiceListDesc": frozenset({"title", "desc"}),
}


def _normalize_output_label(label: str) -> str:
    """统一输出标签，避免继续产出已废弃的 commitWide。"""
    return "commit" if str(label or "").strip() == "commitWide" else str(label or "").strip()


def _parse_label_href_from_content(text: str) -> Tuple[str, str]:
    """
    从 grouping.to_json_element 产出的 link/button 文本解析 (label, href)。
    支持: "label:继续持有, href:https://..." / "label:课件, href:ding://..." /
    "[文本](url)" / 纯 URL。
    """
    s = str(text or "").strip()
    if not s:
        return "", ""
    m = re.match(
        r"label:\s*(.*?),\s*href:\s*(\S+)",
        s,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if m:
        lb, href = m.group(1).strip(), m.group(2).strip().rstrip(")")
        return lb, href
    m2 = re.match(r"\[([^\]]*)\]\(([^)\s]+)\)", s)
    if m2:
        return m2.group(1).strip(), m2.group(2).strip()
    if re.fullmatch(r"[A-Za-z][A-Za-z0-9+.\-]*://\S+", s):
        return s, s
    return "", ""


def _href_points_to_image_asset(href: str) -> bool:
    raw = str(href or "").strip()
    if not raw:
        return False
    decoded = unquote(raw).lower()
    return any(ext in decoded for ext in _IMAGE_FILE_EXTENSIONS)


def _should_downgrade_film_visual(label: str, elem_type: str, href: str, image_src: str) -> bool:
    """film 被预测到图片槽，但实际是文档链接时，降级为普通文本元素。"""
    if str(label or "").strip() not in _IMAGE_SRC_LABELS:
        return False
    if str(elem_type or "").strip().lower() != "film":
        return False
    if str(image_src or "").strip():
        return False
    return not _href_points_to_image_asset(href)


def _xml_escape_attr(val: str) -> str:
    return html.escape(str(val or ""), quote=True)


def _xml_escape_text(val: str) -> str:
    return html.escape(str(val or ""), quote=False)


def _expected_image_label_for_card(card_type: str) -> str:
    """
    根据 card_type 返回 image 元素的首选标签；若不适配则返回空串。
    """
    labels = CARD_ACTION_LABELS.get(str(card_type), []) or []
    if not labels:
        return ""
    prefer = {
        "heroCard": ["cover_image"],
        "summaryCard": ["topImage", "preview", "backgroundImage"],
        "pairedImageTextCard": ["primary_image", "secondary_image"],
        "showcaseCard": [
            "preview", "imageTextItem-image", "doubleImageItem-image",
        ],
        "commonStyleServiceListDesc": ["icon"],
    }.get(str(card_type), [])
    for name in prefer:
        if name in labels:
            return name
    return ""


def _build_step_element_for_env(step: Dict) -> Dict:
    et = str(step.get("element_type", "")).strip().lower()
    return {
        "type": et,
        "content": str(step.get("element_text", "") or ""),
        "text": str(step.get("element_text", "") or ""),
        "src": str(step.get("element_src", "") or ""),
        "alt": str(step.get("element_alt", "") or ""),
        "label": str(step.get("element_label", "") or ""),
        "href": str(step.get("element_href", "") or ""),
    }


def _expected_labels_from_env(card_type: str, step: Dict) -> List[str]:
    """
    复用 env 的 _expected_labels 逻辑，返回该元素在当前 card_type 下的候选标签。
    """
    try:
        el = _build_step_element_for_env(step)
        env = CardEnv2(card_type, "", [el])
        exp = env._expected_labels(el)  # noqa: SLF001 - 测试脚本复用环境内部先验逻辑
        labels = CARD_ACTION_LABELS.get(card_type, []) or []
        ordered = [lb for lb in labels if lb in exp]
        return ordered
    except Exception:
        return []


def _should_fix_text_in_button(step: Dict) -> bool:
    label = str(step.get("pred_label", "")).strip()
    if label not in _CTA_LABELS:
        return False
    et = str(step.get("element_type", "")).strip().lower()
    # link/button 本身允许落在 cta；其余类型（尤其 paragraph/heading）才视为疑似误放。
    if et in {"link", "button", "a"}:
        return False
    href = str(step.get("element_href", "") or "").strip()
    if href:
        return False
    text = str(step.get("element_text", "") or "").strip()
    # 纯 URL 文本仍允许 cta。
    if re.fullmatch(r"https?://\S+", text):
        return False
    return True


def _pick_non_cta_label_from_env(card_type: str, step: Dict) -> str:
    candidates = _expected_labels_from_env(card_type, step)
    for lb in candidates:
        if lb not in _CTA_LABELS:
            return lb
    return ""


def _apply_image_label_fallback_to_block(block_result: Dict) -> Tuple[Dict, int]:
    """
    对单个 block 的 steps 执行 image 标签兜底纠正。
    - image/img: 纠正到当前 card 的首选图片槽位；
    - film: 若误入图片槽位但 href 实际是文档资源，则回退为普通 title。
    """
    corrected = deepcopy(block_result)
    card_type = str(corrected.get("card_type", ""))
    expected_label = _expected_image_label_for_card(card_type)
    if not expected_label:
        corrected["image_label_fallback_corrections"] = 0
        return corrected, 0

    cnt = 0
    steps = corrected.get("steps", []) or []
    for st in steps:
        et = str(st.get("element_type", "")).strip().lower()
        old = str(st.get("pred_label", "")).strip()
        href = str(st.get("element_href", "") or "").strip()
        image_src = str(st.get("element_src", "") or "").strip()

        if et in {"image", "img"}:
            if old == expected_label:
                continue
            st["pred_label_before_fallback"] = old
            st["pred_label"] = expected_label
            st["image_label_fallback_applied"] = True
            cnt += 1
            continue

        if et == "film" and _should_downgrade_film_visual(old, et, href, image_src):
            st["pred_label_before_fallback"] = old
            st["pred_label"] = "title"
            st["image_label_fallback_applied"] = True
            cnt += 1
    corrected["image_label_fallback_corrections"] = int(cnt)
    return corrected, cnt


def _apply_text_in_button_fallback_to_block(block_result: Dict) -> Tuple[Dict, int]:
    """
    对单个 block 做“文本误入按钮标签”纠正：
    - 仅处理 pred_label 在 cta 集合内，但元素并非 link/button/a 的步骤；
    - 目标标签由 env._expected_labels 产生，并优先选择非 cta 标签。
    """
    corrected = deepcopy(block_result)
    card_type = str(corrected.get("card_type", ""))
    cnt = 0
    steps = corrected.get("steps", []) or []
    for st in steps:
        if not _should_fix_text_in_button(st):
            continue
        new_label = _pick_non_cta_label_from_env(card_type, st)
        if not new_label:
            continue
        old = str(st.get("pred_label", "")).strip()
        if old == new_label:
            continue
        st["pred_label_before_text_button_fallback"] = old
        st["pred_label"] = new_label
        st["text_in_button_fallback_applied"] = True
        cnt += 1
    corrected["text_in_button_fallback_corrections"] = int(cnt)
    return corrected, cnt


def _build_labeled_md_and_blocks_from_render_units(
    render_units: List[Dict],
    skip_illegal_in_md: bool = False,
    apply_image_label_fallback: bool = False,
) -> Tuple[str, List[Dict], int]:
    """
    从渲染单元构建 labeled.md，同时返回用于写 JSON 的 block 列表。
    """
    parts: List[str] = []
    blocks: List[Dict] = []
    correction_count = 0
    for unit in render_units:
        kind = str(unit.get("kind", ""))
        if kind in {"raw_text", "raw_block"}:
            text = str(unit.get("text", "")).strip("\n")
            if text:
                parts.append(text)
                parts.append("")
            continue
        if kind != "model_block":
            continue
        block = unit.get("block_result", {}) or {}
        use_block = block
        if apply_image_label_fallback:
            use_block, c = _apply_image_label_fallback_to_block(block)
            correction_count += int(c)
            if bool(TEST_ENABLE_TEXT_IN_BUTTON_FALLBACK):
                use_block, c2 = _apply_text_in_button_fallback_to_block(use_block)
                correction_count += int(c2)
        blocks.append(use_block)
        parts.extend(_render_labeled_block_md(use_block, skip_illegal_in_md=skip_illegal_in_md))
        parts.append("")
    labeled_md = _join_labeled_output(parts)
    if bool(TEST_WRAP_CONSECUTIVE_SAME_GROUPS_IN_ROW):
        labeled_md = _wrap_consecutive_same_groups_with_row(labeled_md)
    return labeled_md, blocks, int(correction_count)


def _set_seeds(seed: int) -> None:
    """
    固定随机性以便复现实验。

    说明：
    - 仅当 seed>0 时生效；seed<=0 视为“不固定”。
    - 覆盖 random / numpy / torch；若 CUDA 可用则同时固定 cuda seed。
    """
    if seed <= 0:
        return
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def _normalize_device_arg(device_arg: str) -> torch.device:
    """
    将用户配置的 device 字符串规范化为 torch.device。

    支持：
    - auto/空：使用 config.DEFAULT_DEVICE
    - cpu
    - cuda/gpu（若无 CUDA 自动回落到 cpu）
    - cuda:0 / cuda:1 ...
    """
    d = (device_arg or "").strip().lower()
    if d in {"", "auto"}:
        return DEFAULT_DEVICE
    if d in {"cpu"}:
        return torch.device("cpu")
    if d in {"gpu", "cuda"}:
        return torch.device("cuda:0" if torch.cuda.is_available() else "cpu")
    if d.startswith("cuda"):
        return torch.device(d if torch.cuda.is_available() else "cpu")
    return torch.device("cpu")


def _find_latest_model(models_root: str) -> Optional[str]:
    """
    在 models_root 下递归寻找最新的 .pth checkpoint（按修改时间倒序）。
    """
    if not os.path.isdir(models_root):
        return None
    candidates = glob.glob(os.path.join(models_root, "**", "*.pth"), recursive=True)
    if not candidates:
        return None
    candidates.sort(key=os.path.getmtime, reverse=True)
    return candidates[0]


def _build_model_output_tag(model_path: str) -> str:
    """
    从模型路径提取输出目录标签：<模型日期>_epoch_<模型epoch>
    例如：
    - .../models/20260326_190545/model2_epoch_50.pth
      -> 20260326_190545_epoch_50
    """
    model_path = os.path.abspath(model_path)
    run_dir_name = os.path.basename(os.path.dirname(model_path))
    file_name = os.path.basename(model_path)

    # 日期优先取父目录；若不匹配，再尝试从文件名中提取。
    date_match = re.fullmatch(r"\d{8}_\d{6}", run_dir_name)
    if date_match:
        model_date = run_dir_name
    else:
        m = re.search(r"(\d{8}_\d{6})", file_name)
        model_date = m.group(1) if m else "unknown_date"

    # epoch 从文件名提取，兼容 model2_epoch_50.pth / xxx-epoch-50.pth 等。
    em = re.search(r"epoch[_-]?(\d+)", file_name, flags=re.IGNORECASE)
    model_epoch = em.group(1) if em else "unknown"
    return f"{model_date}_epoch_{model_epoch}"


def _build_model(device: torch.device, force_multi_item_cards: Optional[Set[str]] = None) -> EnhancedTokenActorCriticV7:
    """
    构建与训练侧同构的网络结构（不含权重加载）。

    说明：
    - action_dims 基于 CARD_ACTION_LABELS 动态构建，确保各 card_type 的动作空间一致。
    - hidden_dim / num_res_blocks 需与训练脚本一致，否则会导致 load_state_dict 维度不匹配。
    """
    action_dims = {ct: len(labels) for ct, labels in CARD_ACTION_LABELS.items()}
    model = EnhancedTokenActorCriticV7(
        num_element_types=len(TYPE_LIST),
        num_card_types=len(action_dims),
        num_labels=max(len(v) for v in CARD_ACTION_LABELS.values()),
        action_dims=action_dims,
        force_multi_item_cards=set(force_multi_item_cards or []),
        hidden_dim=512,
        num_res_blocks=3,
    ).to(device)
    return model


def _load_model(model_path: str, device: torch.device) -> EnhancedTokenActorCriticV7:
    """
    加载模型权重并切换到 eval()。

    兼容两种保存格式：
    - checkpoint={"model": state_dict}
    - 直接保存的 state_dict
    """
    ckpt_obj = torch.load(model_path, map_location=device)
    state_dict = ckpt_obj["model"] if isinstance(ckpt_obj, dict) and "model" in ckpt_obj else ckpt_obj
    force_multi_item_cards: Set[str] = set()
    legacy_cards = {
        "commonStyleServiceListDesc",
    }
    for ct in legacy_cards:
        if any(f"policy_heads.{ct}.new_item_head" in k for k in state_dict.keys()):
            force_multi_item_cards.add(ct)
    model = _build_model(device, force_multi_item_cards=force_multi_item_cards)
    model.load_state_dict(state_dict, strict=True)
    model.eval()
    return model


def _get_illegal_mask_from_state(state: dict, action_dim: int, device: torch.device) -> torch.Tensor:
    """
    从 state.label_status[*].blocked 构造“标签维度”的非法动作掩码。

    Returns:
        shape=[action_dim] 的 bool Tensor，True 表示该标签动作应被屏蔽。
    """
    ls = state.get("label_status", []) if isinstance(state, dict) else []
    arr = np.zeros(action_dim, dtype=np.float32)
    for i in range(min(len(ls), action_dim)):
        arr[i] = float(ls[i].get("blocked", 0))
    return torch.tensor(arr > 0.5, dtype=torch.bool, device=device)


def _mask_logits(logits_1d: torch.Tensor, illegal_mask: torch.Tensor) -> torch.Tensor:
    """
    对非法动作赋极小值，避免被采样到。

    说明：
    - 若 illegal_mask 全 True，则不做掩码以避免 softmax 产生 NaN。
    """
    masked = logits_1d.clone()
    if illegal_mask.numel() == 0:
        return masked
    if torch.all(illegal_mask):
        return masked
    masked[illegal_mask] = -1e9
    return masked


def _pick_action(
    logits,
    state: dict,
    card_type: str,
    labels: List[str],
    deterministic: bool,
    device: torch.device,
) -> Tuple[object, str, float]:
    """
    从策略网络输出的 logits 中选出本步动作（不调用 model，仅解码）。

    Args:
        logits: model(batch, card_type) 的 actor 输出。feedListCard 为二元组
            (new_item_logits, label_logits)；其余卡片为形状 [1, num_labels] 的标签 logits。
        state: 当前 env 状态，用于从 label_status 构造「标签维度」非法动作掩码。
        card_type: 当前块卡片类型，决定动作空间是双头还是单头。
        labels: 与 env.labels 一致，用于把标签下标映射为 pred_label 字符串。
        deterministic: True 时对各头分别 argmax；False 时按 Categorical 采样。
        device: 与 logits 同设备，供掩码张量创建。

    Returns:
        (action, pred_label, confidence)
        - action: feedListCard 为 (a_new, a_label)，a_new∈{0,1} 表示是否新开 <items>；
          其它卡片为 int，即选中的标签下标。
        - pred_label: 选中的布局标签名（feedListCard 仅对应标签头，与 a_new 无关）。
        - confidence: 所返回 pred_label 在「已掩码后的 label_logits」上的 softmax 概率；
          feedListCard 下不对 new_item 头单独返回置信度。

    说明:
        非法标签由 state.label_status[*].blocked 驱动，仅作用于标签 logits；
        new_item 头当前不做同类掩码（与训练侧策略头一致时可再对齐）。
    """
    if is_multi_item_card(card_type):
        new_item_logits, label_logits = logits
        new_item_logits = new_item_logits.squeeze(0)
        label_logits = label_logits.squeeze(0)
        illegal_mask = _get_illegal_mask_from_state(state, len(labels), device)
        label_logits = _mask_logits(label_logits, illegal_mask)

        if deterministic:
            a_new = int(torch.argmax(new_item_logits).item())
            a_label = int(torch.argmax(label_logits).item())
        else:
            dist_new = Categorical(logits=new_item_logits)
            dist_lbl = Categorical(logits=label_logits)
            a_new = int(dist_new.sample().item())
            a_label = int(dist_lbl.sample().item())

        label_name = labels[a_label] if 0 <= a_label < len(labels) else ""
        action = (a_new, a_label)
        # 置信度只对「标签」这一头有意义，便于日志/JSON 排查
        confidence = float(torch.softmax(label_logits, dim=0)[a_label].item())
        return action, label_name, confidence

    if isinstance(logits, (list, tuple)) and len(logits) == 2:
        logits = logits[1]
    logits_1d = logits.squeeze(0)
    illegal_mask = _get_illegal_mask_from_state(state, len(labels), device)
    logits_1d = _mask_logits(logits_1d, illegal_mask)

    if deterministic:
        action = int(torch.argmax(logits_1d).item())
    else:
        dist = Categorical(logits=logits_1d)
        action = int(dist.sample().item())
    label_name = labels[action] if 0 <= action < len(labels) else ""
    confidence = float(torch.softmax(logits_1d, dim=0)[action].item())
    return action, label_name, confidence


def expand_ul_ol_to_li_elements(elements: List[dict]) -> List[dict]:
    """
    将 tools2 解析得到的 ul/ol（单元素 + items[]）拆成多条 li，与 env2 训练侧
    `topic_clustering.rl.tools.markdownP` 的列表粒度对齐，便于 feedListCard 等按「逐项」决策。
    """
    expanded: List[dict] = []
    for el in elements:
        t = str(el.get("type", "")).lower()
        if t not in ("ul", "ol"):
            expanded.append(el)
            continue
        items = el.get("items")
        if not items:
            raw = (el.get("content") or el.get("text") or "").strip()
            items = [ln.strip() for ln in raw.splitlines() if ln.strip()] if raw else []
        list_type = str(el.get("list_type") or t).lower()
        if list_type not in ("ul", "ol"):
            list_type = t
        parent_id = str(el.get("id", "") or "")
        emitted = 0
        for it in items:
            text = str(it).strip() if it is not None else ""
            if not text:
                continue
            emitted += 1
            li_el: Dict[str, object] = {
                "type": "li",
                "text": text,
                "content": text,
                "list_type": list_type,
            }
            if parent_id:
                li_el["id"] = f"{parent_id}_li{emitted}"
            expanded.append(li_el)
        if emitted == 0:
            expanded.append(el)
    return expanded


def _ensure_semantic_flags_for_elements(elements: List[dict], file_flags_cache: Dict[str, object]) -> None:
    """
    与 `rollout._prepare_block_elements` 一致：按 element_text 写入 `_precomputed_flags`，
    供 state 构建复用缓存。拆分出的 li 在原 ul 上若未单独算过 flags，在此补全。
    """
    for el in elements:
        txt = element_text(el)
        if not txt or len(txt) <= 1:
            continue
        if el.get("_precomputed_flags"):
            continue
        txt_hash = hashlib.md5(txt.encode("utf-8")).hexdigest()
        if txt_hash in file_flags_cache:
            el["_precomputed_flags"] = file_flags_cache[txt_hash]
            continue
        flags = _compute_embedding_flags(txt)
        if flags:
            el["_precomputed_flags"] = flags
            file_flags_cache[txt_hash] = flags


def _run_block_rollout(
    model: EnhancedTokenActorCriticV7,
    device: torch.device,
    card_type: str,
    block_text: str,
    elements: List[dict],
    deterministic: bool,
) -> Dict:
    """
    对单个 card block 执行完整推理轨迹（rollout）。

    - 环境：CardEnv2(card_type, block_text, elements)
    - 轨迹粒度：每个元素一步 env.step(action)，每步对应一次策略网络前向。
    - 输出：block 级汇总 + 每步明细（用于 per_file_json 以及 labeled.md 渲染）。
    """
    env = CardEnv2(card_type, block_text, elements)
    state = env.reset()

    steps = []
    total_reward = 0.0
    illegal_repeat_steps = 0
    type_mismatch_steps = 0

    while state is not None:
        batch = collate_states_v7([state])
        for k in batch:
            batch[k] = batch[k].to(device)

        with torch.no_grad():
            # ---------- 策略网络前向（EnhancedTokenActorCriticV7）----------
            # 输入：collate 后的单步 state 张量 batch + 当前卡片类型 card_type。
            # 输出：logits（feedListCard 为 (new_item_logits, label_logits)，否则为标签 logits）；
            #       第二个返回值此处为 value，测试脚本未使用。
            logits, _ = model(batch, card_type)

        action, pred_label, prob = _pick_action(
            logits=logits,
            state=state,
            card_type=card_type,
            labels=env.labels,
            deterministic=deterministic,
            device=device,
        )

        next_state, reward, done, info = env.step(action)
        # step 后 element_index 指向当前已处理元素，做边界保护避免越界。
        idx = int(info.get("element_index", env.current_element_index - 1))
        idx = max(0, min(idx, len(env.elements) - 1)) if env.elements else 0
        el = env.elements[idx] if env.elements else {}
        el_text = element_text(el)
        el_src = str(el.get("src", "") or "").strip()
        el_images = []
        if str(el.get("type", "")).lower() == "image_group":
            for im in el.get("images") or []:
                if isinstance(im, dict) and im.get("src"):
                    el_images.append({
                        "src": str(im.get("src") or ""),
                        "alt": str(im.get("alt") or ""),
                        "href": str(im.get("href") or ""),
                    })
            if not el_src and el_images:
                el_src = el_images[0]["src"]
                if not el.get("alt") and el_images[0].get("alt"):
                    el_alt_from_group = el_images[0]["alt"]
                else:
                    el_alt_from_group = ""
            else:
                el_alt_from_group = ""
        else:
            el_alt_from_group = ""
        if not el_src:
            el_src = _extract_image_src_from_text(el_text)
        el_alt = str(el.get("alt", "") or "").strip() or el_alt_from_group
        el_label = str(el.get("label", "") or "").strip()
        el_href = str(el.get("href", "") or "").strip()

        is_ir = bool(info.get("is_illegal_repeat", False))
        is_tm = bool(info.get("is_type_mismatch", False))
        if is_ir:
            illegal_repeat_steps += 1
        if is_tm:
            type_mismatch_steps += 1
        total_reward += float(reward)

        step_rec = {
            "element_index": idx,
            "element_type": el.get("type", ""),
            "element_text": el_text,
            "element_src": el_src,
            "element_alt": el_alt,
            "element_label": el_label,
            "element_href": el_href,
            "action": action,
            "pred_label": pred_label,
            "confidence": prob,
            "reward": float(reward),
            "is_illegal_repeat": is_ir,
            "is_type_mismatch": is_tm,
            "done": bool(done),
            "episode_reward_addon": float(info.get("episode_reward_addon", 0.0) or 0.0),
        }
        if el_images:
            step_rec["element_images"] = el_images
        if info.get("mismatch_etype"):
            step_rec["mismatch_etype"] = str(info.get("mismatch_etype", ""))
        if "new_item_aligned" in info:
            step_rec["new_item_aligned"] = bool(info.get("new_item_aligned"))
        if info.get("prior_debug"):
            step_rec["prior_debug"] = info.get("prior_debug")
        steps.append(step_rec)

        state = next_state

    step_count = len(steps)
    return {
        "card_type": card_type,
        "step_count": step_count,
        "total_reward": float(total_reward),
        "avg_reward": float(total_reward / step_count) if step_count > 0 else 0.0,
        "illegal_repeat_steps": int(illegal_repeat_steps),
        "type_mismatch_steps": int(type_mismatch_steps),
        "steps": steps,
    }


def test_model(
    model_path: str,
    data_dir: str,
    output_dir: str,
    device: torch.device,
    deterministic: bool,
) -> Dict:
    """
    批量测试入口：遍历 md 文件 -> 逐文件逐 block 推理 -> 汇总与落盘。

    行为概述：
    - 加载模型 checkpoint
    - 对环境支持的 tag_block 做 rollout 推理（不支持的卡片原样透传）
    - 输出 summary/details JSON、每文件 JSON、每文件 labeled.md
    - 可选调用渲染服务生成整页 PNG
    """
    model = _load_model(model_path, device)
    os.makedirs(output_dir, exist_ok=True)

    data_dir = os.path.abspath(str(data_dir))
    # 兼容两种输入：
    # 1) 目录：批量测试该目录下全部 .md
    # 2) 单文件：只测试这个 .md
    if os.path.isfile(data_dir):
        md_files = [data_dir] if data_dir.lower().endswith(".md") else []
    elif os.path.isdir(data_dir):
        # 与 train 一致：递归扫描子目录（如 data/train_all/expect/*.md）
        md_files = sorted(
            glob.glob(os.path.join(data_dir, "**", "*.md"), recursive=True)
        )
    else:
        md_files = []

    if not md_files:
        raise FileNotFoundError(
            "未找到可测试的 .md 文件: "
            f"{data_dir}\n"
            "请确认 TEST_DATA_DIR 是目录或单个 .md 文件路径。\n"
            "Windows 路径建议使用原始字符串 r'...\\\\...'(避免 \\t 等转义) 或使用正斜杠 /。"
        )

    details = []
    per_file_json_dir = os.path.join(output_dir, "per_file_json")
    per_file_md_dir = os.path.join(output_dir, "labeled_md")
    render_pages_dir = os.path.join(output_dir, TEST_RENDER_IMAGES_SUBDIR)
    os.makedirs(per_file_json_dir, exist_ok=True)
    os.makedirs(per_file_md_dir, exist_ok=True)
    render_ok_count = 0
    render_fail_count = 0
    render_fail_names: List[str] = []
    fallback_root_dir = os.path.join(output_dir, TEST_IMAGE_LABEL_FALLBACK_SUBDIR)
    fallback_per_file_json_dir = os.path.join(fallback_root_dir, "per_file_json")
    fallback_per_file_md_dir = os.path.join(fallback_root_dir, "labeled_md")
    fallback_render_pages_dir = os.path.join(fallback_root_dir, TEST_RENDER_IMAGES_SUBDIR)
    fallback_render_ok_count = 0
    fallback_render_fail_count = 0
    fallback_render_fail_names: List[str] = []
    fallback_total_corrections = 0


    if bool(TEST_ENABLE_IMAGE_LABEL_FALLBACK):
        os.makedirs(fallback_per_file_json_dir, exist_ok=True)
        os.makedirs(fallback_per_file_md_dir, exist_ok=True)
    grand_steps = 0
    grand_reward = 0.0
    grand_illegal = 0
    grand_tm = 0
    skipped_blocks = 0

    for fp in md_files:
        with open(fp, "r", encoding="utf-8") as f:
            raw_md_text = f.read()
        file_blocks = []
        file_steps = 0
        file_reward = 0.0
        file_illegal = 0
        file_tm = 0
        render_units: List[Dict] = []

        if TEST_STRICT_TRAIN_PIPELINE:
            md_proc = preprocess_markdown(raw_md_text)
            file_flags_cache: Dict[str, object] = {}
            for block in cut_for_rl(md_proc, use_separator=True):
                card_type = str(block.card_type).strip()
                if is_passthrough_card(card_type):
                    raw = passthrough_block_text(block.elements, block.block_text)
                    if raw:
                        render_units.append({"kind": "raw_block", "text": raw})
                    continue
                if card_type not in CARD_ACTION_LABELS:
                    skipped_blocks += 1
                    continue
                elements, _ = _prepare_block_elements(
                    block.block_text, file_flags_cache, elements=block.elements
                )
                if not elements:
                    skipped_blocks += 1
                    continue
                block_result = _run_block_rollout(
                    model=model,
                    device=device,
                    card_type=card_type,
                    block_text=block.block_text,
                    elements=elements,
                    deterministic=deterministic,
                )
                file_blocks.append(block_result)
                file_steps += int(block_result["step_count"])
                file_reward += float(block_result["total_reward"])
                file_illegal += int(block_result["illegal_repeat_steps"])
                file_tm += int(block_result["type_mismatch_steps"])
                render_units.append({"kind": "model_block", "block_result": block_result})
        else:
            block_items = _extract_blocks_with_passthrough(raw_md_text)

            # 兼容旧测试路径：优先解析已标注 <card>...</card>；若无标注块则走 cut_for_rl
            tagged_model_blocks = [it for it in block_items if it.get("kind") == "tag_block"]
            if not tagged_model_blocks:
                md_proc = preprocess_markdown(raw_md_text)
                for block in cut_for_rl(md_proc, use_separator=True):
                    card_type = str(block.card_type).strip()
                    if is_passthrough_card(card_type):
                        raw = passthrough_block_text(block.elements, block.block_text)
                        if raw:
                            render_units.append({"kind": "raw_block", "text": raw})
                        continue
                    if card_type not in CARD_ACTION_LABELS:
                        skipped_blocks += 1
                        continue
                    file_flags_cache = {}
                    elements, _ = _prepare_block_elements(
                        block.block_text, file_flags_cache, elements=block.elements
                    )
                    elements = expand_ul_ol_to_li_elements(elements)
                    _ensure_semantic_flags_for_elements(elements, file_flags_cache)
                    if not elements:
                        skipped_blocks += 1
                        continue
                    block_result = _run_block_rollout(
                        model=model,
                        device=device,
                        card_type=card_type,
                        block_text=block.block_text,
                        elements=elements,
                        deterministic=deterministic,
                    )
                    file_blocks.append(block_result)
                    file_steps += int(block_result["step_count"])
                    file_reward += float(block_result["total_reward"])
                    file_illegal += int(block_result["illegal_repeat_steps"])
                    file_tm += int(block_result["type_mismatch_steps"])
                    render_units.append({"kind": "model_block", "block_result": block_result})
            else:
                for item in block_items:
                    kind = item.get("kind", "")
                    if kind == "raw_text":
                        raw_text = str(item.get("text", "")).strip("\n")
                        if raw_text:
                            render_units.append({"kind": "raw_text", "text": raw_text})
                        continue

                    if kind != "tag_block":
                        continue

                    card_type = str(item.get("supported_card", "")).strip()
                    raw_block = str(item.get("raw_block", "")).strip("\n")
                    raw_inner = str(item.get("inner_text", ""))

                    if card_type not in CARD_ACTION_LABELS:
                        skipped_blocks += 1
                        if raw_block:
                            render_units.append({"kind": "raw_block", "text": raw_block})
                        continue

                    block_text = preprocess_markdown(raw_inner)
                    file_flags_cache = {}
                    elements, _ = _prepare_block_elements(block_text, file_flags_cache)
                    elements = expand_ul_ol_to_li_elements(elements)
                    _ensure_semantic_flags_for_elements(elements, file_flags_cache)
                    if not elements:
                        skipped_blocks += 1
                        if raw_block:
                            render_units.append({"kind": "raw_block", "text": raw_block})
                        continue

                    block_result = _run_block_rollout(
                        model=model,
                        device=device,
                        card_type=card_type,
                        block_text=block_text,
                        elements=elements,
                        deterministic=deterministic,
                    )

                    file_blocks.append(block_result)
                    file_steps += int(block_result["step_count"])
                    file_reward += float(block_result["total_reward"])
                    file_illegal += int(block_result["illegal_repeat_steps"])
                    file_tm += int(block_result["type_mismatch_steps"])
                    render_units.append({"kind": "model_block", "block_result": block_result})

        file_stem = os.path.splitext(os.path.basename(fp))[0]
        safe_stem = _sanitize_name(file_stem)

        file_result = {
            "file": os.path.basename(fp),
            "file_path": fp,
            "block_count": len(file_blocks),
            "step_count": file_steps,
            "total_reward": float(file_reward),
            "avg_reward": float(file_reward / file_steps) if file_steps > 0 else 0.0,
            "illegal_repeat_rate": float(file_illegal / file_steps) if file_steps > 0 else 0.0,
            "type_mismatch_rate": float(file_tm / file_steps) if file_steps > 0 else 0.0,
            "blocks": file_blocks,
            "rendered_page_png": None,
            "render_page_error": None,
        }

        # 每个测试文件额外输出“附标签”的 markdown
        per_file_md_path = os.path.join(per_file_md_dir, f"{safe_stem}.labeled.md")
        labeled_md, _, _ = _build_labeled_md_and_blocks_from_render_units(
            render_units,
            skip_illegal_in_md=bool(TEST_SKIP_ILLEGAL_ELEMENTS_IN_MD),
            apply_image_label_fallback=False,
        )
        with open(per_file_md_path, "w", encoding="utf-8") as f:
            f.write(labeled_md)

        if bool(TEST_RENDER_LABELED_MD_TO_IMAGE):
            png_path = os.path.join(render_pages_dir, f"{safe_stem}.png")
            ok_render, msg_render = _try_save_labeled_md_as_rendered_png(labeled_md, png_path)
            if ok_render:
                render_ok_count += 1
                file_result["rendered_page_png"] = os.path.abspath(png_path)
            else:
                render_fail_count += 1
                file_result["render_page_error"] = msg_render
                render_fail_names.append(os.path.basename(fp))
                print(f"[render_pages] 失败 {os.path.basename(fp)}: {msg_render}")

        details.append(file_result)

        # 每个测试文件单独输出信息（JSON）（含渲染路径/错误）
        per_file_json_path = os.path.join(per_file_json_dir, f"{safe_stem}.result.json")
        with open(per_file_json_path, "w", encoding="utf-8") as f:
            json.dump(file_result, f, ensure_ascii=False, indent=2)

        if bool(TEST_ENABLE_IMAGE_LABEL_FALLBACK):
            fallback_md, fallback_blocks, file_corrections = _build_labeled_md_and_blocks_from_render_units(
                render_units,
                skip_illegal_in_md=bool(TEST_SKIP_ILLEGAL_ELEMENTS_IN_MD),
                apply_image_label_fallback=True,
            )
            fallback_total_corrections += int(file_corrections)
            fallback_result = deepcopy(file_result)
            fallback_result["blocks"] = fallback_blocks
            fallback_result["image_label_fallback_enabled"] = True
            fallback_result["image_label_fallback_corrections"] = int(file_corrections)
            fallback_result["rendered_page_png"] = None
            fallback_result["render_page_error"] = None

            fallback_md_path = os.path.join(fallback_per_file_md_dir, f"{safe_stem}.labeled.md")
            with open(fallback_md_path, "w", encoding="utf-8") as f:
                f.write(fallback_md)

            if bool(TEST_RENDER_LABELED_MD_TO_IMAGE):
                fallback_png_path = os.path.join(fallback_render_pages_dir, f"{safe_stem}.png")
                ok_fb, msg_fb = _try_save_labeled_md_as_rendered_png(fallback_md, fallback_png_path)
                if ok_fb:
                    fallback_render_ok_count += 1
                    fallback_result["rendered_page_png"] = os.path.abspath(fallback_png_path)
                else:
                    fallback_render_fail_count += 1
                    fallback_result["render_page_error"] = msg_fb
                    fallback_render_fail_names.append(os.path.basename(fp))
                    print(f"[fallback_render_pages] 失败 {os.path.basename(fp)}: {msg_fb}")

            fallback_json_path = os.path.join(fallback_per_file_json_dir, f"{safe_stem}.result.json")
            with open(fallback_json_path, "w", encoding="utf-8") as f:
                json.dump(fallback_result, f, ensure_ascii=False, indent=2)

        grand_steps += file_steps
        grand_reward += file_reward
        grand_illegal += file_illegal
        grand_tm += file_tm

    summary = {
        "model_path": os.path.abspath(model_path),
        "model_tag": _build_model_output_tag(model_path),
        "data_dir": os.path.abspath(data_dir),
        "output_dir": os.path.abspath(output_dir),
        "device": str(device),
        "deterministic": bool(deterministic),
        "tested_files": len(details),
        "grand_steps": int(grand_steps),
        "grand_total_reward": float(grand_reward),
        "grand_avg_reward": float(grand_reward / grand_steps) if grand_steps > 0 else 0.0,
        "grand_illegal_repeat_rate": float(grand_illegal / grand_steps) if grand_steps > 0 else 0.0,
        "grand_type_mismatch_rate": float(grand_tm / grand_steps) if grand_steps > 0 else 0.0,
        "skipped_blocks": int(skipped_blocks),
        "per_file_json_dir": os.path.abspath(per_file_json_dir),
        "per_file_labeled_md_dir": os.path.abspath(per_file_md_dir),
        "render_labeled_md_to_image_enabled": bool(TEST_RENDER_LABELED_MD_TO_IMAGE),
        "render_pages_subdir": TEST_RENDER_IMAGES_SUBDIR,
        "render_pages_dir": os.path.abspath(render_pages_dir)
        if bool(TEST_RENDER_LABELED_MD_TO_IMAGE)
        else "",
        "render_pages_ok_count": int(render_ok_count),
        "render_pages_fail_count": int(render_fail_count),
        "render_pages_fail_files": render_fail_names,
        "image_label_fallback_enabled": bool(TEST_ENABLE_IMAGE_LABEL_FALLBACK),
        "text_in_button_fallback_enabled": bool(TEST_ENABLE_TEXT_IN_BUTTON_FALLBACK),
        "image_label_fallback_output_dir": os.path.abspath(fallback_root_dir)
        if bool(TEST_ENABLE_IMAGE_LABEL_FALLBACK)
        else "",
        "image_label_fallback_total_corrections": int(fallback_total_corrections),
        "image_label_fallback_render_pages_ok_count": int(fallback_render_ok_count),
        "image_label_fallback_render_pages_fail_count": int(fallback_render_fail_count),
        "image_label_fallback_render_pages_fail_files": fallback_render_fail_names,
    }

    # 用时间戳防止覆盖历史测试结果。
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    out_summary = os.path.join(output_dir, f"summary_{ts}.json")
    out_details = os.path.join(output_dir, f"details_{ts}.json")

    with open(out_summary, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    with open(out_details, "w", encoding="utf-8") as f:
        json.dump(details, f, ensure_ascii=False, indent=2)

    print("\n===== Test Summary =====")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Summary saved: {out_summary}")
    print(f"Details saved: {out_details}")

    return summary


def main() -> None:
    """
    脚本入口。

    说明：
  
    - 若 TEST_MODEL_PATH 为空，会在 MODEL_SAVE_PATH 下自动选择最新 .pth。
    """
    model_path = str(TEST_MODEL_PATH).strip()
    if not model_path:
        model_path = _find_latest_model(MODEL_SAVE_PATH) or ""
    if not model_path or not os.path.isfile(model_path):
        raise FileNotFoundError(f"Model file not found: {model_path or MODEL_SAVE_PATH}")

    device = _normalize_device_arg(str(TEST_DEVICE))
    _set_seeds(int(TEST_SEED))
    model_tag = _build_model_output_tag(model_path)
    output_dir = os.path.join(str(TEST_OUTPUT_DIR), model_tag)

    # 入口：test_model 内加载 checkpoint，并在各 card block 的 _run_block_rollout 中做推理。
    test_model(
        model_path=model_path,
        data_dir=str(TEST_DATA_DIR),
        output_dir=output_dir,
        device=device,
        deterministic=bool(TEST_DETERMINISTIC),
    )


if __name__ == "__main__":
    main()

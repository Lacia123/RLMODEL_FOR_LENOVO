"""
rl_core PPO 训练脚本（并行 Rollout 版）
====================================

端到端训练闭环：
1) 读取 DATA_DIR 下 Markdown
2) 预处理标题
3) 经 rl_train_legacy.tools.md_cut.cut_for_rl 分块并选定 Slab card
4) 子进程 CardEnv2 rollout 采样轨迹
5) 主进程按 card_type 聚合并做 PPO 更新
6) TensorBoard 记录与周期性存盘
"""

import os
import sys

# 避免 tokenizer 多进程/多线程并行导致的告警与潜在死锁
os.environ["TOKENIZERS_PARALLELISM"] = "false"

try:
    from transformers import logging as hf_logging
    hf_logging.set_verbosity_error()
except Exception:
    pass

from pprint import pprint
import json
from collections import Counter
import torch
import torch.nn as nn
import torch.optim as optim
from torch.distributions import Categorical
import numpy as np
import datetime
from torch.utils.tensorboard import SummaryWriter
try:
    from tqdm import tqdm as _tqdm_impl
    _HAS_TQDM = True
except ImportError:  # pragma: no cover
    _tqdm_impl = None
    _HAS_TQDM = False
import multiprocessing
import base64
from io import BytesIO
import tempfile


def tqdm(iterable, desc: str = "", **_kwargs):
    """有 tqdm 用进度条；否则逐项打印 `[i/n] desc name`，避免静默无反馈。"""
    items = list(iterable)
    total = len(items)
    if _HAS_TQDM:
        return _tqdm_impl(items, desc=desc, **_kwargs)

    def _gen():
        for i, item in enumerate(items, start=1):
            name = os.path.basename(item) if isinstance(item, str) else str(item)
            # 并行模式传入的是 (fp, async_result)
            if isinstance(item, tuple) and item:
                name = os.path.basename(item[0]) if isinstance(item[0], str) else str(item[0])
            print(f"[{i}/{total}] {desc} {name}".strip(), flush=True)
            yield item

    return _gen()


def _ensure_package_importable():
    """确保仓库根与本包目录在 sys.path（支持 -m 与直接脚本两种运行方式）。"""
    pkg_root = os.path.abspath(os.path.dirname(__file__))
    repo_root = os.path.abspath(os.path.join(pkg_root, ".."))
    for path in (repo_root, pkg_root):
        if path not in sys.path:
            sys.path.insert(0, path)


_ensure_package_importable()


def safe_torch_save(obj, save_path: str) -> bool:
    save_dir = os.path.dirname(save_path)
    if save_dir:
        os.makedirs(save_dir, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=save_dir or None, prefix=os.path.basename(save_path) + ".", suffix=".tmp")
    os.close(fd)
    try:
        torch.save(obj, tmp_path)
        os.replace(tmp_path, save_path)
        return True
    except Exception:
        try:
            torch.save(obj, tmp_path, _use_new_zipfile_serialization=False)
            os.replace(tmp_path, save_path)
            return True
        except Exception as e2:
            try:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
            except Exception:
                pass
            print(f"[Save] failed: {save_path} err={type(e2).__name__}: {e2}")
            return False

if __package__ in {None, ""}:
    from tools.md_cut import cut_for_rl, is_passthrough_card
    from tools.parser import parse_markdown_text as markdown_to_elements
else:
    from .tools.md_cut import cut_for_rl, is_passthrough_card
    from .tools.parser import parse_markdown_text as markdown_to_elements

try:
    from topic_clustering.rl.tools.epoch_page_test import gen_page_base64
except ImportError:
    def gen_page_base64(_layout_text: str):
        return None

if __package__ in {None, ""}:
    from env import CardEnv2, CARD_ACTION_LABELS, is_multi_item_card, split_nested_action_label, split_mistakes_action_label
    from state_rl import TYPE_LIST, _compute_embedding_flags, element_text
    from collate import collate_states_v7
    from model2 import EnhancedTokenActorCriticV7
    from preprocess import preprocess_elements, preprocess_markdown
    from config import DEVICE, DATA_DIR, MODEL_SAVE_PATH, EPOCHS, LEARNING_RATE, GAMMA, PPO_EPOCHS, CLIP_EPSILON, GAE_LAMBDA, ENT_COEFF, VALUE_CLIP_EPS, PENALTY_COEFF, TARGET_KL, KL_STOP_MULT, LOAD_MODEL_PATH, USE_LOAD_MODEL, LOAD_WITH_OPTIMIZER, EPOCH_TEST_DIR, MAX_WORKERS, TB_PORT, DEBUG_SINGLE_THREAD_TEST, DEBUG_VERBOSE_ROLLOUT_STEPS, DATA_SKIP_DIR_NAMES, EPOCH_PSUIP_PREVIEW_EVERY
    from rollout import process_file_rollout
else:
    from .env import CardEnv2, CARD_ACTION_LABELS, is_multi_item_card, split_nested_action_label, split_mistakes_action_label
    from .state_rl import TYPE_LIST, _compute_embedding_flags, element_text
    from .collate import collate_states_v7
    from .model2 import EnhancedTokenActorCriticV7
    from .preprocess import preprocess_elements, preprocess_markdown
    from .config import DEVICE, DATA_DIR, MODEL_SAVE_PATH, EPOCHS, LEARNING_RATE, GAMMA, PPO_EPOCHS, CLIP_EPSILON, GAE_LAMBDA, ENT_COEFF, VALUE_CLIP_EPS, PENALTY_COEFF, TARGET_KL, KL_STOP_MULT, LOAD_MODEL_PATH, USE_LOAD_MODEL, LOAD_WITH_OPTIMIZER, EPOCH_TEST_DIR, MAX_WORKERS, TB_PORT, DEBUG_SINGLE_THREAD_TEST, DEBUG_VERBOSE_ROLLOUT_STEPS, DATA_SKIP_DIR_NAMES, EPOCH_PSUIP_PREVIEW_EVERY
    from .rollout import process_file_rollout


def _iter_markdown_files(data_dir: str) -> list[str]:
    """递归收集训练 Markdown，跳过 prompts/md 等目录与 *.psuip.md。"""
    root = os.path.abspath(data_dir)
    if not os.path.isdir(root):
        return []
    out: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in DATA_SKIP_DIR_NAMES]
        for name in filenames:
            lower = name.lower()
            if not lower.endswith(".md"):
                continue
            if lower.endswith(".psuip.md"):
                continue
            out.append(os.path.join(dirpath, name))
    return sorted(out)


def _aggregate_diag_events(events: list) -> dict:
    """按 (card, et, label/reason) 聚合 illegal / mask_all_blocked 计数。"""
    illegal_counter = Counter()
    mask_counter = Counter()
    illegal_file_counter = Counter()
    mask_file_counter = Counter()
    for ev in events:
        kind = ev.get("kind")
        card = str(ev.get("card") or "")
        et = str(ev.get("et") or "")
        file_name = str(ev.get("file") or "")
        if kind == "illegal":
            key = f"{card}|{et}|{ev.get('label')}|{ev.get('reason')}"
            illegal_counter[key] += 1
            illegal_file_counter[f"{file_name}|{card}|{et}|{ev.get('label')}"] += 1
        elif kind == "mask_all_blocked":
            key = f"{card}|{et}"
            mask_counter[key] += 1
            mask_file_counter[f"{file_name}|{card}|{et}"] += 1
    return {
        "illegal_by_card_etype_label_reason": dict(illegal_counter.most_common(80)),
        "mask_all_by_card_etype": dict(mask_counter.most_common(80)),
        "illegal_by_file_card_etype_label": dict(illegal_file_counter.most_common(40)),
        "mask_all_by_file_card_etype": dict(mask_file_counter.most_common(40)),
        "illegal_event_count": int(sum(illegal_counter.values())),
        "mask_all_event_count": int(sum(mask_counter.values())),
    }


def _write_run_diag_logs(
    run_dir: str,
    epoch: int,
    metrics: dict,
    events: list,
    truncated_total: int = 0,
):
    """
    将诊断日志写到与模型同级的 run_dir：
    - epoch_metrics.jsonl：每 epoch 一行汇总指标
    - diag_events.jsonl：illegal / mask_all_blocked 明细
    - diag/epoch_XXXX_summary.json：本 epoch 聚合 Top 分布 + 抽样
    """
    os.makedirs(run_dir, exist_ok=True)
    diag_dir = os.path.join(run_dir, "diag")
    os.makedirs(diag_dir, exist_ok=True)

    agg = _aggregate_diag_events(events)
    metrics_line = {
        "epoch": int(epoch),
        **metrics,
        "diag_illegal_events": agg["illegal_event_count"],
        "diag_mask_all_events": agg["mask_all_event_count"],
        "diag_events_truncated": int(truncated_total),
        "illegal_top": agg["illegal_by_card_etype_label_reason"],
        "mask_all_top": agg["mask_all_by_card_etype"],
    }
    metrics_path = os.path.join(run_dir, "epoch_metrics.jsonl")
    with open(metrics_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(metrics_line, ensure_ascii=False) + "\n")

    events_path = os.path.join(run_dir, "diag_events.jsonl")
    with open(events_path, "a", encoding="utf-8") as f:
        for ev in events:
            row = {"epoch": int(epoch), **ev}
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    illegal_samples = [e for e in events if e.get("kind") == "illegal"][:80]
    mask_samples = [e for e in events if e.get("kind") == "mask_all_blocked"][:80]
    summary_path = os.path.join(diag_dir, f"epoch_{epoch:04d}_summary.json")
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "epoch": int(epoch),
                "metrics": metrics,
                "aggregate": agg,
                "diag_events_truncated": int(truncated_total),
                "illegal_samples": illegal_samples,
                "mask_all_blocked_samples": mask_samples,
            },
            f,
            ensure_ascii=False,
            indent=2,
        )


# 设置多进程启动方式（Windows 必需）
# if sys.platform == 'win32':
#     import multiprocessing
#     multiprocessing.set_start_method('spawn', force=True)

def compute_gae(rewards, values, dones):
    """基于单轨迹计算 GAE 与 returns。

    输入均为按时间步对齐的序列：
    - rewards[t]：环境给出的即时奖励
    - values[t]：critic 预测的 V(s_t)
    - dones[t]：该步是否结束（episode/trajectory 结束）

    输出：
    - advantages：GAE(λ) 优势估计
    - returns：用于 value 回归的目标（adv + value）
    """
    adv = []  # 反向累计得到的优势序列
    gae = 0.0  # 当前时刻的 GAE 累计器
    next_value = 0.0  # V(s_{t+1})，从后往前滚动
    for t in reversed(range(len(rewards))):
        delta = rewards[t] + GAMMA * next_value * (1.0 - float(dones[t])) - values[t]
        gae = delta + GAMMA * GAE_LAMBDA * (1.0 - float(dones[t])) * gae
        adv.insert(0, gae)
        next_value = values[t]
    returns = [adv[i] + values[i] for i in range(len(values))]
    adv = torch.tensor(adv, dtype=torch.float32)
    returns = torch.tensor(returns, dtype=torch.float32)
    return adv, returns


def _illegal_mask_from_state(state, action_dim: int, device):
    """
    从 state.label_status 构建标签级非法掩码（True=非法）。
    与 env.action_mask() / constraints 一致；v3 起段落可选 icon、trend_icon 等。
    """
    ls = state.get("label_status", []) if isinstance(state, dict) else []
    arr = np.zeros(action_dim, dtype=np.float32)
    for i in range(min(len(ls), action_dim)):
        arr[i] = float(ls[i].get("blocked", 0))
    return torch.tensor(arr > 0.5, dtype=torch.bool, device=device)


def _apply_illegal_mask_rowwise(logits: torch.Tensor, illegal_mask: torch.Tensor) -> torch.Tensor:
    """
    对 logits 施加非法动作屏蔽（逐样本处理）。
    - illegal_mask=True 的位置会被设为极小值。
    - 若某行全部非法，保留原始 logits，避免分布退化为 NaN。
    """
    masked = logits.clone()
    for i in range(masked.shape[0]):
        row_mask = illegal_mask[i]
        if torch.all(row_mask):
            continue
        masked[i, row_mask] = -1e9
    return masked

def _vectorize_state(state):
    """
    将单步状态拼接为一维向量，用于统计状态变化幅度（非模型训练输入）。
    """
    # 将 state 字典通过 collate_states_v7 转为模型输入张量，然后拼接成一维向量。
    # 该向量主要用于“观测变化维度数”等统计（changed_dims_sum），不是训练必需项。
    b = collate_states_v7([state])
    elem = b["Element Type ID"].float().cpu().numpy().reshape(-1)
    card = b["Card Type ID"].float().cpu().numpy().reshape(-1)
    status = b["Label Status Vector"].cpu().numpy().reshape(-1)
    num = b["Num"].cpu().numpy().reshape(-1)
    binary = b["Binary"].cpu().numpy().reshape(-1)
    struct = b["Struct"].cpu().numpy().reshape(-1)
    ctx_num = b["Ctx Num"].cpu().numpy().reshape(-1)
    ctx_type = b["Ctx Type"].cpu().numpy().reshape(-1)
    return np.concatenate([elem, card, status, num, binary, struct, ctx_num, ctx_type], axis=0)

def _elem_content_short(el):
    """生成元素内容短摘要，便于 rollout 过程打印调试日志。"""
    t = el.get('type', '')
    if t in {'ul', 'ol'}:
        items = el.get('items', [])
        content = '; '.join(map(str, items))
    elif t == 'link':
        lbl = el.get('label') or ''
        href = el.get('href') or ''
        content = lbl or href
    elif t in {'img', 'image'}:
        alt = el.get('alt') or ''
        src = el.get('src') or ''
        content = alt or src
    elif t in {'chart', 'table'}:
        content = el.get('content') or ''
    else:
        content = el.get('text') or el.get('content') or ''
    s = str(content).replace('\n', ' ')
    return s[:160] + ('...' if len(s) > 160 else '')

def _decode_base64_image_to_chw(b64_str):
    """将 base64 图片解码为 CHW ndarray，供 TensorBoard `add_image` 使用。"""
    # TensorBoard 的 add_image 使用 CHW 格式；这里把 HTML 渲染结果 base64 解码成 CHW ndarray。
    if not b64_str:
        return None
    if "," in b64_str:
        b64_str = b64_str.split(",", 1)[1]
    try:
        from PIL import Image
    except Exception:
        return None
    try:
        data = base64.b64decode(b64_str)
        img = Image.open(BytesIO(data)).convert("RGB")
        arr = np.array(img)
        if arr.ndim != 3:
            return None
        return np.transpose(arr, (2, 0, 1))
    except Exception:
        return None

def generate_xml_from_block(elements, actions, labels, card_type):
    """把一个 block 的元素与动作序列还原为卡片 XML（用于可视化预览）。"""
    if __package__ in {None, ""}:
        from tools.md_cut import card_type_to_tag
    else:
        from .tools.md_cut import card_type_to_tag

    tag = card_type_to_tag(card_type)
    lines = []
    lines.append(f"<{tag}>")
    in_items = False
    pending_parent = None
    pending_mistakes_type = None
    pending_parts = []  # (child, attrs, content_str)

    def _fmt_child(child, attrs, content_str, indent="    "):
        if "\n" in content_str:
            return f"{indent}<{child}{attrs}>\n{content_str}\n{indent}</{child}>"
        return f"{indent}<{child}{attrs}>{content_str}</{child}>"

    def _flush_nested():
        nonlocal pending_parent, pending_parts, pending_mistakes_type
        if not pending_parent:
            return
        if pending_parent == "mistakesCardItem" and pending_mistakes_type:
            lines.append(f'  <mistakesCardItem type="{pending_mistakes_type}">')
            for child, attrs, content_str in pending_parts:
                lines.append(_fmt_child(child, attrs, content_str, indent="    "))
            lines.append("  </mistakesCardItem>")
        else:
            lines.append(f"  <{pending_parent}>")
            if pending_parent == "commonListItem":
                icons = [p for p in pending_parts if p[0] == "icon"]
                others = [p for p in pending_parts if p[0] != "icon"]
                for child, attrs, content_str in icons:
                    lines.append(_fmt_child(child, attrs, content_str, indent="    "))
                if others:
                    lines.append("    <layout:column>")
                    for child, attrs, content_str in others:
                        lines.append(_fmt_child(child, attrs, content_str, indent="      "))
                    lines.append("    </layout:column>")
            else:
                for child, attrs, content_str in pending_parts:
                    lines.append(_fmt_child(child, attrs, content_str, indent="    "))
            lines.append(f"  </{pending_parent}>")
        pending_parent = None
        pending_mistakes_type = None
        pending_parts = []

    def _should_start_new_item(parent, child, mistakes_type=None):
        if pending_parent is None:
            return False
        if pending_parent != parent:
            return True
        if parent == "mistakesCardItem" and pending_mistakes_type != mistakes_type:
            return True
        existing = [c for c, _, _ in pending_parts]
        if parent == "doubleImageItem" and child == "image":
            return existing.count("image") >= 2
        return child in existing

    for el, action_val, label in zip(elements, actions, labels):
        if is_multi_item_card(card_type):
            if isinstance(action_val, (list, tuple)):
                is_new_item = action_val[0] == 1
            else:
                is_new_item = False
            if is_new_item:
                if in_items:
                    lines.append("  </items>")
                lines.append("  <items>")
                in_items = True
            elif not in_items:
                lines.append("  <items>")
                in_items = True
        content = ""
        attrs = ""
        etype = str(el.get("type", "") or "")
        etype_l = etype.lower()

        mistakes = split_mistakes_action_label(label)
        parent, child = split_nested_action_label(label)

        # image_group → 展开为多张 <image>（尤其 doubleImageItem）
        if etype_l == "image_group":
            imgs = [im for im in (el.get("images") or []) if isinstance(im, dict)]
            if parent and child == "image":
                for im in imgs:
                    if _should_start_new_item(parent, child):
                        _flush_nested()
                    pending_parent = parent
                    src = str(im.get("src") or "")
                    alt = str(im.get("alt") or "")
                    img_attrs = f' src="{src}"' if src else ""
                    if alt:
                        img_attrs += f' alt="{alt}"'
                    pending_parts.append((child, img_attrs, ""))
                continue
            # 非嵌套槽位：用首图
            if imgs:
                src = str(imgs[0].get("src") or "")
                alt = str(imgs[0].get("alt") or "")
                attrs = f' src="{src}"' if src else ""
                content_str = alt
            else:
                content_str = str(el.get("content") or "")
            if parent:
                if _should_start_new_item(parent, child):
                    _flush_nested()
                pending_parent = parent
                pending_parts.append((child, attrs, content_str))
                continue
            _flush_nested()
            tag_name = "image" if label in ("preview", "cover_image", "topImage", "backgroundImage", "visual", "image") else label
            lines.append(f"  <{tag_name}{attrs}></{tag_name}>" if attrs else f"  <{label}>{content_str}</{label}>")
            continue

        if etype_l in ["image", "img"]:
            src = el.get("src", "")
            attrs = f' src="{src}"'
        elif etype_l in ["link", "a", "button", "film"]:
            href = el.get("href", "")
            content = el.get("label") or el.get("text") or ""
            attrs = f' href="{href}"'
        elif etype_l == "table":
            content = el.get("content", "")
        else:
            content = el.get("text") or el.get("content") or ""
        content_str = str(content)

        if mistakes:
            sev, field = mistakes
            if _should_start_new_item("mistakesCardItem", field, mistakes_type=sev):
                _flush_nested()
            pending_parent = "mistakesCardItem"
            pending_mistakes_type = sev
            pending_parts.append((field, attrs, content_str))
            continue

        if parent:
            if _should_start_new_item(parent, child):
                _flush_nested()
            pending_parent = parent
            pending_parts.append((child, attrs, content_str))
            continue

        _flush_nested()
        if "\n" in content_str:
            lines.append(f"  <{label}{attrs}>\n{content_str}\n  </{label}>")
        else:
            lines.append(f"  <{label}{attrs}>{content_str}</{label}>")
    _flush_nested()
    if in_items:
        lines.append("  </items>")
    lines.append(f"</{tag}>")
    return "\n".join(lines)

def run_epoch_test_preview(model, writer, device, epoch_index):
    """Epoch 级预览：cut_for_rl 分块 → 策略 argmax → 可选渲染。"""
    epoch_test_dir = EPOCH_TEST_DIR
    if not os.path.isdir(epoch_test_dir):
        return
    md_paths = sorted(
        [
            os.path.join(epoch_test_dir, fn)
            for fn in os.listdir(epoch_test_dir)
            if fn.lower().endswith(".md")
        ]
    )
    if not md_paths:
        return
    model.eval()
    total = len(md_paths)
    print(f"[EpochTest] epoch={epoch_index+1} files={total}")
    for idx, fp in enumerate(md_paths, start=1):
        name = os.path.basename(fp)
        print(f"[EpochTest] epoch={epoch_index+1} {idx}/{total} reading {name}")
        with open(fp, "r", encoding="utf-8") as f:
            md_content = f.read()
        md_content = preprocess_markdown(md_content)
        rl_blocks = cut_for_rl(md_content, use_separator=True)

        full_xml = ["<layout:gallery>"]
        for block in rl_blocks:
            card_type = block.card_type
            # Topology 等透传块：原样写入，不走 RL
            if is_passthrough_card(card_type):
                raw = (block.block_text or "").strip("\n")
                if raw:
                    full_xml.append(raw)
                    full_xml.append("")
                continue
            if card_type not in CARD_ACTION_LABELS:
                continue
            elements = preprocess_elements(list(block.elements))
            if not elements:
                continue
            for el in elements:
                txt = element_text(el)
                if txt and len(txt) > 1:
                    el["_precomputed_flags"] = _compute_embedding_flags(txt)
            env = CardEnv2(card_type, block.block_text, elements)
            state = env.reset()
            block_labels = []
            block_actions = []
            while state is not None:
                batch = collate_states_v7([state])
                for k in batch:
                    batch[k] = batch[k].to(device)
                with torch.no_grad():
                    logits, _ = model(batch, card_type)
                if is_multi_item_card(card_type):
                    new_item_logits, label_logits = logits
                    a_new = torch.argmax(new_item_logits, dim=1).item()
                    a_label = torch.argmax(label_logits, dim=1).item()
                    action = (int(a_new), int(a_label))
                    label_name = env.labels[action[1]]
                else:
                    a = torch.argmax(logits, dim=1).item()
                    action = int(a)
                    label_name = env.labels[action]
                block_labels.append(label_name)
                block_actions.append(action)
                state, _, _, _ = env.step(action)
            if block_actions:
                block_xml = generate_xml_from_block(elements, block_actions, block_labels, card_type)
                full_xml.append(block_xml)
                full_xml.append("")
        full_xml.append("</layout:gallery>")
        layout_text = "\n".join(full_xml)
        print(f"[EpochTest] epoch={epoch_index+1} {idx}/{total} calling api for {name}")

        b64 = gen_page_base64(layout_text)
        img_chw = _decode_base64_image_to_chw(b64)
        if img_chw is None:
            print(f"[EpochTest] epoch={epoch_index+1} {idx}/{total} failed or empty for {name}")
            continue
        tag = f"epoch_preview/{os.path.basename(fp)}"
        writer.add_image(tag, img_chw, epoch_index + 1, dataformats="CHW")
        print(f"[EpochTest] epoch={epoch_index+1} {idx}/{total} done {name}")

def update_ppo_env2(model, optimizer, states, actions, old_log_probs, rewards, values, dones, card_type, device, illegal_flags):
    """
    执行单个 card_type 的 PPO 参数更新，包含策略损失、价值损失与 KL 早停逻辑。
    """
    # 对单个 card_type 的采样轨迹执行 PPO 更新。
    # - states/actions/old_log_probs/values/rewards/dones 均为同一条或多条轨迹拼接后的时间序列
    # - illegal_flags 来自 rollout：is_illegal_repeat 或 is_type_mismatch 为 1（与 env v3 对齐）
    advantages, returns = compute_gae(rewards, [v.item() for v in values], dones)  # PPO 的 A_t 与回归目标
    if advantages.numel() > 1:
        advantages = (advantages - advantages.mean()) / (advantages.std() + 1e-8)
    old_log_probs_t = torch.stack(old_log_probs).to(device)  # 行为策略 logprob
    old_values_t = torch.stack(values).to(device).squeeze()  # 行为策略 value 估计
    illegal_t = torch.tensor(illegal_flags, dtype=torch.float32, device=device)  # 违规标记向量
    kl_early_stop = False  # 是否触发 KL 提前停止
    last_approx_kl = 0.0  # 最近一次近似 KL
    ppo_epochs_used = 0  # 实际执行的 PPO inner epoch 数
    kl_stop_threshold = float(TARGET_KL) * float(KL_STOP_MULT) if float(TARGET_KL) > 0 else 0.0  # KL 早停阈值
    for _ in range(PPO_EPOCHS):
        b_states = collate_states_v7(states)
        for k in b_states:
            b_states[k] = b_states[k].to(device)
        logits, current_values = model(b_states, card_type)
        action_dim = len(CARD_ACTION_LABELS.get(card_type, []))
        illegal_mask = torch.stack([_illegal_mask_from_state(s, action_dim, device) for s in states], dim=0)
        if is_multi_item_card(card_type):
            a_new = torch.tensor([a[0] for a in actions], dtype=torch.long, device=device)
            a_lbl = torch.tensor([a[1] for a in actions], dtype=torch.long, device=device)
            new_item_logits, label_logits = logits
            label_logits = _apply_illegal_mask_rowwise(label_logits, illegal_mask)
            dist_new = Categorical(logits=new_item_logits)
            dist_lbl = Categorical(logits=label_logits)
            new_log_probs = dist_new.log_prob(a_new) + dist_lbl.log_prob(a_lbl)
            entropy = dist_new.entropy().mean() + dist_lbl.entropy().mean()
        else:
            a_t = torch.tensor(actions, dtype=torch.long, device=device)
            logits = _apply_illegal_mask_rowwise(logits, illegal_mask)
            dist = Categorical(logits=logits)
            new_log_probs = dist.log_prob(a_t)
            entropy = dist.entropy().mean()
        approx_kl_t = (old_log_probs_t - new_log_probs).mean()  # 近似 KL(old||new)
        last_approx_kl = float(approx_kl_t.detach().cpu().item())
        if kl_stop_threshold > 0.0 and last_approx_kl > kl_stop_threshold:
            kl_early_stop = True
            break
        ratio = torch.exp(new_log_probs - old_log_probs_t)  # π_new / π_old
        surr1 = ratio * advantages.to(device)  # 未截断目标
        surr2 = torch.clamp(ratio, 1.0 - CLIP_EPSILON, 1.0 + CLIP_EPSILON) * advantages.to(device)  # 截断目标
        policy_loss = -torch.min(surr1, surr2).mean()
        value_clipped = old_values_t + torch.clamp(current_values.squeeze() - old_values_t, -VALUE_CLIP_EPS, VALUE_CLIP_EPS)  # value 截断分支
        value_loss_unclipped = nn.MSELoss()(current_values.squeeze(), returns.to(device))  # 原始 value loss
        value_loss_clipped = nn.MSELoss()(value_clipped, returns.to(device))  # 截断 value loss
        value_loss = 0.5 * torch.max(value_loss_unclipped, value_loss_clipped)
        penalty_loss = PENALTY_COEFF * illegal_t.sum()  # 违规惩罚项
        loss = policy_loss + value_loss - ENT_COEFF * entropy + penalty_loss  # 总损失
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
        ppo_epochs_used += 1
    return {"approx_kl": last_approx_kl, "ppo_epochs_used": int(ppo_epochs_used), "kl_early_stop": bool(kl_early_stop)}

def train_one_card(card_type, files):
    """按卡片类型训练策略，遍历给定 Markdown 文件集合。

    步骤：
    1. 初始化环境与策略网络（LabelPolicy）。
    2. 对每个 Epoch 遍历文件：
       a. 采样（Rollout）：在环境中执行动作，收集状态、动作、奖励、LogProb、Value。
          - 使用 action_mask 屏蔽非法动作。
          - MULTI_ITEM_CARDS 采样双动作（new_item, label），其他卡片采样单动作。
          
       b. 优势估计（GAE）：计算 Advantage 与 Return。
       c. PPO 更新：
          - 计算新旧策略比率（Ratio）。
          - 计算 Clipped Surrogate Loss。
          - 计算 Value Loss 与 Entropy Bonus。
          - 反向传播与优化。
    3. 保存每个 Epoch 的策略模型。
    """
    if not os.path.exists(MODEL_SAVE_PATH):
        os.makedirs(MODEL_SAVE_PATH)
    run_ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = os.path.join(MODEL_SAVE_PATH, run_ts)
    os.makedirs(run_dir, exist_ok=True)
    
    # --- 1. 初始化策略与优化器 ---
    action_dims = {ct: len(labels) for ct, labels in CARD_ACTION_LABELS.items()}
    print(f"Using device: {DEVICE}")
    model = EnhancedTokenActorCriticV7(
        num_element_types=len(TYPE_LIST),
        num_card_types=len(action_dims),
        num_labels=max(len(v) for v in CARD_ACTION_LABELS.values()),
        action_dims=action_dims,
        hidden_dim=512,
        num_res_blocks=3
    ).to(DEVICE)
    optimizer = optim.Adam(model.parameters(), lr=LEARNING_RATE)
    
    # --- 3. 训练循环 ---
    for epoch in range(EPOCHS):
        print(f"Card: {card_type} | Epoch {epoch+1}/{EPOCHS}")
        epoch_rewards = []
        for fp in files:
            # --- 3.1 采样阶段 (Rollout) ---
            raw = open(fp, 'r', encoding='utf-8').read()
            # 与并行版一致：训练前先对标题做清洗，避免“## 01/#### 3.2 xxx”污染分块与标签判断
            raw = preprocess_markdown(raw)
            elements = preprocess_elements(markdown_to_elements(raw))
            env = CardEnv2(card_type, raw, elements)
            s = env.reset()
            
            #pprint(s)


            
            traj_states = []
            traj_actions = []
            traj_logps = []
            traj_rewards = []
            traj_values = []
            traj_dones = []
            
            while s is not None:
                # 整理 Batch 并前向
                batch = collate_states_v7([s])
                for k in batch:
                    batch[k] = batch[k].to(DEVICE)
                logits, value = model(batch, card_type)
                
                # 采样动作
                if is_multi_item_card(card_type):
                    new_item_logits, label_logits = logits
                    action_dim = len(env.labels)
                    illegal_mask = _illegal_mask_from_state(s, action_dim, DEVICE).unsqueeze(0)
                    label_logits = _apply_illegal_mask_rowwise(label_logits, illegal_mask)
                    dist_new = Categorical(logits=new_item_logits)
                    dist_label = Categorical(logits=label_logits)
                    a_new = dist_new.sample()
                    a_label = dist_label.sample()
                    logp = dist_new.log_prob(a_new) + dist_label.log_prob(a_label)
                    action = (int(a_new.item()), int(a_label.item()))
                else:
                    action_dim = len(env.labels)
                    illegal_mask = _illegal_mask_from_state(s, action_dim, DEVICE).unsqueeze(0)
                    logits = _apply_illegal_mask_rowwise(logits, illegal_mask)
                    dist = Categorical(logits=logits)
                    a = dist.sample()
                    logp = dist.log_prob(a)
                    action = int(a.item())
                
                # 环境步进
                s2, r, d, info = env.step(action)
                
                # 收集轨迹
                traj_states.append(s)
                traj_actions.append(action)
                traj_logps.append(logp.detach())
                traj_rewards.append(float(r))
                traj_values.append(value.detach().squeeze())
                traj_dones.append(d)

                idx = int(info.get('element_index', env.current_element_index - 1 if env.current_element_index > 0 else 0))
                el = env.elements[idx]
                et = el.get('type', '')
                if et in {'ul', 'ol'}:
                    items = el.get('items', [])
                    elem_content = '; '.join(map(str, items))
                elif et == 'li':
                    elem_content = el.get('text', '')
                elif et == 'link':
                    lbl = el.get('label') or ''
                    href = el.get('href') or ''
                    elem_content = (lbl or href)
                elif et in {'img', 'image'}:
                    alt = el.get('alt') or ''
                    src = el.get('src') or ''
                    elem_content = (alt or src)
                elif et in {'chart', 'table'}:
                    elem_content = el.get('content') or ''
                else:
                    elem_content = el.get('text') or el.get('content') or ''
                content_str = str(elem_content).replace('\n', ' ')
                # if is_multi_item_card(card_type):
                #     label_name = info.get('assigned_label', env.labels[action[1]])
                #     prob = float(torch.exp(logp).item())
                #     print(f"[Rollout] idx={idx+1} type={et} action=new_item={action[0]} label={label_name} reward={r:.3f} logp={logp.item():.4f} prob={prob:.4f} content={content_str}")
                # else:
                #     label_name = info.get('assigned_label', env.labels[action])
                #     prob = float(torch.exp(logp).item())
                #     print(f"[Rollout] idx={idx+1} type={et} action=label={label_name} reward={r:.3f} logp={logp.item():.4f} prob={prob:.4f} content={content_str}")
                s = s2
            
            # --- 3.2 优势估计 (GAE) ---
            avg_reward = float(np.mean(traj_rewards)) if len(traj_rewards) > 0 else 0.0
            print(f"[Trajectory] file={os.path.basename(fp)} steps={len(traj_rewards)} avg_reward={avg_reward:.3f}")
            epoch_rewards.append(avg_reward)
            advantages, returns = compute_gae(traj_rewards, [v.item() for v in traj_values], traj_dones)
            if advantages.numel() > 1:
                advantages = (advantages - advantages.mean()) / (advantages.std() + 1e-8)
            
            # 准备 PPO 更新数据
            old_log_probs = torch.stack(traj_logps).to(DEVICE)
            old_values = torch.stack(traj_values).to(DEVICE).squeeze()
            
            # --- 3.3 PPO 更新循环 ---
            for _ in range(PPO_EPOCHS):
                b_states = collate_states_v7(traj_states)
                for k in b_states:
                    b_states[k] = b_states[k].to(DEVICE)
                logits, current_values = model(b_states, card_type)
                
                # 计算新 LogProb 与 Entropy
                if is_multi_item_card(card_type):
                    new_item_actions = torch.tensor([a[0] for a in traj_actions], dtype=torch.long, device=DEVICE)
                    label_actions = torch.tensor([a[1] for a in traj_actions], dtype=torch.long, device=DEVICE)
                    new_item_logits, label_logits = logits
                    action_dim = len(CARD_ACTION_LABELS.get(card_type, []))
                    illegal_mask = torch.stack([_illegal_mask_from_state(sx, action_dim, DEVICE) for sx in traj_states], dim=0)
                    label_logits = _apply_illegal_mask_rowwise(label_logits, illegal_mask)
                    new_item_dist = Categorical(logits=new_item_logits)
                    label_dist = Categorical(logits=label_logits)
                    new_log_probs = new_item_dist.log_prob(new_item_actions) + label_dist.log_prob(label_actions)
                    entropy = new_item_dist.entropy().mean() + label_dist.entropy().mean()
                else:
                    actions_t = torch.tensor(traj_actions, dtype=torch.long, device=DEVICE)
                    action_dim = len(CARD_ACTION_LABELS.get(card_type, []))
                    illegal_mask = torch.stack([_illegal_mask_from_state(sx, action_dim, DEVICE) for sx in traj_states], dim=0)
                    logits = _apply_illegal_mask_rowwise(logits, illegal_mask)
                    dist = Categorical(logits=logits)
                    new_log_probs = dist.log_prob(actions_t)
                    entropy = dist.entropy().mean()
                
                # PPO Loss 计算
                kl_t = (old_log_probs - new_log_probs).mean()
                kl = float(kl_t.detach().cpu().item())
                if float(TARGET_KL) > 0 and kl > float(TARGET_KL) * float(KL_STOP_MULT):
                    print(f"[Update] early_stop: kl≈{kl:.4f} > {float(TARGET_KL) * float(KL_STOP_MULT):.4f}")
                    break
                ratio = torch.exp(new_log_probs - old_log_probs)
                surr1 = ratio * advantages.to(DEVICE)
                surr2 = torch.clamp(ratio, 1.0 - CLIP_EPSILON, 1.0 + CLIP_EPSILON) * advantages.to(DEVICE)
                policy_loss = -torch.min(surr1, surr2).mean()
                
                # Value Loss 计算 (Clipped)
                value_clipped = old_values + torch.clamp(current_values.squeeze() - old_values, -VALUE_CLIP_EPS, VALUE_CLIP_EPS)
                value_loss_unclipped = nn.MSELoss()(current_values.squeeze(), returns.to(DEVICE))
                value_loss_clipped = nn.MSELoss()(value_clipped, returns.to(DEVICE))
                value_loss = torch.max(value_loss_unclipped, value_loss_clipped)
                
                # 总 Loss 与 反向传播
                loss = policy_loss + 0.5 * value_loss - ENT_COEFF * entropy
                optimizer.zero_grad()
                loss.backward()
                optimizer.step()
                print(f"[Update] policy_loss={policy_loss.item():.4f} value_loss={value_loss.item():.4f} entropy={entropy.item():.4f} ratio_mean={ratio.mean().item():.4f} kl≈{kl:.4f} adv_mean={advantages.mean().item():.4f} ret_mean={returns.mean().item():.4f}")
        
        epoch_avg = float(np.mean(epoch_rewards)) if len(epoch_rewards) > 0 else 0.0
        print(f"[Epoch] card={card_type} epoch={epoch+1}/{EPOCHS} files={len(epoch_rewards)} avg_reward={epoch_avg:.3f}")
        # --- 4. 保存模型 ---
        save_path = os.path.join(run_dir, f"model2_{card_type}_epoch_{epoch}.pth")
        ok = safe_torch_save({"model": model.state_dict(), "optimizer": optimizer.state_dict(), "epoch": int(epoch) + 1}, save_path)
        if ok:
            print(f"Saved model to {save_path}")

def train():
    """并行 rollout + PPO 更新的主训练入口。"""
    device = DEVICE
    action_dims = {ct: len(labels) for ct, labels in CARD_ACTION_LABELS.items()}  # 各卡动作空间维度
    print(f"Using device: {device}")

    # 模型初始化：Actor-Critic 共享 backbone，根据 card_type 输出不同 action head
    model = EnhancedTokenActorCriticV7(
        num_element_types=len(TYPE_LIST),
        num_card_types=len(action_dims),
        num_labels=max(len(v) for v in CARD_ACTION_LABELS.values()),
        action_dims=action_dims,
        hidden_dim=512,
        num_res_blocks=3
    ).to(device)

    ckpt_obj = None  # 可选加载的 checkpoint 对象
    start_epoch = 0  # 断点续训起始 epoch

    # 可选：从已有 checkpoint 继续训练（迁移学习/断点续训）
    if USE_LOAD_MODEL and os.path.exists(LOAD_MODEL_PATH):
        print(f"Loading model from {LOAD_MODEL_PATH}...")
        try:
            ckpt_obj = torch.load(LOAD_MODEL_PATH, map_location=device)
            state_dict = ckpt_obj["model"] if isinstance(ckpt_obj, dict) and "model" in ckpt_obj else ckpt_obj
            model.load_state_dict(state_dict)
            print("Model loaded successfully.")
        except Exception as e:
            print(f"Failed to load model: {e}")
    elif LOAD_MODEL_PATH:
        print(f"Warning: LOAD_MODEL_PATH is set to '{LOAD_MODEL_PATH}' but file does not exist. Starting from scratch.")

    # 优化器：PPO 通常使用 Adam；学习率由 config.LEARNING_RATE 控制
    optimizer = optim.Adam(model.parameters(), lr=LEARNING_RATE)
    if LOAD_WITH_OPTIMIZER and isinstance(ckpt_obj, dict) and "optimizer" in ckpt_obj:
        try:
            optimizer.load_state_dict(ckpt_obj["optimizer"])
            start_epoch = int(ckpt_obj.get("epoch", 0))
        except Exception as e:
            print(f"Failed to load optimizer state: {e}")


    # 训练输出目录：每次训练用时间戳 run_dir 隔离，避免覆盖
    if not os.path.exists(MODEL_SAVE_PATH):
        os.makedirs(MODEL_SAVE_PATH)

    run_ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")  # 本次训练时间戳
    run_dir = os.path.join(MODEL_SAVE_PATH, run_ts)  # 本次训练模型输出目录
    os.makedirs(run_dir, exist_ok=True)
    print(f"Run dir (models + diag logs): {run_dir}")
    log_dir = os.path.join(os.path.dirname(__file__), "log")
    os.makedirs(log_dir, exist_ok=True)
    # 使用时间戳作为子目录，确保每次训练的曲线独立
    tb_dir = os.path.join(log_dir, "tensorboard", run_ts)
    os.makedirs(tb_dir, exist_ok=True)
    writer = SummaryWriter(tb_dir)
    # 启动 TensorBoard 时指向父目录，以便对比不同 Run
    tb_root = os.path.join(log_dir, "tensorboard")
    tb_port = TB_PORT
    try:
        from tensorboard import program
        tb = program.TensorBoard()
        tb.configure(argv=[None, '--logdir', tb_root, '--port', str(tb_port)])
        tb_url = tb.launch()
        print(f"TensorBoard launched at {tb_url}")
    except Exception as e:
        print(f"TensorBoard launch skipped: {e}")

    # --- 训练循环（并行 Rollout）---
    # 目标：把“与环境交互采样”的 CPU/IO 工作丢到子进程，主进程专注做 PPO 更新。
    #
    # 注意：
    # - Windows 下多进程开销大，且 tokenizer/embedding 可能在子进程初始化耗时，MAX_WORKERS 建议保守设置。
    # - 子进程只在 CPU 上 rollout；主进程在 device(可 GPU) 上更新策略。

    max_workers = 1 if DEBUG_SINGLE_THREAD_TEST else MAX_WORKERS  # rollout 进程数
    single_thread_mode = max_workers <= 1  # 是否串行调试模式
    if single_thread_mode:
        print("Single-thread test mode enabled (no multiprocessing).")
    else:
        print(f"Parallel training enabled with {max_workers} workers.")
        # 使用 multiprocessing.Pool：支持 terminate 重启，避免单个文件卡死拖住整个 epoch
        pool = multiprocessing.Pool(processes=max_workers)

    for epoch in range(start_epoch, EPOCHS):
        
        print(f"--- Epoch {epoch+1}/{EPOCHS} ---")
        epoch_reward_sum = 0.0
        epoch_step_count = 0
        epoch_entropy_sum = 0.0
        epoch_logp_sum = 0.0
        epoch_illegal_steps = 0
        epoch_mask_blocked_sum = 0
        epoch_mask_total_sum = 0
        epoch_mask_all_blocked_steps = 0
        epoch_changed_dims_sum = 0
        epoch_blocks_count = 0
        epoch_files = set()
        epoch_diag_events = []
        epoch_diag_truncated = 0



        buffers = {ct: {"states": [], "actions": [], "log_probs": [], "rewards": [], "values": [], "dones": [], "illegals": []} for ct in CARD_ACTION_LABELS.keys()}  # epoch 级轨迹缓冲区
        
        file_paths = _iter_markdown_files(DATA_DIR)
        if not file_paths:
            print(f"[Warn] no markdown files under DATA_DIR={DATA_DIR}")
        
        # 将模型参数转到 CPU 以便 pickle 传输给子进程（GPU tensor 不可直接跨进程序列化）
        cpu_model_state = {k: v.cpu() for k, v in model.state_dict().items()}  # 传给子进程的 CPU 参数快照
        
        if single_thread_mode:
            # 串行调试：逐文件执行，便于直接在终端观察 group/element/action/reward
            for fp in tqdm(file_paths, desc=f"Epoch {epoch+1}/{EPOCHS} (Single)"):
                try:
                    result = process_file_rollout(
                        fp,
                        cpu_model_state,
                        'cpu',
                        debug_print=DEBUG_VERBOSE_ROLLOUT_STEPS,
                    )
                    if result is None:
                        continue

                    stats = result["stats"]
                    local_bufs = result["buffers"]

                    epoch_reward_sum += stats["reward_sum"]
                    epoch_step_count += stats["step_count"]
                    epoch_entropy_sum += stats["entropy_sum"]
                    epoch_logp_sum += stats["logp_sum"]
                    epoch_illegal_steps += stats["illegal_steps"]
                    epoch_mask_blocked_sum += int(stats.get("mask_blocked_sum", 0))
                    epoch_mask_total_sum += int(stats.get("mask_total_sum", 0))
                    epoch_mask_all_blocked_steps += int(stats.get("mask_all_blocked_steps", 0))
                    epoch_changed_dims_sum += stats["changed_dims_sum"]
                    epoch_blocks_count += stats["blocks_count"]
                    epoch_files.add(stats["file_name"])
                    epoch_diag_events.extend(stats.get("diag_events") or [])
                    epoch_diag_truncated += int(stats.get("diag_events_truncated", 0))

                    for ct, buf in local_bufs.items():
                        if not buf["states"]:
                            continue
                        buffers[ct]["states"].extend(buf["states"])
                        buffers[ct]["actions"].extend(buf["actions"])
                        buffers[ct]["log_probs"].extend(buf["log_probs"])
                        buffers[ct]["rewards"].extend(buf["rewards"])
                        buffers[ct]["values"].extend(buf["values"])
                        buffers[ct]["dones"].extend(buf["dones"])
                        buffers[ct]["illegals"].extend(buf["illegals"])
                except Exception as e:
                    print(f"Task failed (single-thread): {type(e).__name__}: {e}")
        else:
            # 提交任务：每个 Markdown 文件一个子进程任务
            async_results = []
            for fp in file_paths:
                # process_file_rollout 必须是顶层函数或可序列化
                res = pool.apply_async(process_file_rollout, args=(fp, cpu_model_state, 'cpu', False))
                async_results.append((fp, res))

            # 获取结果：收集每个文件的 stats 与 buffers，并聚合到当前 epoch 的总 buffers
            for fp, res in tqdm(async_results, desc=f"Epoch {epoch+1}/{EPOCHS} (Parallel)"):
                try:
                    # 设置超时时间，防止单文件死锁卡住整个训练
                    # 如果超时，说明子进程卡死，需要 terminate 整个 pool
                    result = res.get(timeout=120)
                    if result is None:
                        continue

                    # 聚合结果
                    stats = result["stats"]
                    local_bufs = result["buffers"]

                    epoch_reward_sum += stats["reward_sum"]
                    epoch_step_count += stats["step_count"]
                    epoch_entropy_sum += stats["entropy_sum"]
                    epoch_logp_sum += stats["logp_sum"]
                    epoch_illegal_steps += stats["illegal_steps"]
                    epoch_mask_blocked_sum += int(stats.get("mask_blocked_sum", 0))
                    epoch_mask_total_sum += int(stats.get("mask_total_sum", 0))
                    epoch_mask_all_blocked_steps += int(stats.get("mask_all_blocked_steps", 0))
                    epoch_changed_dims_sum += stats["changed_dims_sum"]
                    epoch_blocks_count += stats["blocks_count"]
                    epoch_files.add(stats["file_name"])
                    epoch_diag_events.extend(stats.get("diag_events") or [])
                    epoch_diag_truncated += int(stats.get("diag_events_truncated", 0))

                    # 合并 Buffer
                    for ct, buf in local_bufs.items():
                        if not buf["states"]:
                            continue
                        buffers[ct]["states"].extend(buf["states"])
                        buffers[ct]["actions"].extend(buf["actions"])
                        buffers[ct]["log_probs"].extend(buf["log_probs"])
                        buffers[ct]["rewards"].extend(buf["rewards"])
                        buffers[ct]["values"].extend(buf["values"])
                        buffers[ct]["dones"].extend(buf["dones"])
                        buffers[ct]["illegals"].extend(buf["illegals"])

                except multiprocessing.TimeoutError:
                    print(f"Timeout processing {fp}. Terminating pool to release stuck process...")
                    pool.terminate()
                    pool.join()
                    # 重建 Pool
                    pool = multiprocessing.Pool(processes=max_workers)
                    print("Pool restarted. Skipping remaining files in this epoch.")
                    break # 放弃本 Epoch 剩余文件，继续训练

                except Exception as e:
                    print(f"Task failed: {type(e).__name__}")

        # 更新模型：对每个 card_type 的聚合轨迹各自做一次 PPO 更新（共享一个模型参数空间）
        print("Updating policy...")
        for ct_k, buf in buffers.items():
            if len(buf["rewards"]) == 0:
                continue
            ppo_stats = update_ppo_env2(model, optimizer, buf["states"], buf["actions"], buf["log_probs"], buf["rewards"], buf["values"], buf["dones"], ct_k, device, buf["illegals"])
            if isinstance(ppo_stats, dict):
                writer.add_scalar(f'ppo/{ct_k}/approx_kl', float(ppo_stats.get("approx_kl", 0.0)), epoch + 1)
                writer.add_scalar(f'ppo/{ct_k}/ppo_epochs_used', float(ppo_stats.get("ppo_epochs_used", 0.0)), epoch + 1)
                writer.add_scalar(f'ppo/{ct_k}/kl_early_stop', 1.0 if ppo_stats.get("kl_early_stop") else 0.0, epoch + 1)
            buf["states"].clear(); buf["actions"].clear(); buf["log_probs"].clear(); buf["rewards"].clear(); buf["values"].clear(); buf["dones"].clear(); buf["illegals"].clear()

        avg_reward = epoch_reward_sum / epoch_step_count if epoch_step_count > 0 else 0.0
        avg_entropy = epoch_entropy_sum / epoch_step_count if epoch_step_count > 0 else 0.0
        avg_logp = epoch_logp_sum / epoch_step_count if epoch_step_count > 0 else 0.0
        illegal_ratio = (epoch_illegal_steps / epoch_step_count) if epoch_step_count > 0 else 0.0
        mask_blocked_ratio = (epoch_mask_blocked_sum / epoch_mask_total_sum) if epoch_mask_total_sum > 0 else 0.0
        avg_changed = epoch_changed_dims_sum / epoch_step_count if epoch_step_count > 0 else 0.0
        files_cnt = len(epoch_files)
        print(
            f"Epoch {epoch+1} avg_reward={avg_reward:.4f} steps={epoch_step_count} "
            f"avg_entropy={avg_entropy:.4f} avg_logp={avg_logp:.4f} illegal_ratio={illegal_ratio:.4f} "
            f"mask_blocked_ratio={mask_blocked_ratio:.4f} mask_all_blocked_steps={epoch_mask_all_blocked_steps} "
            f"avg_changed={avg_changed:.2f} files={files_cnt} blocks={epoch_blocks_count}"
        )
        writer.add_scalar('epoch/avg_reward', avg_reward, epoch+1)
        writer.add_scalar('epoch/avg_entropy', avg_entropy, epoch+1)
        writer.add_scalar('epoch/avg_logp', avg_logp, epoch+1)
        writer.add_scalar('epoch/illegal_ratio', illegal_ratio, epoch+1)
        writer.add_scalar('epoch/mask_blocked_ratio', mask_blocked_ratio, epoch+1)
        writer.add_scalar('epoch/mask_all_blocked_steps', epoch_mask_all_blocked_steps, epoch+1)
        writer.add_scalar('epoch/avg_changed_dims', avg_changed, epoch+1)
        writer.add_scalar('epoch/steps', epoch_step_count, epoch+1)
        writer.add_scalar('epoch/files', files_cnt, epoch+1)
        writer.add_scalar('epoch/blocks', epoch_blocks_count, epoch+1)
        # if (epoch + 1) % 10 == 0:
        #     run_epoch_test_preview(model, writer, device, epoch)
        writer.flush()

        _write_run_diag_logs(
            run_dir,
            epoch + 1,
            {
                "avg_reward": float(avg_reward),
                "steps": int(epoch_step_count),
                "avg_entropy": float(avg_entropy),
                "avg_logp": float(avg_logp),
                "illegal_ratio": float(illegal_ratio),
                "illegal_steps": int(epoch_illegal_steps),
                "mask_blocked_ratio": float(mask_blocked_ratio),
                "mask_all_blocked_steps": int(epoch_mask_all_blocked_steps),
                "avg_changed_dims": float(avg_changed),
                "files": int(files_cnt),
                "blocks": int(epoch_blocks_count),
            },
            epoch_diag_events,
            truncated_total=epoch_diag_truncated,
        )
        if epoch_diag_events or epoch_diag_truncated:
            print(
                f"[Diag] wrote {len(epoch_diag_events)} events "
                f"(truncated={epoch_diag_truncated}) -> {run_dir}"
            )
        
        epoch_num = epoch + 1
        save_now = (epoch_num % 20 == 0) or (epoch_num == 1)
        preview_now = (EPOCH_PSUIP_PREVIEW_EVERY > 0) and (epoch_num % EPOCH_PSUIP_PREVIEW_EVERY == 0)
        # 预览依赖磁盘上的 checkpoint；若本轮未到常规保存点也先存一份
        if save_now or preview_now:
            save_path = os.path.join(run_dir, f"model2_epoch_{epoch_num}.pth")
            ok = safe_torch_save(
                {"model": model.state_dict(), "optimizer": optimizer.state_dict(), "epoch": int(epoch_num)},
                save_path,
            )
            if ok:
                print(f"Saved model to {save_path}")
            if preview_now and ok:
                preview_dir = os.path.join(run_dir, f"preview_epoch_{epoch_num}")
                try:
                    if __package__ in {None, ""}:
                        from test_model2 import run_epoch_psuip_preview
                    else:
                        from .test_model2 import run_epoch_psuip_preview
                    print(
                        f"[Preview] epoch={epoch_num} model={save_path} "
                        f"data={EPOCH_TEST_DIR} -> {preview_dir}"
                    )
                    model.eval()
                    summary = run_epoch_psuip_preview(
                        model_path=save_path,
                        data_dir=EPOCH_TEST_DIR,
                        output_dir=preview_dir,
                        device=device,
                        deterministic=True,
                    )
                    print(
                        f"[Preview] done images_ok={summary.get('screenshot_ok_count', 0)} "
                        f"fail={summary.get('screenshot_fail_count', 0)} "
                        f"dir={summary.get('images_dir', preview_dir)}"
                    )
                except Exception as e:
                    print(f"[Preview] skipped/failed: {type(e).__name__}: {e}")
                finally:
                    model.train()

    if not single_thread_mode:
        pool.close()
        pool.join()
    writer.close()

if __name__ == '__main__':
    train()
"""
env2.train
-----------
最小 PPO 训练脚本：采样 → GAE → PPO 更新 → 保存策略。

说明：
- 仅使用结构化状态与类型嵌入，不依赖大模型 embedding
- 动作屏蔽根据环境的 `action_mask` 执行，避免重复标签
"""


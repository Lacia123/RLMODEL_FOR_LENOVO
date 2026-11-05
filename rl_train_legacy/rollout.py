import os
import json
import hashlib
import gzip
import re
import sys
import torch
import numpy as np
from torch.distributions import Categorical
from pprint import pprint

# 仓库根与包目录入 path，便于包内 tools / 脚本模式导入
_PKG_ROOT = os.path.abspath(os.path.dirname(__file__))
_REPO_ROOT = os.path.abspath(os.path.join(_PKG_ROOT, ".."))
for _p in (_REPO_ROOT, _PKG_ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

if __package__ in {None, ""}:
    from tools.md_cut import cut_for_rl, tag_to_card_type, is_passthrough_card
    from tools.parser import parse_markdown_text
    from env import CardEnv2, CARD_ACTION_LABELS, is_multi_item_card
    from collate import collate_states_v7
    from model2 import EnhancedTokenActorCriticV7
    from state_rl import TYPE_LIST, _compute_embedding_flags, element_text
    from preprocess import preprocess_markdown, preprocess_elements
else:
    from .tools.md_cut import cut_for_rl, tag_to_card_type, is_passthrough_card
    from .tools.parser import parse_markdown_text
    from .env import CardEnv2, CARD_ACTION_LABELS, is_multi_item_card
    from .collate import collate_states_v7
    from .model2 import EnhancedTokenActorCriticV7
    from .state_rl import TYPE_LIST, _compute_embedding_flags, element_text
    from .preprocess import preprocess_markdown, preprocess_elements

TAG_OPEN_RE = re.compile(r"<([A-Za-z][\w:-]*)\s*>")
TAG_CLOSE_RE = re.compile(r"</([A-Za-z][\w:-]*)\s*>")


def _get_illegal_label_mask_from_state(state) -> np.ndarray:
    """
    从 `state.label_status` 提取标签级非法掩码。

    数据约定：
    - `label_status` 是与当前 card 标签空间等长的列表；
    - 每项包含 `blocked` 字段，`1` 表示当前步骤不可选，`0` 表示可选。

    该掩码用于动作采样阶段，把非法动作概率压到接近 0，
    以降低“类型不匹配/非法重复”等约束违规。

    Args:
        state (dict): 环境状态字典。

    Returns:
        np.ndarray: shape=(num_labels,) 的 float32 向量。
    """
    ls = state.get("label_status", []) if isinstance(state, dict) else []
    mask = [float(item.get("blocked", 0)) for item in ls]
    return np.asarray(mask, dtype=np.float32)


DIAG_EVENTS_PER_FILE_CAP = 400


def _masked_sample_label(logits_1d: torch.Tensor, illegal_mask: np.ndarray):
    """
    对标签动作执行“掩码后采样”。

    处理策略：
    - 正常情况：将非法位置 logits 置为极小值（-1e9），再按 Categorical 采样；
    - 极端情况：若所有动作都被屏蔽，回退到原始 logits 采样，避免分布退化导致 NaN。

    Args:
        logits_1d (torch.Tensor): 单步标签 logits，形状约为 [num_labels]。
        illegal_mask (np.ndarray): 非法动作掩码，>0.5 视为非法。

    Returns:
        tuple[int, torch.Tensor, float, bool]:
            - action_idx: 采样动作下标；
            - log_prob: 该动作对数概率（用于 PPO）；
            - entropy: 当前策略熵（用于探索统计）；
            - all_blocked: 是否全部标签被屏蔽。
    """
    if illegal_mask.size == 0:
        dist = Categorical(logits=logits_1d)
        a = dist.sample()
        return int(a.item()), dist.log_prob(a), dist.entropy().mean().item(), False

    illegal_t = torch.tensor(illegal_mask > 0.5, dtype=torch.bool, device=logits_1d.device)
    masked_logits = logits_1d.clone()
    all_blocked = bool(torch.all(illegal_t).item())
    if all_blocked:
        dist = Categorical(logits=logits_1d)
    else:
        masked_logits[illegal_t] = -1e9
        dist = Categorical(logits=masked_logits)
    a = dist.sample()
    return int(a.item()), dist.log_prob(a), dist.entropy().mean().item(), all_blocked


def _resolve_action_label(env, env_action):
    """从 env_action 解析 start_new_item / label_idx / chosen_label。"""
    if is_multi_item_card(env.card_type):
        start_new_item, label_idx = env_action
        label_idx = int(label_idx)
        chosen = env.labels[label_idx] if 0 <= label_idx < len(env.labels) else ""
        return int(start_new_item), label_idx, chosen
    label_idx = int(env_action)
    chosen = env.labels[label_idx] if 0 <= label_idx < len(env.labels) else ""
    return None, label_idx, chosen


def _append_diag_event(stats, event: dict):
    """追加诊断事件；单文件上限避免多进程传回过大 payload。"""
    events = stats.get("diag_events")
    if events is None:
        return
    if len(events) >= DIAG_EVENTS_PER_FILE_CAP:
        stats["diag_events_truncated"] = int(stats.get("diag_events_truncated", 0)) + 1
        return
    events.append(event)

def _elem_content_short(el):
    """
    生成元素内容的短文本预览（用于调试日志/score 明细输出）。

    设计目的：
    - 不同元素类型的正文字段不统一（如 link 用 label/href，image 用 alt/src），
      该函数统一抽取“最能代表该元素”的文本。
    - 输出固定上限长度，避免日志文件过大、终端输出过长。

    Args:
        el (dict): parser 产出的单个元素对象。

    Returns:
        str: 处理后的单行短文本，最长约 160 字符（超长会追加 "...").
    """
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

def _vectorize_state(state):
    """
    将环境 state 轻量向量化，用于计算“状态变化维度数”统计。

    说明：
    - 该向量仅用于 diff 分析（cur vs next），不作为模型输入。
    - 因此不需要与 `collate_states_v7` 完全一致，只需稳定包含主要信息维度。
    - `card_type` 在单个 episode 内通常不变，这里不单独编码，避免额外开销。

    Args:
        state (dict): 环境返回的单步状态字典。

    Returns:
        np.ndarray: 1D float32 向量，拼接了 type/status/num/binary/struct/context 等特征。
    """
    # 直接提取 numpy/list 数据进行拼接，避免调用重量级的 collate_states_v7
    # 注意：这里仅用于计算 diff，不需要完全对齐模型输入的 Tensor 格式，只要包含信息即可
    
    # 标量/列表转 numpy
    elem = np.array([state["type_id"]], dtype=np.float32)
    # card_type 是字符串，无法直接 diff，忽略或转 ID（这里暂时忽略，假设卡片类型在一个 episode 中不变）
    
    # Label Status (展平)
    ls = state.get("label_status", [])
    status_list = []
    for item in ls:
        status_list.extend([float(item.get("used", 0)), float(item.get("blocked", 0))])
    # 补齐到固定长度 (假设 max_labels=20, *2=40)
    MAX_LEN = 40 
    if len(status_list) < MAX_LEN:
        status_list.extend([0.0] * (MAX_LEN - len(status_list)))
    else:
        status_list = status_list[:MAX_LEN]
    status = np.array(status_list, dtype=np.float32)

    num = np.array(state["num"], dtype=np.float32)
    binary = np.array(state["binary"], dtype=np.float32)
    struct = np.array(state["struct"], dtype=np.float32)
    ctx_num = np.array(state["ctx_num"], dtype=np.float32)
    ctx_type = np.array(state["ctx_type"], dtype=np.float32) # ctx_type 可能是 list 或 array
    
    return np.concatenate([elem, status, num, binary, struct, ctx_num, ctx_type], axis=0)

def _init_model_for_rollout(model_state_dict, device_str):
    """
    在子进程/单文件 rollout 中按需初始化推理模型。

    该函数会：
    1) 根据 `CARD_ACTION_LABELS` 动态构造每种 card 的动作维度；
    2) 创建与训练一致结构的 `EnhancedTokenActorCriticV7`；
    3) 加载主进程传入的参数并切换到 eval 模式。

    Args:
        model_state_dict (dict): 已训练模型参数（通常由主进程广播）。
        device_str (str): 设备字符串，如 "cpu"、"cuda:0"。

    Returns:
        tuple: (model, device)
    """
    device = torch.device(device_str)
    action_dims = {ct: len(labels) for ct, labels in CARD_ACTION_LABELS.items()}
    model = EnhancedTokenActorCriticV7(
        num_element_types=len(TYPE_LIST),
        num_card_types=len(action_dims),
        num_labels=max(len(v) for v in CARD_ACTION_LABELS.values()),
        action_dims=action_dims,
        hidden_dim=512,
        num_res_blocks=3
    ).to(device)
    model.load_state_dict(model_state_dict)
    model.eval()
    return model, device

def _normalize_card_type(tag_name: str) -> str:
    """规范化标签名到 CARD_ACTION_LABELS 中的 card_type。"""
    card = tag_to_card_type(tag_name)
    return card if card in CARD_ACTION_LABELS else ""


def _extract_tagged_blocks(md_text: str):
    """
    从已标注文本中提取 `<card_type>...</card_type>` 块。

    Returns:
        list[tuple[str, str, list|None]]: [(card_type, block_text, elements_or_None), ...]
        elements 为 None 时表示需再解析 block_text。
    """
    lines = md_text.splitlines()
    blocks = []
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        m_open = TAG_OPEN_RE.fullmatch(line)
        if not m_open:
            i += 1
            continue
        raw_tag = m_open.group(1)
        card_type = _normalize_card_type(raw_tag)
        if not card_type:
            i += 1
            continue
        end_tag = raw_tag
        buf = []
        i += 1
        while i < len(lines):
            cur = lines[i].strip()
            m_close = TAG_CLOSE_RE.fullmatch(cur)
            if m_close and m_close.group(1).lower() == end_tag.lower():
                break
            buf.append(lines[i])
            i += 1
        block_text = "\n".join(buf).strip()
        if block_text:
            blocks.append((card_type, block_text, None))
        i += 1
    return blocks


def _looks_like_tagged_markdown(md_text: str) -> bool:
    """粗判文本是否已经是 `<card>...</card>` 标注格式。"""
    for line in md_text.splitlines():
        m = TAG_OPEN_RE.fullmatch(line.strip())
        if m and _normalize_card_type(m.group(1)):
            return True
    return False


def _extract_training_blocks(md_text: str):
    """
    统一训练分块入口：
    - 已标注 XML 卡块：沿用 tagged 解析
    - 普通 Markdown：走 rl_train_legacy.tools.md_cut.cut_for_rl

    Returns:
        list[tuple[str, str, list|None]]: [(card_type, block_text, elements_or_None), ...]
    """
    if _looks_like_tagged_markdown(md_text):
        return _extract_tagged_blocks(md_text)

    blocks = []
    for rl_block in cut_for_rl(md_text, use_separator=True):
        # Topology 等透传卡不进 RL 训练缓冲
        if is_passthrough_card(rl_block.card_type) or rl_block.card_type not in CARD_ACTION_LABELS:
            continue
        if not rl_block.elements:
            continue
        blocks.append((rl_block.card_type, rl_block.block_text, rl_block.elements))
    return blocks

def _read_markdown(file_path):
    """
    读取 markdown 文件内容（utf-8）。

    Args:
        file_path (str): 文件路径。

    Returns:
        str | None: 读取成功返回文本；失败返回 None（并打印错误信息）。
    """
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return f.read()
    except Exception as e:
        print(f"Error reading file {file_path}: {e}")
        return None

def _load_flags_cache(file_path):
    """
    加载当前 markdown 文件对应的语义 flags 缓存。

    缓存命名规则：`<file_path>.flags.json`，内部以文本 md5 为键。
    读取失败时不中断 rollout，回退为空缓存继续执行。

    Args:
        file_path (str): markdown 文件路径。

    Returns:
        tuple[str, dict]: (cache_path, file_flags_cache)
    """
    cache_path = file_path + ".flags.json"
    file_flags_cache = {}
    if os.path.exists(cache_path):
        try:
            with open(cache_path, 'r', encoding='utf-8') as f:
                file_flags_cache = json.load(f)
        except Exception as e:
            print(f"Warning: Failed to load flags cache for {file_path}: {e}")
    return cache_path, file_flags_cache

def _save_flags_cache(cache_path, file_flags_cache):
    """
    将语义 flags 缓存落盘。

    Args:
        cache_path (str): 缓存文件路径。
        file_flags_cache (dict): 待保存缓存字典。
    """
    try:
        with open(cache_path, 'w', encoding='utf-8') as f:
            json.dump(file_flags_cache, f, ensure_ascii=False)
    except Exception as e:
        print(f"Warning: Failed to save flags cache for {cache_path}: {e}")

def _sanitize_filename(name: str) -> str:
    """
    将文件名转换为可安全落盘的名称（跨平台友好）。

    - Windows 非法字符会替换为 `_`；
    - 去除前后空白和末尾点；
    - 为空时回退为 `unnamed`。
    """
    bad = '<>:"/\\|?*'
    out = ''.join('_' if c in bad else c for c in name)
    out = out.strip().strip('.')
    return out or "unnamed"

def _scores_output_path(file_path: str) -> str:
    """
    生成单文件逐元素分数日志输出路径（jsonl.gz）。

    输出目录固定为当前脚本目录下：
    `Scores_of_each_element_in_a_single_file/`
    """
    out_dir = os.path.join(os.path.dirname(__file__), "Scores_of_each_element_in_a_single_file")
    os.makedirs(out_dir, exist_ok=True)
    base = _sanitize_filename(os.path.basename(file_path))
    stem, _ext = os.path.splitext(base)
    return os.path.join(out_dir, f"{stem}.jsonl.gz")

def _parsed_elements_output_path(file_path: str) -> str:
    """
    生成“元素解析结果”输出路径（每个源文件对应一个 json 文件）。

    输出目录：当前脚本目录下的 `temp/`
    """
    out_dir = os.path.join(os.path.dirname(__file__), "temp")
    os.makedirs(out_dir, exist_ok=True)
    base = _sanitize_filename(os.path.basename(file_path))
    stem, _ext = os.path.splitext(base)
    return os.path.join(out_dir, f"{stem}.elements.json")

def _prepare_block_elements(block, file_flags_cache, elements=None):
    """
    准备 block 元素列表并填充语义 flags。

    Args:
        block: markdown 块文本（elements 为空时用于解析）
        file_flags_cache: 语义 flags 缓存
        elements: 若已由 cut_for_rl 给出则直接使用，避免二次解析漂移
    """
    if elements is None:
        elements = parse_markdown_text(block)
    elements = preprocess_elements(list(elements) if elements else [])
    if not elements:
        return [], False
    cache_updated = False
    for el in elements:
        txt = element_text(el)
        if txt and len(txt) > 1:
            txt_hash = hashlib.md5(txt.encode('utf-8')).hexdigest()
            if txt_hash in file_flags_cache:
                el["_precomputed_flags"] = file_flags_cache[txt_hash]
            else:
                flags = _compute_embedding_flags(txt)
                if flags:
                    el["_precomputed_flags"] = flags
                    file_flags_cache[txt_hash] = flags
                    cache_updated = True
    return elements, cache_updated

def _rollout_single_block(block, card_type, elements, model, device, stats, scores_write=None, block_index=None, debug_print=False):
    """
    对单个 card block 执行完整 rollout，并返回 PPO 所需轨迹片段。

    核心流程：
    1) 初始化 `CardEnv2`，逐步读取 state；
    2) 前向模型得到 logits/value；
    3) 依据 `label_status.blocked` 构造非法动作掩码并采样；
       - 对 MULTI_ITEM_CARDS：先采样 `start_new_item`，再采样 label；
       - 其它 card：直接采样 label。
    4) 调用 `env.step` 获取奖励、done、info；
    5) 累计统计量（reward、entropy、illegal、mask 覆盖度、状态变化维度等）；
    6) 可选写入逐步 score 明细，便于离线排查策略行为。

    Args:
        block (str): 当前 block 原文。
        card_type (str): 当前 block 对应卡片类型。
        elements (list[dict]): block 解析后的元素列表。
        model: 已加载的策略模型。
        device: 设备对象（当前函数中主要保持接口一致性）。
        stats (dict): 跨 block 累加的统计字典（原地更新）。
        scores_write (callable | None): 若提供，则每步写一条调试记录。
        block_index (int | None): 当前 block 序号，用于日志定位。
        debug_print (bool): 是否打印详细 step 调试信息。

    Returns:
        tuple: (states, actions, log_probs, rewards, values, dones, illegals)
    """
    env = CardEnv2(card_type, block, elements)
    state = env.reset()
    states = []
    actions = []
    log_probs = []
    rewards = []
    values = []
    dones = []
    illegals = []
    step_i = 0

    while state is not None:
        # 将单步 state 包装成 batch=1，沿用训练时同一 collate 逻辑。
        batch = collate_states_v7([state])
        with torch.no_grad():
            logits, value = model(batch, card_type)
        # 从状态中提取“当前步骤不可选标签”掩码，避免采样非法动作。
        illegal_label_mask = _get_illegal_label_mask_from_state(state)
        blocked_count = int(np.sum(illegal_label_mask > 0.5))
        total_count = int(illegal_label_mask.shape[0]) if illegal_label_mask.ndim > 0 else 0
        stats["mask_blocked_sum"] += blocked_count
        stats["mask_total_sum"] += total_count
        all_blocked = total_count > 0 and blocked_count >= total_count
        if all_blocked:
            stats["mask_all_blocked_steps"] += 1

        el_idx = env.current_element_index
        cur_el = env.elements[el_idx] if 0 <= el_idx < len(env.elements) else {}
        cur_etype = str(cur_el.get("type", "") or "")
        cur_txt = element_text(cur_el) or _elem_content_short(cur_el)
        cur_txt = str(cur_txt)
        if len(cur_txt) > 160:
            cur_txt = cur_txt[:160] + "..."

        if is_multi_item_card(card_type):
            # 多条目卡动作为二元组：(是否开启新 item, 标签动作)
            new_item_logits, label_logits = logits
            dist_new = Categorical(logits=new_item_logits)
            a_new = dist_new.sample()
            label_action, label_logp, label_ent, _ = _masked_sample_label(
                label_logits.squeeze(0), illegal_label_mask
            )
            logp = dist_new.log_prob(a_new) + label_logp
            ent = (dist_new.entropy().mean().item() + label_ent)
            env_action = (int(a_new.item()), int(label_action))
        else:
            # 其它卡片类型仅有单一标签动作。
            label_action, label_logp, label_ent, _ = _masked_sample_label(
                logits.squeeze(0), illegal_label_mask
            )
            logp = label_logp
            ent = label_ent
            env_action = int(label_action)

        start_new_item, label_idx, chosen_label = _resolve_action_label(env, env_action)

        if all_blocked:
            open_labels = [
                env.labels[i]
                for i in range(min(len(env.labels), total_count))
                if float(illegal_label_mask[i]) <= 0.5
            ]
            blocked_labels = [
                env.labels[i]
                for i in range(min(len(env.labels), total_count))
                if float(illegal_label_mask[i]) > 0.5
            ]
            used_nonzero = {
                str(k): int(v) for k, v in (env.used_counts or {}).items() if int(v) > 0
            }
            _append_diag_event(stats, {
                "kind": "mask_all_blocked",
                "file": stats.get("file_name"),
                "card": str(env.card_type),
                "bi": int(block_index) if block_index is not None else None,
                "si": int(step_i),
                "ei": int(el_idx),
                "et": cur_etype,
                "ec": cur_txt,
                "blocked": int(blocked_count),
                "total": int(total_count),
                "open_labels": open_labels[:32],
                "blocked_labels": blocked_labels[:32],
                "used": used_nonzero,
                "chosen": chosen_label,
                "new_item": start_new_item,
            })

        step_record = None
        if scores_write is not None:
            if is_multi_item_card(env.card_type):
                action_desc = (
                    f"start_new_item={int(start_new_item)}, label={chosen_label}, "
                    f"label_idx={int(label_idx)}"
                )
            else:
                action_desc = f"label={chosen_label}, label_idx={label_idx}"
            step_record = {
                "t": "step",
                "bi": int(block_index) if block_index is not None else None,
                "card": str(env.card_type),
                "si": int(step_i),
                "ei": int(el_idx),
                "et": cur_etype,
                "ec": cur_txt if len(cur_txt) <= 600 else (cur_txt[:600] + "..."),
                "act": action_desc,
            }

        # step 前取期望标签（step 后 index 已前进）
        try:
            exp_labels = sorted(env._expected_labels(cur_el) or [])
        except Exception:
            exp_labels = []

        # 与环境交互，得到下一状态和奖励信号。
        next_state, reward, done, info = env.step(env_action)
        stats["reward_sum"] += reward
        stats["step_count"] += 1
        stats["entropy_sum"] += ent
        stats["logp_sum"] += float(logp.item())
        ir = bool(info.get("is_illegal_repeat"))
        tm = bool(info.get("is_type_mismatch"))
        mutex = bool(info.get("is_mutex_violation"))
        stats["illegal_steps"] += 1 if (ir or tm) else 0
        if ir or tm or mutex:
            reasons = []
            if tm:
                reasons.append("type_mismatch")
            if ir:
                reasons.append("illegal_repeat")
            if mutex:
                reasons.append("mutex")
            _append_diag_event(stats, {
                "kind": "illegal",
                "file": stats.get("file_name"),
                "card": str(env.card_type),
                "bi": int(block_index) if block_index is not None else None,
                "si": int(step_i),
                "ei": int(el_idx),
                "et": cur_etype,
                "ec": cur_txt,
                "label": chosen_label,
                "label_idx": int(label_idx),
                "new_item": start_new_item,
                "expected": exp_labels,
                "mismatch_etype": info.get("mismatch_etype"),
                "ir": int(ir),
                "tm": int(tm),
                "mutex": int(mutex),
                "reason": "+".join(reasons),
                "reward": float(reward),
            })
        # 统计“状态变化维度数”，用于衡量一步动作对状态机影响强度。
        cur_vec = _vectorize_state(state)
        nxt_vec = _vectorize_state(next_state) if next_state is not None else np.zeros_like(cur_vec)
        diff_idx = np.where(np.abs(nxt_vec - cur_vec) > 1e-6)[0]
        stats["changed_dims_sum"] += int(diff_idx.shape[0])
        states.append(state)
        actions.append(env_action)
        log_probs.append(logp.cpu())
        rewards.append(float(reward))
        values.append(value.detach().cpu().squeeze())
        dones.append(done)
        illegals.append(1.0 if (ir or tm) else 0.0)

        if step_record is not None:
            step_record["r"] = float(reward)
            step_record["ir"] = 1 if ir else 0
            step_record["tm"] = 1 if tm else 0
            step_record["era"] = float(info.get("episode_reward_addon", 0.0) or 0.0)
            if "new_item_aligned" in info:
                step_record["nia"] = 1 if info.get("new_item_aligned") else 0
            if info.get("prior_debug"):
                step_record["prior"] = info.get("prior_debug")
            scores_write(step_record)
            if debug_print:
                print(
                    f"[DEBUG][group card={step_record.get('card')} bi={step_record.get('bi')}] "
                    f"step={step_record.get('si')} elem=({step_record.get('et')}) "
                    f"content={step_record.get('ec')} action={step_record.get('act')} "
                    f"reward={step_record.get('r'):.3f} tm={step_record.get('tm')} ir={step_record.get('ir')}"
                )

        state = next_state
        step_i += 1
        
    return states, actions, log_probs, rewards, values, dones, illegals

def process_file_rollout(file_path, model_state_dict, device_str='cpu', debug_print=False):
    """
    单个 Markdown 文件的 Rollout 入口函数（供多进程调用）。

    流程概览：
    1. 根据主进程传入的参数 state_dict 初始化模型到指定 device。
    2. 读取 markdown，构造 stats 与 local_buffers。
    3. 加载语义 flags 缓存（.flags.json）。
    4. 用 rl_train_legacy.tools.md_cut.cut_for_rl（或已标注 XML）分块并选定 card_type。
    5. 对每个 block 解析/复用 elements，填充 flags，调用 CardEnv2 rollout。
    6. 返回 {"stats", "buffers"} 给主进程做 PPO 更新。

    Args:
        file_path (str): Markdown 文件路径。
        model_state_dict (dict): 主进程传入的模型参数字典。
        device_str (str): 推理使用的设备字符串，例如 "cpu" 或 "cuda:0"。

    Returns:
        dict | None: 正常时返回 {"stats": stats, "buffers": local_buffers}；
                     若文件读取失败则返回 None。
    """
    model, device = _init_model_for_rollout(model_state_dict, device_str)
    stats = {
        "reward_sum": 0.0,
        "step_count": 0,
        "entropy_sum": 0.0,
        "logp_sum": 0.0,
        "illegal_steps": 0,
        "mask_blocked_sum": 0,
        "mask_total_sum": 0,
        "mask_all_blocked_steps": 0,
        "changed_dims_sum": 0,
        "blocks_count": 0,
        "file_name": os.path.basename(file_path),
        "diag_events": [],
        "diag_events_truncated": 0,
    }
    local_buffers = {ct: {"states": [], "actions": [], "log_probs": [], "rewards": [], "values": [], "dones": [], "illegals": []} for ct in CARD_ACTION_LABELS.keys()}
    md = _read_markdown(file_path)

    if md is None:
        return None

    cache_path, file_flags_cache = _load_flags_cache(file_path)
    
    md = preprocess_markdown(md)
    training_blocks = _extract_training_blocks(md)

    cache_updated = False
    out_path = _scores_output_path(file_path)



    # 临时保存用元素解析结果目录
    parsed_elements_path = _parsed_elements_output_path(file_path)
    parsed_elements_records = []

    def _scores_write_line(fh, obj: dict):
        """
        将单条 score 记录写入 jsonl.gz 文件。

        约定：
        - `bi` 为空时不输出该字段，减少噪声；
        - 使用紧凑 JSON separators，降低日志体积。
        """
        if obj is None:
            return
        if "bi" in obj and obj["bi"] is None:
            obj.pop("bi", None)
        fh.write(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n")

    # 将逐步调试信息写为 gzip 压缩 jsonl，便于大规模训练时存储和后处理。
    with gzip.open(out_path, "wt", encoding="utf-8", newline="\n", compresslevel=1) as scores_f:
        _scores_write_line(scores_f, {
            "t": "file_start",
            "schema": "scores_jsonl_gz_v1",
            "file": os.path.basename(file_path),
        })
        

        # 逐 block 执行 rollout，最终按 card_type 聚合到 local_buffers。
        for bi, block_info in enumerate(training_blocks):
            card_type, block, preset_elements = block_info
            stats["blocks_count"] += 1
            if card_type not in CARD_ACTION_LABELS:
                continue
            elements, updated = _prepare_block_elements(
                block, file_flags_cache, elements=preset_elements
            )

            parsed_elements_records.append({
                "block_index": int(bi),
                "card_type": str(card_type),
                "elements": elements,
            })


            if not elements:
                continue

            if updated:
                cache_updated = True

            block_preview = block.replace("\r\n", "\n").strip()
            if len(block_preview) > 600:
                block_preview = block_preview[:600] + "..."
            _scores_write_line(scores_f, {
                "t": "block",
                "bi": int(bi),
                "card": str(card_type),
                "text": block_preview,
            })
            if debug_print:
                print(
                    f"[DEBUG][group_start] file={os.path.basename(file_path)} bi={int(bi)} "
                    f"card={card_type} preview={block_preview}"
                )

            states, actions, log_probs, rewards, values, dones, illegals = _rollout_single_block(
                block,
                card_type,
                elements,
                model,
                device,
                stats,
                scores_write=lambda obj: _scores_write_line(scores_f, obj),
                block_index=int(bi),
                debug_print=debug_print,
            )

            local_buffers[card_type]["states"].extend(states)
            local_buffers[card_type]["actions"].extend(actions)
            local_buffers[card_type]["log_probs"].extend(log_probs)
            local_buffers[card_type]["rewards"].extend(rewards)
            local_buffers[card_type]["values"].extend(values)
            local_buffers[card_type]["dones"].extend(dones)
            local_buffers[card_type]["illegals"].extend(illegals)

        _scores_write_line(scores_f, {
            "t": "file_end",
            "reward_sum": float(stats.get("reward_sum", 0.0)),
            "step_count": int(stats.get("step_count", 0)),
            "blocks_count": int(stats.get("blocks_count", 0)),
            "mask_blocked_sum": int(stats.get("mask_blocked_sum", 0)),
            "mask_total_sum": int(stats.get("mask_total_sum", 0)),
            "mask_all_blocked_steps": int(stats.get("mask_all_blocked_steps", 0)),
        })

    # 每个输入 markdown 文件输出一个元素解析结果文件，便于离线排查 parser 效果。
    try:
        with open(parsed_elements_path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "file": os.path.basename(file_path),
                    "source_path": file_path,
                    "blocks_count": len(parsed_elements_records),
                    "blocks": parsed_elements_records,
                },
                f,
                ensure_ascii=False,
                indent=2,
            )
    except Exception as e:
        print(f"Warning: Failed to save parsed elements for {file_path}: {e}")

    if cache_updated:
        _save_flags_cache(cache_path, file_flags_cache)
    return {"stats": stats, "buffers": local_buffers}

# -*- coding: utf-8 -*-
"""
RL 状态构建模块 (State Builder)
===============================

本模块负责将 Markdown 解析后的元素（Element）转换为强化学习模型可接受的数值化状态向量。
遵循以下设计要求：
1. 计算元素字符占比（排除图表/表格/图片/按钮）。
2. 支持特定元素类型集合（包含 li，排除 ul/ol）。
3. 集成 FlagEmbedding 进行语义特征提取（可选，回退到正则）。
4. 包含 Card 类型信息。
5. 包含已使用标签和可使用标签信息。

使用方式：
    state = build_element_state_rl(block_text, elements, index, card_type, available_labels, used_labels_mask)
"""

import re
import math
import numpy as np
import os


from typing import List, Dict, Any, Optional
try:
    from .config import USE_SEMANTIC_FEATURES
except ImportError:
    from config import USE_SEMANTIC_FEATURES

try:
    import spacy
    _HAS_SPACY = True
except ImportError:
    spacy = None
    _HAS_SPACY = False

# 尝试导入 FlagEmbedding，若不可用则设为 None
try:
    from FlagEmbedding import FlagModel
    _HAS_FLAG_MODEL = True
except ImportError:
    FlagModel = None
    _HAS_FLAG_MODEL = False

# ==========================================
# 1. 类型定义与正则常量
# ==========================================

# 支持的 Markdown 元素类型列表
# 注意：li 包含 ul/ol 的子项；table/chart/link/image/hr/unknown 均为独立类型
TYPE_LIST = [
    "h1", "h2", "h3", "h4", "h5", "h6",
    "quote", "paragraph", "focus_paragraph", "long_p", "short_p",
    "code", "icon", "li", "table", "chart", "topology", "math",
    "link", "button", "film", "image", "image_group", "hr", "unknown"
]
TYPE_ID_MAP = {t: i for i, t in enumerate(TYPE_LIST)}

# 不参与字符总数计算的非文本元素类型
NON_TEXT_TYPES = {"table", "chart", "topology", "image", "image_group", "button", "hr", "code", "math"}

def normalize_clip(x, cap):
    """数值归一化与截断工具函数。"""
    if x is None:
        return 0.0
    try:
        return float(min(float(x) / float(cap), 1.0))
    except Exception:
        return 0.0

# --- 正则表达式定义 ---
DATE_RE = [
    re.compile(r"\d{4}[-/.年]\d{1,2}([-/.月]\d{1,2})?"),
    re.compile(r"\d{4}年\d{1,2}月(\d{1,2}日)?"),
]
TIME_RE = re.compile(r"\b\d{1,2}:\d{1,2}(:\d{1,2})?\b")
PERCENT_RE = re.compile(r"\d+(?:\.\d+)?%")
CURRENCY_RE = re.compile(r"[¥￥$€£]")
UNIT_RE = re.compile(r"\b(?:kg|g|mg|lb|m|cm|mm|km|s|ms|us|h|L|ml|°C|K|Hz|kHz|MHz|GHz|MB|GB|TB)\b")
LINK_MD_RE = re.compile(r"\[[^\]]+\]\([^\)]+\)")
URL_RE = re.compile(r"https?://[\w\-\.\?&=%/#]+|www\.[\w\-\.]+")
RATING_RE = re.compile(r"⭐|★|☆")
STATUS_ICON_RE = re.compile(r"[✅⚠️🔄❌🆕]")


# ==========================================
# 2. FlagEmbedding 模型单例
# ==========================================
_FLAG_MODEL_INSTANCE = None

def _get_flag_model():
    global _FLAG_MODEL_INSTANCE
    if _FLAG_MODEL_INSTANCE is None and _HAS_FLAG_MODEL:
        try:
            # 使用轻量级模型或根据环境配置
            _FLAG_MODEL_INSTANCE = FlagModel("BAAI/bge-large-zh-v1.5", use_fp16=True) 
        except Exception as e:
            print(f"[StateRL] Warning: Failed to load FlagModel: {e}")
    return _FLAG_MODEL_INSTANCE


_SPACY_NLP_INSTANCE = None
_SPACY_ANCHOR_KEYS = None
_SPACY_ANCHOR_VECS = None

def _get_spacy_nlp():
    global _SPACY_NLP_INSTANCE
    if _SPACY_NLP_INSTANCE is None and _HAS_SPACY:
        try:
            _SPACY_NLP_INSTANCE = spacy.load("zh_core_web_trf")
        except Exception:
            try:
                _SPACY_NLP_INSTANCE = spacy.load("zh_core_web_sm")
            except Exception:
                _SPACY_NLP_INSTANCE = None
    return _SPACY_NLP_INSTANCE

def _normalize_vec(v) -> np.ndarray:
    if v is None:
        return np.zeros((0,), dtype=np.float32)
    vec = np.asarray(v, dtype=np.float32).reshape(-1)
    denom = float(np.linalg.norm(vec))
    if denom <= 0.0:
        return vec
    return vec / denom

def _compute_embedding_spacy(text: str) -> Dict[str, int]:
    nlp = _get_spacy_nlp()
    if not nlp or not text.strip():
        return {}

    anchors = {
        "has_date": "日期 时间 年月日",
        "has_time": "几点钟 时刻 时间",
        "has_percent": "百分比 占比 率",
        "has_currency": "金额 价格 费用 钱",
        "has_formula": "数学公式 等式 计算",
        "has_unit": "单位 度量衡 重量 长度",
        "has_entity_name": "公司 机构 人名 地点 专有名词",
        "has_number": "数字 数值 编号"
    }

    global _SPACY_ANCHOR_KEYS, _SPACY_ANCHOR_VECS
    try:
        if _SPACY_ANCHOR_KEYS is None or _SPACY_ANCHOR_VECS is None:
            _SPACY_ANCHOR_KEYS = list(anchors.keys())
            docs = [nlp(anchors[k]) for k in _SPACY_ANCHOR_KEYS]
            vecs = [_normalize_vec(getattr(d, "vector", None)) for d in docs]
            if any(v.size == 0 for v in vecs):
                _SPACY_ANCHOR_KEYS, _SPACY_ANCHOR_VECS = None, None
                return {}
            _SPACY_ANCHOR_VECS = np.stack(vecs, axis=0)

        text_doc = nlp(text)
        text_vec = _normalize_vec(getattr(text_doc, "vector", None))
        if text_vec.size == 0:
            return {}

        scores = np.matmul(_SPACY_ANCHOR_VECS, text_vec)
        threshold = 0.6
        flags = {}
        for idx, k in enumerate(_SPACY_ANCHOR_KEYS):
            flags[k] = 1 if float(scores[idx]) > threshold else 0
        return flags
    except Exception:
        return {}



def _compute_embedding_flags(text: str) -> Dict[str, int]:
    """使用 Embedding 相似度计算语义 Flags（耗时操作，仅在模型可用时启用）。"""
    if not USE_SEMANTIC_FEATURES:
        return {}
    model = _get_flag_model()
    if not model or not text.strip():
        return {} # 回退到正则或空
    
    # 定义语义锚点
    anchors = {
        "has_date": "日期 时间 年月日",
        "has_time": "几点钟 时刻 时间",
        "has_percent": "百分比 占比 率",
        "has_currency": "金额 价格 费用 钱",
        "has_formula": "数学公式 等式 计算",
        "has_unit": "单位 度量衡 重量 长度",
        "has_entity_name": "公司 机构 人名 地点 专有名词",
        "has_number": "数字 数值 编号"
    }
    
    try:
        # 批量编码：[text, anchor1, anchor2, ...]
        keys = list(anchors.keys())
        queries = [anchors[k] for k in keys]
        
        # 编码文本和锚点
        text_emb = model.encode([text])
        query_embs = model.encode(queries)
        
        # 计算相似度 (Cosine Similarity)
        scores = text_emb @ query_embs.T # (1, N)
        scores = scores[0]
        
        # 阈值判定 (经验值，需调整)
        threshold = 0.6
        flags = {}
        for idx, k in enumerate(keys):
            flags[k] = 1 if scores[idx] > threshold else 0
        return flags
    except Exception:
        return {}

# ==========================================
# 3. 文本处理辅助函数
# ==========================================

def safe_text(x):
    if x is None:
        return ""
    x = str(x)
    return x.replace("\r\n", "\n").replace("\r", "\n")

def element_text(el):
    """提取文本，兼容 text/content/items/images。"""
    if str(el.get("type", "")).lower() == "image_group":
        parts = []
        for im in el.get("images") or []:
            if isinstance(im, dict):
                parts.append(str(im.get("content") or im.get("alt") or im.get("src") or ""))
        return safe_text(" ".join(p for p in parts if p) or el.get("content"))
    return safe_text(el.get("text") or el.get("content") or " ".join(map(str, el.get("items", []))))

def type_id_from_name(t):
    """
    类型映射，特殊处理：
    - ul/ol -> li (假设已被打平或视为列表内容)
    - 其他 -> 原样映射或 unknown
    """
    t = (t or "unknown").lower()
    if t == "img":
        t = "image"
    if t == "a":
        t = "link"
    if t in {"ul", "ol"}:
        t = "li" 
    return TYPE_ID_MAP.get(t, TYPE_ID_MAP["unknown"])

def char_len(s):
    return len(s or "")

def token_split(s):
    toks = [t for t in re.split(r"\s+", s.strip()) if t]
    return toks

# ==========================================
# 4. 规则特征检测 (正则实现)
# ==========================================

def has_date(s):
    s = safe_text(s)
    for r in DATE_RE:
        if r.search(s): return 1
    return 0

def has_time(s): return 1 if TIME_RE.search(safe_text(s)) else 0
def has_percent(s): return 1 if PERCENT_RE.search(safe_text(s)) else 0
def has_currency(s): return 1 if CURRENCY_RE.search(safe_text(s)) else 0
def has_formula(s): return 1 if any(ch in s for ch in "=+-*/^") else 0
def has_unit(s): return 1 if UNIT_RE.search(safe_text(s)) else 0
def has_number(s): return 1 if re.search(r"\d", safe_text(s)) else 0
def has_rating(s): return 1 if RATING_RE.search(safe_text(s)) else 0
def has_status_icon(s): return 1 if STATUS_ICON_RE.search(safe_text(s)) else 0
def has_entity_name(s):
    s = safe_text(s)
    if re.search(r"[A-Z][A-Za-z]{1,}", s): return 1
    if re.search(r"[\u4e00-\u9fa5]{2,}", s): return 1
    return 0

# ==========================================
# 5. 核心状态构建函数
# ==========================================

def build_element_state_rl(block_text, elements, index, card_type, available_labels, used_labels_mask=None, action_mask=None, caps=None):
    """
    构建强化学习状态字典 (Updated)。

    Args:
        block_text (str): 块原始文本。
        elements (list): 元素列表。
        index (int): 当前元素索引。
        card_type (str): 当前卡片类型名称。
        available_labels (list): 当前卡片可用的标签列表。
        used_labels_mask (list): 标签使用状态 (0=未使用, 1=已使用)。
        action_mask (list): 动作约束掩码 (0=可选, 1=不可选/屏蔽)。
        caps (dict): 归一化参数。
    """
    if caps is None:
        caps = {
            "char_len": 2000,
            "token_len": 500,
            "avg_token_len": 20,
            "sibling_count": 50,
        }

    el = elements[index]
    tname = (el.get("type") or "unknown").lower()
    # 类型映射：ul/ol -> li
    if tname in {"ul", "ol"}:
        mapped_tname = "li"
    else:
        mapped_tname = tname
    
    txt = element_text(el)
    
    # 1. 计算有效总字符数（排除图表等）
    # ------------------------------------------------
    valid_total_len = 0
    for e in elements:
        et = (e.get("type") or "").lower()
        if et not in NON_TEXT_TYPES:
            valid_total_len += len(element_text(e))
    
    cl = char_len(txt)
    # 只有当当前元素不是排除类型时，才计算占比；否则为 0
    len_share = 0.0
    if mapped_tname not in NON_TEXT_TYPES and valid_total_len > 0:
        len_share = cl / float(valid_total_len)
    
    # 2. 元素类型信息
    # ------------------------------------------------
    tid = type_id_from_name(mapped_tname)
    
    # 3. 语义 Flags
    # ------------------------------------------------
    flag_keys = [
        "has_date", "has_time", "has_percent", "has_currency",
        "has_formula", "has_unit", "has_entity_name", "has_number",
        "has_rating", "has_status_icon"
    ]
    # 轻量语义（正则）始终生效；关闭 embedding 时仅保留这套特征。
    semantic_flags = {
        "has_date": has_date(txt),
        "has_time": has_time(txt),
        "has_percent": has_percent(txt),
        "has_currency": has_currency(txt),
        "has_formula": has_formula(txt),
        "has_unit": has_unit(txt),
        "has_entity_name": has_entity_name(txt),
        "has_number": has_number(txt),
        "has_rating": has_rating(txt),
        "has_status_icon": has_status_icon(txt),
    }

    # 仅在启用语义特征时，叠加预计算/embedding 判定结果（OR 融合）。
    if USE_SEMANTIC_FEATURES:
        # 优化：优先检查 element 中是否已有预计算的 flags
        # 如果有，直接融合，不再实时调用 FlagModel
        precomputed_flags = el.get("_precomputed_flags")
        if precomputed_flags:
            for k, v in precomputed_flags.items():
                if v == 1:
                    semantic_flags[k] = 1
        elif _get_flag_model():
            emb_flags = _compute_embedding_flags(txt)
            if emb_flags:
                for k, v in emb_flags.items():
                    if v == 1:
                        semantic_flags[k] = 1
        elif _get_spacy_nlp():
            emb_flags = _compute_embedding_spacy(txt)
            if emb_flags:
                for k, v in emb_flags.items():
                    if v == 1:
                        semantic_flags[k] = 1

    semantic_vec = [semantic_flags.get(k, 0) for k in flag_keys]

    # 4. Card 类型信息 (需要外部提供 Card ID 映射或 One-Hot，这里简化为 Hash 或透传)
    # ------------------------------------------------
    # 假设上层会将 card_type 转换为 ID，或者这里返回 string 供上层处理
    
    # 5. 构建统一的 Label Status 列表 (融合可用性、使用状态、约束)
    # ------------------------------------------------
    # 格式：[{ "label": "title", "used": 0, "blocked": 0 }, ...]
    # 注意：需要处理数组长度对齐问题 (used_labels_mask 可能有 Padding)
    label_status = []
    
    # 确保掩码不为空
    curr_usage = used_labels_mask if used_labels_mask is not None else [0] * len(available_labels)
    curr_mask = action_mask if action_mask is not None else [0] * len(available_labels)
    
    for i, lbl in enumerate(available_labels):
        # 安全获取状态值 (防止越界)
        is_used = int(curr_usage[i]) if i < len(curr_usage) else 0
        is_blocked = int(curr_mask[i]) if i < len(curr_mask) else 0
        
        label_status.append({
            "label": lbl,
            "used": is_used,
            "blocked": is_blocked
        })
    
    items_len = len(el.get("items", [])) if isinstance(el.get("items"), list) else 0
    if mapped_tname == "image_group" and isinstance(el.get("images"), list):
        items_len = len(el.get("images") or [])
    content_str = safe_text(el.get("content") or el.get("text") or "")
    is_list = 1 if mapped_tname == "li" else 0
    is_table = 1 if mapped_tname == "table" else 0
    table_lines = [ln.strip() for ln in content_str.split("\n") if ln.strip() and "|" in ln] if is_table else []
    table_rows = len(table_lines)
    table_cols = len([c for c in table_lines[0].strip().strip('|').split('|')]) if table_lines else 0
    is_code = 1 if mapped_tname == "code" else 0
    code_lines = len([ln for ln in content_str.split("\n") if ln.strip()]) if is_code else 0
    is_chart = 1 if mapped_tname in {"chart", "topology"} else 0
    is_link = 1 if mapped_tname == "link" else 0
    is_image = 1 if mapped_tname in {"image", "image_group"} else 0
    struct_vec = [is_list, items_len, is_table, table_rows, table_cols, is_code, code_lines, is_chart, is_link, is_image]
    hist = [0] * len(TYPE_LIST)
    for i in range(max(0, index)):
        et = (elements[i].get("type") or "unknown").lower()
        if et in {"ul", "ol"}:
            et = "li"
        eid = TYPE_ID_MAP.get(et, TYPE_ID_MAP["unknown"])
        hist[eid] += 1
    used_count = sum(1 for v in curr_usage if int(v) == 1)
    used_ratio = (float(used_count) / float(len(available_labels))) if len(available_labels) > 0 else 0.0
    ctx_num = [used_ratio, float(used_count), float(index), float(len(elements))]
    return {
        # 1. 占比与基础统计
        "char_share": len_share,
        "char_len_norm": normalize_clip(cl, caps["char_len"]),
        
        # 2. 类型 ID
        "type_id": tid,
        "type_name": mapped_tname,
        
        # 3. 语义向量
        "semantic_flags": semantic_flags,
        "semantic_vec": semantic_vec,
        
        # 4. Card 类型
        "card_type": card_type,
        
        # 5. 标签状态 (核心输出)
        "label_status": label_status,
        
        # 6. 辅助信息 (仅用于调试或旧接口兼容)
        "available_labels": available_labels,
        "raw_masks": {"usage": curr_usage, "action": curr_mask},
        
        # 兼容旧接口的辅助信息
        "used_labels_mask": curr_usage,
        "num_vec": [len_share, normalize_clip(cl, caps["char_len"])],
        "diagnostics": {"raw_text": txt},
        "num": [len_share, normalize_clip(cl, caps["char_len"])],
        "binary": semantic_vec,
        "struct": struct_vec,
        "ctx_num": ctx_num,
        "ctx_type": hist
    }

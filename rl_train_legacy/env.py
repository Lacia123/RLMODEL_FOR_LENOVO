import os
import numpy as np
import re
from urllib.parse import unquote

try:
    from .state_rl import build_element_state_rl, safe_text
    from .reward import RewardCalculator
    from .card_prior import rank_labels_from_priors, load_or_build_card_label_priors
    from .config import XML_DIR, PRIOR_DEBUG_TO_SCORES, PRIOR_DEBUG_TOPK
    from .constraints import (
        check_type_mismatch, get_light_blocked_labels, LABEL_REQUIRES_ETYPE, ETYPE_REQUIRES_LABEL,
    )
except ImportError:
    from state_rl import build_element_state_rl, safe_text
    from reward import RewardCalculator
    from card_prior import rank_labels_from_priors, load_or_build_card_label_priors
    from config import XML_DIR, PRIOR_DEBUG_TO_SCORES, PRIOR_DEBUG_TOPK
    from constraints import (
        check_type_mismatch, get_light_blocked_labels, LABEL_REQUIRES_ETYPE, ETYPE_REQUIRES_LABEL,
    )

# Slab 动作空间：旧卡精简保留 + heroCard + 全部新卡
# 旧卡保留：summaryCard / pairedImageTextCard / heroCard / textCard / [table:commonStyle] / commonStyleServiceListDesc
CARD_ACTION_LABELS = {
    "summaryCard": [
        "title", "text", "commit", "commitWide", "icon",
        "preview", "topImage", "backgroundImage", "command",
    ],
    "pairedImageTextCard": [
        "label", "title", "content",
        "primary_image", "primary_title", "primary_body",
        "secondary_image", "secondary_title", "secondary_body",
    ],
    "heroCard": [
        "cover_image", "badge", "title", "subtitle", "metrics",
        "command", "cta_primary", "cta_secondary",
    ],
    "textCard": ["text_title", "text_subtitle", "text_text", "cta"],
    "commonStyleServiceListDesc": ["icon", "title", "desc"],
    "[table:commonStyle]": ["title", "table"],
    # 展示型新卡（与 README_showcase_cards.md 对齐；条目用 Parent-child 槽位名）
    "showcaseCard": [
        "title", "subtitle", "text", "loading", "button", "preview", "caption",
        "imageTextItem-image", "imageTextItem-title", "imageTextItem-text",
        "commonListItem-icon", "commonListItem-title", "commonListItem-text",
        "doubleImageItem-image",
    ],
    "mistakesCard": [
        "title",
        "mistakesCardItem_normal_title", "mistakesCardItem_normal_text", "mistakesCardItem_normal_caption",
        "mistakesCardItem_warning_title", "mistakesCardItem_warning_text", "mistakesCardItem_warning_caption",
        "mistakesCardItem_error_title", "mistakesCardItem_error_text", "mistakesCardItem_error_caption",
    ],
    "targetStatCard": ["subtitle", "title", "text", "caption", "button"],
}

_MISTAKES_ITEM_LABELS = [
    f"mistakesCardItem_{sev}_{field}"
    for sev in ("normal", "warning", "error")
    for field in ("title", "text", "caption")
]

REPEATABLE_LABELS = {
    "summaryCard": ["command"],
    "heroCard": ["metrics", "command"],
    "textCard": ["text_text"],  # 长笔记多段正文
    "showcaseCard": [
        "imageTextItem-image", "imageTextItem-title", "imageTextItem-text",
        "commonListItem-icon", "commonListItem-title", "commonListItem-text",
        "doubleImageItem-image",
    ],
    "mistakesCard": list(_MISTAKES_ITEM_LABELS),
}

# 多条目卡片：双头动作 (new_item, label)
# showcase / mistakes 已用 Parent-child / mistakesCardItem_* 拍平槽位，无需二级头
MULTI_ITEM_CARDS = frozenset()

# 互斥槽位对：已用其一则屏蔽另一
# showcaseCard: preview 模式仅保留 title/caption/preview，与默认中间区互斥
_SHOWCASE_PREVIEW_MUTEX = [
    ("preview", name)
    for name in (
        "subtitle", "text", "loading", "button",
        "imageTextItem-image", "imageTextItem-title", "imageTextItem-text",
        "commonListItem-icon", "commonListItem-title", "commonListItem-text",
        "doubleImageItem-image",
    )
]
MUTEX_LABEL_PAIRS = {
    "summaryCard": [("commit", "commitWide"), ("topImage", "backgroundImage")],
    "showcaseCard": _SHOWCASE_PREVIEW_MUTEX,
}

# 多条目卡内全局单例（跨 item 不可重复）。
# commonStyle* 的 title/icon/desc 均为条目内槽位，无卡片级标题，故为空。
MULTI_ITEM_CARD_SINGLETONS = frozenset()

DEFAULT_CARD = "textCard"

# showcaseCard 条目容器：动作名为 Parent-child（如 commonListItem-icon）
# 渲染时由 train/test 按同 parent 连续子槽合并为嵌套 XML，代替 new_item 二级动作
SHOWCASE_ITEM_PARENTS = frozenset({
    "imageTextItem", "commonListItem", "doubleImageItem",
})

MISTAKES_ITEM_TYPES = frozenset({"normal", "warning", "error"})
MISTAKES_ITEM_FIELDS = frozenset({"title", "text", "caption"})
_MISTAKES_LABEL_RE = re.compile(
    r"^mistakesCardItem_(normal|warning|error)_(title|text|caption)$"
)


def split_nested_action_label(label: str):
    """解析 Parent-child 槽位；非嵌套则返回 (None, label)。"""
    raw = str(label or "").strip()
    if "-" not in raw:
        return None, raw
    parent, child = raw.split("-", 1)
    if parent in SHOWCASE_ITEM_PARENTS and child:
        return parent, child
    return None, raw


def split_mistakes_action_label(label: str):
    """解析 mistakesCardItem_{type}_{field}；不匹配则返回 None。"""
    raw = str(label or "").strip()
    m = _MISTAKES_LABEL_RE.match(raw)
    if not m:
        return None
    return m.group(1), m.group(2)


def mistakes_item_label(severity: str, field: str) -> str:
    """构造 mistakesCardItem_{type}_{field} 动作名。"""
    return f"mistakesCardItem_{severity}_{field}"


MAX_LABELS_DIM = max(len(v) for v in CARD_ACTION_LABELS.values())
CACHE_PATH = os.path.join(os.path.dirname(__file__), "temp", "card_label_priors_slab.json")
CARD_LABEL_PRIORS = load_or_build_card_label_priors(
    xml_dir=XML_DIR,
    supported_cards=set(CARD_ACTION_LABELS.keys()),
    cache_path=CACHE_PATH,
)


def is_multi_item_card(card_type: str) -> bool:
    return card_type in MULTI_ITEM_CARDS


_IMAGE_FILE_EXTENSIONS = (
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg", ".avif", ".heic",
)


def _href_points_to_image_asset(href: str) -> bool:
    """判断 href 是否明显指向图片资源，而非普通文档。"""
    raw = str(href or "").strip()
    if not raw:
        return False
    decoded = unquote(raw).lower()
    return any(ext in decoded for ext in _IMAGE_FILE_EXTENSIONS)


class CardEnv2:
    def __init__(self, card_type: str, block_text: str, elements: list):
        """初始化环境。

        参数：
        - card_type：卡片类型（决定标签集合与重复特例）
        - block_text：原始块文本（仅用于状态统计，不入模型）
        - elements：元素列表（解析自 Markdown）
        """
        self.card_type = card_type if card_type in CARD_ACTION_LABELS else DEFAULT_CARD
        self.block_text = safe_text(block_text)
        self.elements = elements
        self.header_count = sum(1 for e in elements if str(e.get('type', '')).startswith('h'))
        self.labels = CARD_ACTION_LABELS.get(self.card_type, CARD_ACTION_LABELS[DEFAULT_CARD])
        self.reward_calculator = RewardCalculator()
        self.reset()

    def reset(self):
        """重置轨迹与标签使用统计，返回首个观察。"""
        self.current_element_index = 0
        self.used_counts = {lbl: 0 for lbl in self.labels}
        self.items = []
        self.current_item_used = np.zeros(len(self.labels), dtype=np.float32)
        self._last_prior_debug = None
        return self._get_obs()

    # ------------------------------------------------------------------
    # Expected Labels
    # ------------------------------------------------------------------

    def _prior_fallback(self, element_type: str, text: str, max_labels: int = 2):
        ranked, feats = rank_labels_from_priors(
            card_type=self.card_type,
            element_type=element_type,
            text=text,
            priors=CARD_LABEL_PRIORS,
            max_labels=max(PRIOR_DEBUG_TOPK, max_labels),
        )
        return {lb for lb, _ in ranked[:max_labels]}

    def _set_prior_debug(self, element_type: str, text: str):
        if not PRIOR_DEBUG_TO_SCORES:
            self._last_prior_debug = None
            return
        ranked, feats = rank_labels_from_priors(
            card_type=self.card_type,
            element_type=element_type,
            text=text,
            priors=CARD_LABEL_PRIORS,
            max_labels=max(PRIOR_DEBUG_TOPK, 2),
        )
        self._last_prior_debug = {
            "features": feats,
            "top": [{"label": lb, "score": float(sc)} for lb, sc in ranked[:PRIOR_DEBUG_TOPK]],
        }

    def _peek_element(self, offset: int = 1):
        """相对当前下标取相邻元素；越界返回 None。"""
        idx = self.current_element_index + offset
        if 0 <= idx < len(self.elements):
            return self.elements[idx]
        return None

    def _peek_etype(self, offset: int = 1) -> str:
        el = self._peek_element(offset)
        return str((el or {}).get("type", "") or "").lower()

    def _showcase_visual_expected(self, t: str) -> set:
        """
        showcase 视觉槽：按 Parent-child 渲染格式归因（不依赖 image_group / new_item）。

        - doubleImageItem：连续两张 image → 同容器两个 image 子标签
        - imageTextItem：image 后接 title/text（或 film 作 title）
        - preview：单图左右预览
        """
        it_img = self.used_counts.get("imageTextItem-image", 0)
        di_img = self.used_counts.get("doubleImageItem-image", 0)
        if self.used_counts.get("preview", 0) > 0:
            return {"preview"}
        if t == "image_group":
            return {"doubleImageItem-image"}
        if di_img == 1:
            return {"doubleImageItem-image"}
        nxt = self._peek_etype(1)
        if t in {"image", "img"} and nxt in {"image", "img"}:
            return {"doubleImageItem-image"}
        if t in {"image", "img"} and nxt in {
            "film", "h3", "h4", "h5", "h6",
            "paragraph", "focus_paragraph", "short_p", "p", "math",
        }:
            return {"imageTextItem-image"}
        if di_img >= 2:
            return {"doubleImageItem-image", "imageTextItem-image"}
        if it_img == 0 and di_img == 0:
            return {"preview", "imageTextItem-image", "doubleImageItem-image"}
        return {"imageTextItem-image", "doubleImageItem-image"}

    def _showcase_film_title_expected(self) -> set:
        """文档 film → 条目标题；按前驱对齐 commonListItem / imageTextItem。"""
        prev_t = self._peek_etype(-1)
        if prev_t == "icon" or (
            self.used_counts.get("commonListItem-icon", 0)
            > self.used_counts.get("imageTextItem-image", 0)
        ):
            # Related files 三元组：icon → film(title) → meta(text)
            return {"commonListItem-title"}
        if prev_t in {"image", "img"} or self.used_counts.get("imageTextItem-image", 0) > 0:
            return {"imageTextItem-title"}
        return {"imageTextItem-title", "commonListItem-title"}

    def _showcase_common_list_row_role(self, t: str, is_film: bool) -> str | None:
        """
        识别 Related-files 式 commonListItem 三元组位置。

        期望渲染：
          <commonListItem>
            <icon>📁</icon>
            <layout:column>
              <title href="...">Course files</title>
              <text>12MB Shared folder</text>
            </layout:column>
          </commonListItem>

        对应元素序列：icon → film → paragraph。
        """
        prev = self._peek_etype(-1)
        prev2 = self._peek_etype(-2)
        nxt = self._peek_etype(1)
        linkish = {"film", "link", "a", "button"}
        paraish = {
            "paragraph", "focus_paragraph", "long_p", "short_p", "p", "quote",
        }

        if t == "icon" and (nxt in linkish or nxt in paraish or nxt.startswith("h")):
            return "list_icon"

        if is_film and prev == "icon":
            return "list_title"

        if t in paraish and prev == "film" and prev2 == "icon":
            return "list_text"

        # film 已标成 title、尚缺 text：后续 meta 行收紧为 list text
        if t in paraish and prev == "film":
            icons = int(self.used_counts.get("commonListItem-icon", 0) or 0)
            titles = int(self.used_counts.get("commonListItem-title", 0) or 0)
            texts = int(self.used_counts.get("commonListItem-text", 0) or 0)
            if icons > texts and titles > texts:
                return "list_text"

        return None

    def _expected_labels(self, el):
        """元素到期望标签集合的先验映射，用于奖励塑形。"""
        t = str(el.get('type', '')).lower()
        txt = el.get('text') or el.get('content') or el.get('label') or ''
        href = str(el.get('href') or '').strip()
        para_like = {'paragraph', 'focus_paragraph', 'long_p', 'short_p', 'p', 'li'}
        heading_like = {'h1', 'h2', 'h3', 'h4', 'h5', 'h6'}
        heading_major = {'h1', 'h2', 'h3'}
        heading_minor = {'h4', 'h5', 'h6'}
        interactive = {'button', 'link', 'a'}
        visual = {'image', 'img', 'image_group'}
        # film：钉钉文档入口，优先当动作；无动作槽时再当视觉
        txt_s = str(txt or "").strip()
        compact = re.sub(r"\s+", "", txt_s)

        has_time_like = bool(re.search(
            r"\d{4}[-年/.]\d{1,2}|\d{1,2}:\d{2}|刚刚|分钟前|今天|昨日|本周|本月|一小时前|"
            r"(?:an?\s+)?(?:hour|minute|day|week)s?\s+ago|created\s+on|"
            r"classroom\s+audio|captures?\s+this|notes?\s+from|shared\s+folder",
            txt_s,
            re.I,
        ))
        has_price_like = bool(re.search(r"[¥￥$€£]|元|万|亿|价格|均价|票价|\d+\s*MB", txt_s))
        has_rating_like = bool(re.search(r"⭐|★|☆|评[价分]|\d\.\d\s*/\s*\d", txt_s))
        is_short_phrase = 0 < len(compact) <= 14
        is_emoji_line = (t == 'icon')
        is_film = (t == 'film')
        film_is_visual = is_film and _href_points_to_image_asset(href)

        self._set_prior_debug(t, txt_s)
        ct = self.card_type

        # ── summaryCard ──
        if ct == 'summaryCard':
            if is_film and not film_is_visual:
                if self.used_counts.get('title', 0) == 0:
                    return {'title'}
                if self.used_counts.get('commit', 0) == 0 and self.used_counts.get('commitWide', 0) == 0:
                    return {'commit', 'commitWide'}
                return {'text'}
            if is_film or t in interactive:
                if self.used_counts.get('commit', 0) == 0 and self.used_counts.get('commitWide', 0) == 0:
                    return {'commit', 'commitWide'}
                return {'commitWide'} if self.used_counts.get('commit', 0) > 0 else {'commit'}
            if t in visual:
                if self.used_counts.get('topImage', 0) == 0:
                    return {'topImage', 'preview', 'backgroundImage'}
                return {'preview', 'backgroundImage'}
            if is_emoji_line:
                return {'icon'}
            if t == 'code':
                return {'command'}
            if t in heading_major or (t.startswith('h') and self.header_count == 1):
                return {'title'}
            if t in heading_minor:
                return {'title', 'text'}
            if t in para_like:
                if is_short_phrase and not has_time_like:
                    return {'commit', 'title'}
                return {'text'}
            return self._prior_fallback(t, txt_s)

        # ── pairedImageTextCard ──
        if ct == 'pairedImageTextCard':
            if t in visual or is_film:
                if self.used_counts.get('primary_image', 0) == 0:
                    return {'primary_image'}
                return {'secondary_image'}
            if t in heading_major or (t.startswith('h') and self.header_count == 1):
                if self.used_counts.get('title', 0) == 0:
                    return {'title'}
                if self.used_counts.get('primary_title', 0) == 0:
                    return {'primary_title'}
                return {'secondary_title'}
            if t in heading_minor:
                return {'primary_title', 'secondary_title', 'label'}
            if (
                is_short_phrase and t in para_like
                and self.used_counts.get('title', 0) == 0
                and self.used_counts.get('content', 0) == 0
            ):
                return {'label'}
            if t in para_like | {'quote'}:
                if self.used_counts.get('content', 0) == 0:
                    return {'content'}
                if self.used_counts.get('primary_body', 0) == 0:
                    return {'primary_body'}
                return {'secondary_body'}
            return self._prior_fallback(t, txt_s)

        # ── heroCard ──
        if ct == 'heroCard':
            if t in visual:
                return {'cover_image'}
            if is_emoji_line:
                return {'badge', 'metrics'}
            if t == 'code':
                return {'command'}
            if is_film or t in interactive:
                return {'cta_primary', 'cta_secondary'}
            if t in heading_major or (t.startswith('h') and self.header_count == 1):
                return {'title'}
            if t in heading_minor:
                return {'subtitle'}
            if isinstance(txt, str):
                if re.search(r'#[A-Za-z0-9_\u4e00-\u9fa5]+', txt) or re.search(r'ID[:：]', txt):
                    return {'badge'}
                if has_time_like or has_price_like or has_rating_like or is_short_phrase:
                    return {'metrics', 'badge'}
            if t in para_like:
                return {'subtitle', 'metrics'}
            return self._prior_fallback(t, txt_s)

        # ── textCard ──
        if ct == 'textCard':
            if t in interactive:
                return {'cta'}
            if t in heading_major or (t.startswith('h') and self.header_count == 1):
                return {'text_title'}
            if t in heading_minor:
                return {'text_subtitle'}
            if t in para_like | {'quote'}:
                if is_short_phrase and self.used_counts.get('text_subtitle', 0) == 0:
                    return {'text_subtitle', 'text_text'}
                return {'text_text'}
            return self._prior_fallback(t, txt_s)

        # ── commonStyleServiceListDesc ──
        if ct == 'commonStyleServiceListDesc':
            if is_emoji_line or t in visual:
                return {'icon'}
            if t in heading_like:
                return {'title'}
            if has_time_like or is_short_phrase or has_price_like:
                return {'desc'}
            return {'desc', 'title'}

        # ── [table:commonStyle] ──
        if ct == '[table:commonStyle]':
            if t == 'table':
                return {'table'}
            if t in heading_like:
                return {'title'}
            return {'title', 'table'}

        # ── showcaseCard（Parent-child 槽位；按渲染格式归因，跳过 new_item 二级头） ──
        if ct == 'showcaseCard':
            preview_used = self.used_counts.get('preview', 0) > 0
            if preview_used:
                if t in visual or film_is_visual:
                    return {'preview'}
                if t in heading_like or (is_short_phrase and self.used_counts.get('title', 0) == 0):
                    return {'title'}
                return {'caption', 'title'}

            # Related files：icon → film(title) → meta(text) 三元组优先于泛化规则
            list_role = self._showcase_common_list_row_role(t, is_film and not film_is_visual)
            if list_role == 'list_icon':
                return {'commonListItem-icon'}
            if list_role == 'list_title':
                return {'commonListItem-title'}
            if list_role == 'list_text':
                return {'commonListItem-text'}

            if t in visual or film_is_visual:
                return self._showcase_visual_expected(t)
            # 文档型 film（ding: 等）→ 条目标题带 href；真 button 才进 button
            if is_film and not film_is_visual:
                return self._showcase_film_title_expected()
            if t in interactive:
                return {'button'}
            if is_emoji_line:
                return {'commonListItem-icon'}
            if t == 'math':
                # Handwriting：公式落到 imageTextItem-text
                return {'imageTextItem-text', 'text'}
            if t in heading_major or (t.startswith('h') and self.header_count == 1):
                return {'title'}
            if t in heading_minor:
                if self.used_counts.get('title', 0) == 0:
                    return {'title', 'subtitle'}
                return {'imageTextItem-title', 'commonListItem-title', 'subtitle'}
            if t in para_like | {'quote', 'ul', 'ol'}:
                # 列表拆项后的 li：CONTENTS 等 → 条目标题
                if t == 'li':
                    return {'commonListItem-title', 'imageTextItem-title', 'caption'}
                # 底部数量说明（如 "4 Images" / "4 Related Files" / "12 cards generated"）
                if re.search(
                    r'\d+\s*(?:\S+\s+){0,3}(?:images?|files?|items?|cards?|张|个|条|卡)',
                    txt_s,
                    re.I,
                ):
                    # expect：caption；个别模板用 subtitle 承载数量
                    return {'caption', 'subtitle'}
                # HTML <button> 或行动号召 → button（Transcription）
                if re.search(r'<\s*button\b|^\s*[✦✨].{0,40}$|view\s+ai\s+summary', txt_s, re.I):
                    return {'button'}
                # 公式/集合符号行 → imageTextItem-text（Handwriting）
                if re.search(r'[∪∩¬⊆⊂∀∃∑∫√]|\\[a-zA-Z]+|\$\$', txt_s):
                    return {'imageTextItem-text', 'text'}
                # 文件元信息行（大小/发送者/创建时间）→ item text
                if has_price_like or has_time_like:
                    if self.used_counts.get('commonListItem-title', 0) > self.used_counts.get(
                        'imageTextItem-title', 0
                    ):
                        return {'commonListItem-text'}
                    if self.used_counts.get('imageTextItem-image', 0) > 0:
                        return {'imageTextItem-text'}
                    return {'commonListItem-text', 'imageTextItem-text'}
                # 图文条已出现后的短标题 → item title（非 subtitle）
                it_img = self.used_counts.get('imageTextItem-image', 0)
                it_title = self.used_counts.get('imageTextItem-title', 0)
                if it_img > it_title and 0 < len(compact) <= 48 and not re.search(r'[.!?。！？]$', txt_s):
                    return {'imageTextItem-title'}
                if is_short_phrase and it_img > 0:
                    return {'imageTextItem-title', 'caption'}
                if is_short_phrase and self.used_counts.get('subtitle', 0) == 0 and self.used_counts.get('title', 0) > 0:
                    return {'subtitle', 'caption'}
                if self.used_counts.get('text', 0) == 0 and len(compact) >= 20:
                    return {'text', 'imageTextItem-text', 'commonListItem-text'}
                if re.search(r'加载|loading|生成中|请稍候', txt_s, re.I):
                    return {'loading', 'text'}
                prev_t = self._peek_etype(-1)
                if prev_t == 'icon':
                    return {'commonListItem-title'}
                if self.used_counts.get('commonListItem-title', 0) > self.used_counts.get(
                    'commonListItem-text', 0
                ):
                    return {'commonListItem-text'}
                return {
                    'imageTextItem-text', 'commonListItem-text',
                    'imageTextItem-title', 'commonListItem-title',
                    'text', 'caption',
                }
            return self._prior_fallback(t, txt_s)

        # ── mistakesCard（参考 mistakesCard_psuip：顶层 title 可选；条目 type+title/text/caption） ──
        if ct == 'mistakesCard':
            if re.search(r'error|严重|高危|错得|致命', txt_s, re.I):
                sev = 'error'
            elif re.search(r'warning|警告|注意|薄弱|weak', txt_s, re.I):
                sev = 'warning'
            else:
                sev = 'normal'

            def _mk(*fields):
                out = {mistakes_item_label(sev, f) for f in fields}
                if sev != 'normal':
                    out |= {mistakes_item_label('normal', f) for f in fields}
                return out

            if t in heading_major or (t.startswith('h') and self.header_count == 1):
                if self.used_counts.get('title', 0) == 0:
                    return {'title'}
                return _mk('title')
            if t in heading_minor:
                return _mk('title')
            if t in para_like | {'quote', 'ul', 'ol', 'math'}:
                if re.search(r'\d+\s*mistakes?|错误|错题|薄弱', txt_s, re.I):
                    return _mk('caption')
                if re.search(r'mastery|掌握|\d{1,3}(?:\.\d+)?\s*%', txt_s, re.I):
                    return _mk('text')
                if is_short_phrase and self.used_counts.get('title', 0) > 0:
                    return _mk('title', 'caption')
                return _mk('text', 'title')
            return self._prior_fallback(t, txt_s)

        # ── targetStatCard（单一目标 + 关键数字；text=数字非段落） ──
        if ct == 'targetStatCard':
            is_stat_number = bool(
                re.fullmatch(r'\d{1,6}(?:\.\d+)?%?', compact)
                or (t == 'math' and len(compact) <= 12)
            )
            if is_film or t in interactive:
                return {'button'}
            if is_stat_number:
                return {'text'}
            if t in heading_major or (t.startswith('h') and self.header_count == 1):
                return {'title'}
            if t in heading_minor:
                return {'subtitle', 'title'}
            if t in para_like | {'quote'}:
                if is_short_phrase and compact.isupper():
                    if self.used_counts.get('subtitle', 0) == 0:
                        return {'subtitle', 'caption'}
                    return {'caption'}
                if is_short_phrase and self.used_counts.get('text', 0) > 0:
                    return {'caption'}
                if is_short_phrase and self.used_counts.get('title', 0) == 0:
                    return {'title', 'subtitle'}
                return {'title', 'caption'}
            return self._prior_fallback(t, txt_s)

        prior_labels = self._prior_fallback(t, txt_s)
        if prior_labels:
            return prior_labels
        return set()

    # ------------------------------------------------------------------
    # 观察与掩码
    # ------------------------------------------------------------------

    def _used_mask_padded(self):
        """返回固定维度的标签使用掩码。"""
        mask = np.zeros(MAX_LABELS_DIM, dtype=np.float32)
        if is_multi_item_card(self.card_type):
            mask[:len(self.labels)] = self.current_item_used
        else:
            mask[:len(self.labels)] = np.array([
                1.0 if self.used_counts[lbl] > 0 else 0.0 for lbl in self.labels
            ], dtype=np.float32)
        return mask

    def _get_obs(self):
        """构造当前元素的观察状态字典。"""
        el_idx = self.current_element_index
        if el_idx >= len(self.elements):
            return None
        mask = self._used_mask_padded()
        return build_element_state_rl(
            block_text=self.block_text,
            elements=self.elements,
            index=el_idx,
            card_type=self.card_type,
            available_labels=self.labels,
            used_labels_mask=mask,
            action_mask=self.action_mask()
        )

    def _apply_mutex_mask(self, illegal: np.ndarray) -> None:
        for a, b in MUTEX_LABEL_PAIRS.get(self.card_type, []):
            if a in self.labels and b in self.labels:
                ia, ib = self.labels.index(a), self.labels.index(b)
                if self.used_counts.get(a, 0) > 0:
                    illegal[ib] = 1.0
                if self.used_counts.get(b, 0) > 0:
                    illegal[ia] = 1.0

    def _apply_showcase_structure_mask(self, illegal: np.ndarray) -> None:
        """
        Related-files 三元组进行中：强制同 parent，禁止 meta 飘到 imageTextItem。

        期望：
          <commonListItem><icon/>...<title/>...<text/>Classroom audio</text></commonListItem>
        禁止：
          <commonListItem>...<title/></commonListItem><imageTextItem><text/>...</text></imageTextItem>
        """
        if self.card_type != "showcaseCard":
            return
        if not (0 <= self.current_element_index < len(self.elements)):
            return
        el = self.elements[self.current_element_index]
        t = str(el.get("type", "") or "").lower()
        href = str(el.get("href") or "").strip()
        is_film = t == "film"
        film_is_visual = is_film and _href_points_to_image_asset(href)
        role = self._showcase_common_list_row_role(t, is_film and not film_is_visual)
        allow = None
        if role == "list_icon":
            allow = {"commonListItem-icon"}
        elif role == "list_title":
            allow = {"commonListItem-title"}
        elif role == "list_text":
            allow = {"commonListItem-text"}
        if not allow:
            return
        for i, lbl in enumerate(self.labels):
            if lbl not in allow:
                illegal[i] = 1.0

    def action_mask(self):
        """返回动作屏蔽掩码：1 表示不可选。"""
        illegal = np.zeros(len(self.labels), dtype=np.float32)

        if is_multi_item_card(self.card_type):
            illegal = self.current_item_used.copy()
            for i, lbl in enumerate(self.labels):
                if lbl in MULTI_ITEM_CARD_SINGLETONS and self.used_counts[lbl] > 0:
                    illegal[i] = 1.0
        else:
            repeatable = set(REPEATABLE_LABELS.get(self.card_type, []))
            for i, lbl in enumerate(self.labels):
                if lbl not in repeatable and self.used_counts[lbl] > 0:
                    illegal[i] = 1.0

        self._apply_mutex_mask(illegal)

        if 0 <= self.current_element_index < len(self.elements):
            current_type = str(self.elements[self.current_element_index].get('type', '')).lower()

            for i, lbl in enumerate(self.labels):
                if illegal[i] > 0.5:
                    continue
                if lbl in LABEL_REQUIRES_ETYPE and current_type not in LABEL_REQUIRES_ETYPE[lbl]:
                    illegal[i] = 1.0
                    continue
                if current_type in ETYPE_REQUIRES_LABEL and lbl not in ETYPE_REQUIRES_LABEL[current_type]:
                    illegal[i] = 1.0

            light_block = get_light_blocked_labels(current_type)
            if light_block:
                for i, lbl in enumerate(self.labels):
                    if illegal[i] > 0.5:
                        continue
                    if lbl in light_block:
                        illegal[i] = 1.0

        self._apply_showcase_structure_mask(illegal)
        return illegal

    # ------------------------------------------------------------------
    # multi-item new_item 判定
    # ------------------------------------------------------------------

    def _should_start_new_item(self, current_el, prev_el):
        """综合判定当前元素是否期望开启新 item。"""
        t = current_el.get('type', '').lower()

        if t in {'ul', 'ol', 'li'}:
            return True

        if t in {'image', 'img', 'film', 'image_group'}:
            if prev_el is None:
                return True
            prev_t = prev_el.get('type', '').lower()
            if prev_t not in {'h1', 'h2', 'h3'}:
                return True

        if t == 'icon':
            if prev_el is None:
                return True
            prev_t = prev_el.get('type', '').lower()
            if prev_t not in {'h1', 'h2', 'h3', 'image', 'img', 'film', 'image_group'}:
                return True

        if t.startswith('h') and len(t) == 2 and t[1].isdigit() and int(t[1]) >= 1:
            if prev_el is not None:
                return True
            return False

        if t == 'focus_paragraph':
            if prev_el is not None:
                prev_t = prev_el.get('type', '').lower()
                if prev_t not in {'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'icon'}:
                    return True

        return False

    def _check_mutex_violation(self, chosen_label: str) -> bool:
        for a, b in MUTEX_LABEL_PAIRS.get(self.card_type, []):
            if chosen_label == a and self.used_counts.get(b, 0) > 0:
                return True
            if chosen_label == b and self.used_counts.get(a, 0) > 0:
                return True
        return False

    # ------------------------------------------------------------------
    # Step
    # ------------------------------------------------------------------

    def step(self, action):
        """执行一步动作，返回 (obs, reward, done, info)。"""
        done = False
        info = {
            "element_index": self.current_element_index,
            "is_illegal_repeat": False,
            "is_type_mismatch": False,
            "is_mutex_violation": False,
            "mismatch_etype": "",
        }

        current_el = self.elements[self.current_element_index]
        current_type = current_el.get('type', '')

        if is_multi_item_card(self.card_type):
            start_new_item, label_idx = action
            chosen_label = self.labels[label_idx]
        else:
            start_new_item = None
            label_idx = action[-1] if isinstance(action, (list, tuple)) and len(action) >= 1 else action
            chosen_label = self.labels[int(label_idx)]

        if check_type_mismatch(chosen_label, current_type):
            info["is_type_mismatch"] = True
            info["mismatch_etype"] = current_type.lower()

        is_illegal_action = info["is_type_mismatch"]
        new_item_match = None

        if not is_illegal_action and self._check_mutex_violation(chosen_label):
            info["is_mutex_violation"] = True
            is_illegal_action = True

        if not is_illegal_action:
            if is_multi_item_card(self.card_type):
                prev_el = self.elements[self.current_element_index - 1] if self.current_element_index > 0 else None
                ni_pref = 1 if self._should_start_new_item(current_el, prev_el) else 0
                new_item_match = (start_new_item == ni_pref)

                if not self.items or start_new_item == 1:
                    self.items.append({})
                    self.current_item_used = np.zeros(len(self.labels), dtype=np.float32)

                if self.current_item_used[label_idx] == 1:
                    is_card_singleton = chosen_label in MULTI_ITEM_CARD_SINGLETONS
                    is_globally_used = self.used_counts[chosen_label] > 0

                    if is_card_singleton and is_globally_used:
                        info["is_illegal_repeat"] = True
                    elif start_new_item == 0:
                        info["is_illegal_repeat"] = True
                    else:
                        self.items[-1][chosen_label] = 1
                        self.current_item_used[label_idx] = 1.0
                        self.used_counts[chosen_label] += 1
                else:
                    is_card_singleton = chosen_label in MULTI_ITEM_CARD_SINGLETONS
                    is_globally_used = self.used_counts[chosen_label] > 0

                    if is_card_singleton and is_globally_used:
                        info["is_illegal_repeat"] = True
                    else:
                        if len(self.items) > 0:
                            self.items[-1][chosen_label] = 1
                        self.current_item_used[label_idx] = 1.0
                        self.used_counts[chosen_label] += 1
            else:
                repeatable = set(REPEATABLE_LABELS.get(self.card_type, []))
                if chosen_label not in repeatable and self.used_counts[chosen_label] > 0:
                    info["is_illegal_repeat"] = True
                else:
                    self.used_counts[chosen_label] += 1

        self._last_prior_debug = None
        exp = self._expected_labels(current_el)
        if self._last_prior_debug:
            info["prior_debug"] = self._last_prior_debug
        reward = self.reward_calculator.compute_reward(
            self.card_type,
            current_el,
            chosen_label,
            info,
            exp,
            new_item_match
        )

        info["episode_reward_addon"] = 0.0
        if is_multi_item_card(self.card_type) and new_item_match is not None:
            info["new_item_aligned"] = bool(new_item_match)

        self.current_element_index += 1
        if self.current_element_index >= len(self.elements):
            done = True
            episode_reward = self.reward_calculator.compute_episode_reward(
                self.card_type, self.used_counts
            )
            reward += episode_reward
            info["episode_reward_addon"] = float(episode_reward)

        return self._get_obs(), reward, done, info

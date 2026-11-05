"""
Env2 奖励计算器 —— Slab 新组件版

设计原则：
- Phase 0: 强约束直接返回（分级惩罚）
- Phase 1: 语义对齐（expected_labels 匹配）
- Phase 2: 卡片-元素-标签 适配分（REWARD_TABLE）
- Phase 3: 结构分（MULTI_ITEM_CARDS new_item）
- Phase 4: Episode 级奖励（done 时追加）

样例对齐（data/expect）：
- new_card.md / new_card_psuip.md：文档 film→条目标题(href)；真 button→button；
  双图 / icon 列表 / caption / Handwriting math
- mistakesCard_psuip.md：可选顶层 title；mistakesCardItem_{sev}_*；
  targetStatCard 大写 subtitle + 大数字 text
"""
from urllib.parse import unquote

try:
    from .config import (
        HARD_PENALTIES, SEMANTIC_MATCH_REWARD, SEMANTIC_MISS_PENALTY,
        NEW_ITEM_MATCH_REWARD, NEW_ITEM_MISS_PENALTY,
        MISSING_REQUIRED_LABEL_PENALTY, BONUS_LABEL_REWARD,
        ENABLE_EPISODE_REWARD, REQUIRED_LABELS, BONUS_LABELS,
    )
except ImportError:
    from config import (
        HARD_PENALTIES, SEMANTIC_MATCH_REWARD, SEMANTIC_MISS_PENALTY,
        NEW_ITEM_MATCH_REWARD, NEW_ITEM_MISS_PENALTY,
        MISSING_REQUIRED_LABEL_PENALTY, BONUS_LABEL_REWARD,
        ENABLE_EPISODE_REWARD, REQUIRED_LABELS, BONUS_LABELS,
    )

# 与 env.MULTI_ITEM_CARDS 保持一致（避免循环导入）
MULTI_ITEM_CARDS = frozenset()

_IMAGE_FILE_EXTENSIONS = (
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg", ".avif", ".heic",
)

_ETYPE_CLASS_MAP = {
    'image': 'visual', 'img': 'visual', 'image_group': 'visual',
    # film 默认按文档入口（interactive）；图片资源 film 在 compute 时改 visual
    'film': 'interactive',
    'table': 'structural_table',
    'chart': 'structural_chart', 'chart_mini': 'structural_chart',
    'topology': 'structural_chart',
    'code': 'structural_code',
    'h1': 'heading_major', 'h2': 'heading_major', 'h3': 'heading_major',
    'h4': 'heading_minor', 'h5': 'heading_minor', 'h6': 'heading_minor',
    'paragraph': 'text_body', 'focus_paragraph': 'text_body',
    'long_p': 'text_body', 'short_p': 'text_body', 'p': 'text_body',
    'quote': 'text_quote',
    'link': 'interactive', 'button': 'interactive', 'a': 'interactive',
    'ul': 'list_item', 'ol': 'list_item', 'li': 'list_item',
    'math': 'math_num',
    'icon': 'icon_like',
}


def _href_points_to_image_asset(href: str) -> bool:
    raw = str(href or "").strip()
    if not raw:
        return False
    decoded = unquote(raw).lower()
    return any(ext in decoded for ext in _IMAGE_FILE_EXTENSIONS)


def _etype_class(etype: str, element=None) -> str:
    et = (etype or '').lower()
    base = _ETYPE_CLASS_MAP.get(et, 'text_body')
    if et == 'film' and element is not None:
        href = str(element.get('href') or '').strip()
        if _href_points_to_image_asset(href):
            return 'visual'
        return 'interactive'
    return base


def _build_reward_table():
    """构建 (card_type, etype_class, chosen_label) → reward 查找表。"""
    t = {}

    def add(card, eclass, label, val):
        t[(card, eclass, label)] = val

    def add_multi(cards, eclass, label, val):
        for c in cards:
            t[(c, eclass, label)] = val

    ALL = [
        'summaryCard', 'pairedImageTextCard', 'heroCard', 'textCard',
        'commonStyleServiceListDesc', '[table:commonStyle]',
        'showcaseCard', 'mistakesCard', 'targetStatCard',
    ]

    # ── visual ──
    add('summaryCard', 'visual', 'topImage', 4.0)
    add('summaryCard', 'visual', 'preview', 3.5)
    add('summaryCard', 'visual', 'backgroundImage', 3.5)
    add('heroCard', 'visual', 'cover_image', 5.0)
    add('pairedImageTextCard', 'visual', 'primary_image', 4.0)
    add('pairedImageTextCard', 'visual', 'secondary_image', 4.0)
    add('showcaseCard', 'visual', 'preview', 3.5)
    add('showcaseCard', 'visual', 'imageTextItem-image', 3.5)
    add('showcaseCard', 'visual', 'doubleImageItem-image', 4.0)  # Smart Camera / Knowledge
    add('commonStyleServiceListDesc', 'visual', 'icon', 2.0)

    # ── structural ──
    add('[table:commonStyle]', 'structural_table', 'table', 5.0)
    add_multi(ALL, 'structural_table', 'table', 3.0)
    add_multi(('summaryCard', 'heroCard'), 'structural_code', 'command', 5.0)

    # ── heading_major ──
    add('summaryCard', 'heading_major', 'title', 3.0)
    add('pairedImageTextCard', 'heading_major', 'title', 3.0)
    add('pairedImageTextCard', 'heading_major', 'primary_title', 2.0)
    add('pairedImageTextCard', 'heading_major', 'secondary_title', 2.0)
    add('heroCard', 'heading_major', 'title', 3.0)
    add('heroCard', 'heading_major', 'subtitle', 0.5)
    add('textCard', 'heading_major', 'text_title', 3.5)
    add('commonStyleServiceListDesc', 'heading_major', 'title', 3.0)
    add('[table:commonStyle]', 'heading_major', 'title', 2.5)
    add('showcaseCard', 'heading_major', 'title', 3.0)
    add('showcaseCard', 'heading_major', 'imageTextItem-title', 2.0)
    add('showcaseCard', 'heading_major', 'commonListItem-title', 2.0)
    add('mistakesCard', 'heading_major', 'title', 3.0)
    for sev in ('normal', 'warning', 'error'):
        add('mistakesCard', 'heading_major', f'mistakesCardItem_{sev}_title', 2.5)
    add('targetStatCard', 'heading_major', 'title', 3.5)
    add('targetStatCard', 'heading_major', 'subtitle', 1.5)

    # ── heading_minor ──
    add('summaryCard', 'heading_minor', 'title', 2.0)
    add('summaryCard', 'heading_minor', 'text', 1.0)
    add('heroCard', 'heading_minor', 'subtitle', 2.5)
    add('textCard', 'heading_minor', 'text_subtitle', 2.5)
    add('pairedImageTextCard', 'heading_minor', 'primary_title', 2.0)
    add('pairedImageTextCard', 'heading_minor', 'secondary_title', 2.0)
    add('commonStyleServiceListDesc', 'heading_minor', 'title', 2.0)
    add('showcaseCard', 'heading_minor', 'subtitle', 2.5)
    add('showcaseCard', 'heading_minor', 'imageTextItem-title', 2.0)
    add('showcaseCard', 'heading_minor', 'commonListItem-title', 2.0)
    for sev in ('normal', 'warning', 'error'):
        add('mistakesCard', 'heading_minor', f'mistakesCardItem_{sev}_title', 2.5)
    add('targetStatCard', 'heading_minor', 'subtitle', 2.5)
    add('targetStatCard', 'heading_minor', 'title', 2.0)

    # ── text_body ──
    add('summaryCard', 'text_body', 'text', 2.5)
    add('summaryCard', 'text_body', 'title', -1.0)
    add('pairedImageTextCard', 'text_body', 'content', 2.5)
    add('pairedImageTextCard', 'text_body', 'primary_body', 2.0)
    add('pairedImageTextCard', 'text_body', 'secondary_body', 2.0)
    add('pairedImageTextCard', 'text_body', 'label', 1.0)
    add('heroCard', 'text_body', 'subtitle', 2.0)
    add('heroCard', 'text_body', 'metrics', 1.5)
    add('heroCard', 'text_body', 'badge', 0.5)
    add('textCard', 'text_body', 'text_text', 2.5)
    add('textCard', 'text_body', 'text_subtitle', 1.5)
    add('commonStyleServiceListDesc', 'text_body', 'desc', 2.5)
    add('showcaseCard', 'text_body', 'text', 2.5)  # Transcription 长文
    add('showcaseCard', 'text_body', 'imageTextItem-text', 1.0)  # 有图条目；无图 list 行勿抢
    add('showcaseCard', 'text_body', 'commonListItem-text', 3.5)  # 文件元信息
    add('showcaseCard', 'text_body', 'caption', 3.0)  # "4 Related Files" 等
    add('showcaseCard', 'text_body', 'subtitle', 1.5)
    add('showcaseCard', 'text_body', 'loading', 2.0)  # Transcription 骨架
    add('showcaseCard', 'text_body', 'imageTextItem-title', 1.5)  # 无 href 短标题
    add('showcaseCard', 'text_body', 'commonListItem-title', 1.0)
    for sev in ('normal', 'warning', 'error'):
        add('mistakesCard', 'text_body', f'mistakesCardItem_{sev}_text', 2.5)
        add('mistakesCard', 'text_body', f'mistakesCardItem_{sev}_caption', 2.5)
        add('mistakesCard', 'text_body', f'mistakesCardItem_{sev}_title', 1.5)
    add('targetStatCard', 'text_body', 'text', 3.5)  # 大数字
    add('targetStatCard', 'text_body', 'caption', 2.5)
    add('targetStatCard', 'text_body', 'subtitle', 2.5)
    add('targetStatCard', 'text_body', 'title', 2.0)

    # ── text_quote ──
    add('summaryCard', 'text_quote', 'text', 2.0)
    add('textCard', 'text_quote', 'text_text', 2.0)
    add('showcaseCard', 'text_quote', 'text', 2.0)

    # ── interactive ──
    # 文档 film → 条目标题（带 href）；误入图片槽惩罚；真 button 仍高分
    add('summaryCard', 'interactive', 'commit', 4.0)
    add('summaryCard', 'interactive', 'commitWide', 4.0)
    add('summaryCard', 'interactive', 'title', 2.5)  # film 可作标题入口
    add('heroCard', 'interactive', 'cta_primary', 4.0)
    add('heroCard', 'interactive', 'cta_secondary', 3.5)
    add('textCard', 'interactive', 'cta', 4.0)
    add('showcaseCard', 'interactive', 'button', 4.0)
    add('showcaseCard', 'interactive', 'imageTextItem-title', 3.5)
    add('showcaseCard', 'interactive', 'commonListItem-title', 4.5)  # Related files: icon→film
    add('showcaseCard', 'interactive', 'imageTextItem-image', -2.0)
    add('showcaseCard', 'interactive', 'doubleImageItem-image', -2.0)
    add('showcaseCard', 'interactive', 'preview', -1.5)
    add('targetStatCard', 'interactive', 'button', 4.0)
    for card, bad in (
        ('summaryCard', 'title'), ('heroCard', 'title'), ('textCard', 'text_title'),
        ('showcaseCard', 'title'), ('targetStatCard', 'title'),
    ):
        # showcaseCard 顶层 title 不是 film 目标；保留对误把 CTA 当标题的惩罚
        if not (card == 'summaryCard' and bad == 'title'):
            add(card, 'interactive', bad, -2.0)

    # ── list_item ──
    add('heroCard', 'list_item', 'metrics', 1.5)
    add('commonStyleServiceListDesc', 'list_item', 'desc', 1.5)
    add('showcaseCard', 'list_item', 'imageTextItem-text', 2.0)
    add('showcaseCard', 'list_item', 'commonListItem-text', 2.0)
    add('showcaseCard', 'list_item', 'imageTextItem-title', 1.5)
    add('showcaseCard', 'list_item', 'commonListItem-title', 1.5)
    for sev in ('normal', 'warning', 'error'):
        add('mistakesCard', 'list_item', f'mistakesCardItem_{sev}_title', 2.0)
        add('mistakesCard', 'list_item', f'mistakesCardItem_{sev}_text', 1.5)
        add('mistakesCard', 'list_item', f'mistakesCardItem_{sev}_caption', 1.5)

    # ── math_num ──
    add('heroCard', 'math_num', 'metrics', 2.0)
    add('textCard', 'math_num', 'text_text', 1.0)
    add('showcaseCard', 'math_num', 'imageTextItem-text', 3.5)  # Handwriting 公式
    add('showcaseCard', 'math_num', 'text', 1.0)
    add('targetStatCard', 'math_num', 'text', 4.0)
    for sev in ('normal', 'warning', 'error'):
        add('mistakesCard', 'math_num', f'mistakesCardItem_{sev}_text', 2.5)
        add('mistakesCard', 'math_num', f'mistakesCardItem_{sev}_caption', 1.5)

    # ── icon_like ──
    add('summaryCard', 'icon_like', 'icon', 3.0)
    add('heroCard', 'icon_like', 'badge', 2.0)
    add('commonStyleServiceListDesc', 'icon_like', 'icon', 3.0)
    add('showcaseCard', 'icon_like', 'commonListItem-icon', 4.5)
    add('showcaseCard', 'icon_like', 'commonListItem-title', -3.0)  # emoji 不当 title
    add('showcaseCard', 'icon_like', 'commonListItem-text', -3.0)
    add('showcaseCard', 'icon_like', 'title', -2.5)
    add('showcaseCard', 'icon_like', 'text', -2.5)

    return t


REWARD_TABLE = _build_reward_table()


class RewardCalculator:

    def compute_reward(self, card_type, element, chosen_label, info,
                       expected_labels, new_item_match=None):
        etype = str(element.get('type', '')).lower()

        # Phase 0
        if info.get('is_illegal_repeat'):
            return HARD_PENALTIES['illegal_repeat']

        if info.get('is_mutex_violation'):
            return HARD_PENALTIES['mutex_violation']

        if info.get('is_type_mismatch'):
            mismatch_etype = info.get('mismatch_etype', '')
            key = f'type_mismatch_{mismatch_etype}'
            return HARD_PENALTIES.get(key, HARD_PENALTIES['type_mismatch_default'])

        reward = 0.0

        # Phase 1
        if chosen_label in expected_labels:
            reward += SEMANTIC_MATCH_REWARD
        else:
            reward += SEMANTIC_MISS_PENALTY

        # Phase 2：film 按 href 分流 visual / interactive
        eclass = _etype_class(etype, element)
        fit_score = REWARD_TABLE.get((card_type, eclass, chosen_label), None)
        if fit_score is None and etype == 'film':
            # 双查：文档入口优先 interactive，再试 visual
            alt = 'visual' if eclass == 'interactive' else 'interactive'
            fit_score = REWARD_TABLE.get((card_type, alt, chosen_label), 0.0)
        else:
            fit_score = fit_score if fit_score is not None else 0.0
        reward += fit_score

        # Phase 3
        if card_type in MULTI_ITEM_CARDS and new_item_match is not None:
            reward += NEW_ITEM_MATCH_REWARD if new_item_match else NEW_ITEM_MISS_PENALTY

        return reward

    def compute_episode_reward(self, card_type, used_counts):
        if not ENABLE_EPISODE_REWARD:
            return 0.0

        reward = 0.0
        required = REQUIRED_LABELS.get(card_type, set())
        for label in required:
            if used_counts.get(label, 0) == 0:
                reward += MISSING_REQUIRED_LABEL_PENALTY

        bonus = BONUS_LABELS.get(card_type, set())
        for label in bonus:
            if used_counts.get(label, 0) > 0:
                reward += BONUS_LABEL_REWARD

        return reward

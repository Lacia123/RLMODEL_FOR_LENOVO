"""
统一约束表：action_mask() 和 step() 共享同一份定义。

元素类型体系（来自 rl_train_legacy.tools.element_types / markdown_parser）：
  parser 直出: h1-h6, quote, paragraph, focus_paragraph, long_p, code, icon,
               ul, ol, table, chart, topology, math, button, film, image,
               image_group, hr
  兼容旧数据: link, a, img, short_p
"""

# ─── 正向约束：标签 → 要求的元素类型集合 ───
_VISUAL_ETYPES = {'image', 'img', 'film', 'image_group'}
_INTERACTIVE_ETYPES = {'button', 'link', 'a', 'film'}

LABEL_REQUIRES_ETYPE = {
    # 视觉（单图槽位也接受 image_group，由 expected_labels 引导双图槽）
    'image': {'image', 'img', 'image_group'},
    'cover_image': {'image', 'img', 'image_group'},
    'preview': _VISUAL_ETYPES,
    'topImage': _VISUAL_ETYPES,
    'backgroundImage': _VISUAL_ETYPES,
    'visual': _VISUAL_ETYPES,
    'primary_image': _VISUAL_ETYPES,
    'secondary_image': _VISUAL_ETYPES,
    'imageTextItem-image': _VISUAL_ETYPES,
    'doubleImageItem-image': _VISUAL_ETYPES,
    # icon 仅允许真实 icon 元素
    'icon': {'icon'},
    'cornerIcon': {'icon'},
    'commonListItem-icon': {'icon'},
    # 条目标题：文档入口 / 小标题 / 短文案；禁止 icon
    'commonListItem-title': {
        'film', 'link', 'a', 'button', 'li',
        'h3', 'h4', 'h5', 'h6',
        'paragraph', 'focus_paragraph', 'short_p', 'p',
    },
    'imageTextItem-title': {
        'film', 'link', 'a', 'button', 'li',
        'h3', 'h4', 'h5', 'h6',
        'paragraph', 'focus_paragraph', 'short_p', 'p', 'math',
    },
    # 条目正文：段落类；禁止 icon / film
    'commonListItem-text': {
        'paragraph', 'focus_paragraph', 'long_p', 'short_p', 'p', 'quote', 'math', 'li',
    },
    'imageTextItem-text': {
        'paragraph', 'focus_paragraph', 'long_p', 'short_p', 'p', 'quote', 'math', 'li',
    },
    # 兼容旧拍平命名
    'item_image': _VISUAL_ETYPES,
    'double_image': _VISUAL_ETYPES,
    'item_icon': {'icon'},
    # 结构
    'table': {'table'},
    'chart': {'chart', 'chart_mini'},
    'command': {'code'},
    # 动作（film 可作为资源入口按钮）
    'cta': _INTERACTIVE_ETYPES,
    'cta_primary': _INTERACTIVE_ETYPES,
    'cta_secondary': _INTERACTIVE_ETYPES,
    'primaryAction': _INTERACTIVE_ETYPES,
    'secondaryAction': _INTERACTIVE_ETYPES,
    'commit': _INTERACTIVE_ETYPES,
    'commitWide': _INTERACTIVE_ETYPES,
    'cornerIconAction': _INTERACTIVE_ETYPES,
    'link': _INTERACTIVE_ETYPES,
    'button': _INTERACTIVE_ETYPES,
}

# ─── 反向约束：元素类型 → 允许的标签集合 ───
ETYPE_REQUIRES_LABEL = {
    'table': {'table'},
    'chart': {'chart', 'chart_mini'},
    'code': {'command'},
}

# ─── 轻约束（软黑名单） ───
_IMAGE_ONLY_LABELS = {
    'image', 'cover_image', 'preview', 'topImage', 'backgroundImage',
    'visual', 'primary_image', 'secondary_image',
    'imageTextItem-image', 'doubleImageItem-image',
    'item_image', 'double_image',  # 旧拍平命名兼容
}
_STRUCTURAL_LABELS = {'table', 'chart', 'chart_mini', 'command'}
_ACTION_LABELS = {
    'cta', 'cta_primary', 'cta_secondary', 'primaryAction', 'secondaryAction',
    'commit', 'commitWide', 'cornerIconAction', 'link', 'button',
}

_TEXT_BLOCK = _IMAGE_ONLY_LABELS | _STRUCTURAL_LABELS

_ITEM_SLOT_LABELS = {
    'commonListItem-icon', 'commonListItem-title', 'commonListItem-text',
    'imageTextItem-image', 'imageTextItem-title', 'imageTextItem-text',
    'doubleImageItem-image',
    'item_image', 'double_image', 'item_icon',  # 旧拍平命名
}

# icon 只能进 icon 槽；禁止把 emoji 行当成 title/text（Related files 常见误标）
_ICON_BLOCK = (
    _STRUCTURAL_LABELS | _IMAGE_ONLY_LABELS | _ACTION_LABELS | _ITEM_SLOT_LABELS
    | {
        'title', 'subtitle', 'text', 'caption', 'loading', 'toggle',
        'commonListItem-title', 'commonListItem-text',
        'imageTextItem-title', 'imageTextItem-text',
    }
)
# 去掉唯一合法的 icon 槽
_ICON_BLOCK.discard('commonListItem-icon')
_ICON_BLOCK.discard('item_icon')
_ICON_BLOCK.discard('icon')
_ICON_BLOCK.discard('cornerIcon')

# 卡片级大标题不应进 Parent-child 条目槽
_HEADING_MAJOR_BLOCK = _TEXT_BLOCK | {
    'commonListItem-icon', 'commonListItem-title', 'commonListItem-text',
    'imageTextItem-image', 'imageTextItem-title', 'imageTextItem-text',
    'doubleImageItem-image',
}

LIGHT_BLOCK_RULES = {
    'paragraph': _TEXT_BLOCK,
    'focus_paragraph': _TEXT_BLOCK,
    'long_p': _TEXT_BLOCK,
    'short_p': _TEXT_BLOCK,
    'p': _TEXT_BLOCK,
    'quote': _TEXT_BLOCK,
    'h1': _HEADING_MAJOR_BLOCK,
    'h2': _HEADING_MAJOR_BLOCK,
    'h3': _TEXT_BLOCK,
    'h4': _TEXT_BLOCK,
    'h5': _TEXT_BLOCK,
    'h6': _TEXT_BLOCK,
    'li': _TEXT_BLOCK,
    'ul': _TEXT_BLOCK,
    'ol': _TEXT_BLOCK,
    'icon': _ICON_BLOCK,
    'link': _STRUCTURAL_LABELS | _IMAGE_ONLY_LABELS,
    'button': _STRUCTURAL_LABELS | _IMAGE_ONLY_LABELS,
    'a': _STRUCTURAL_LABELS | _IMAGE_ONLY_LABELS,
    'film': _STRUCTURAL_LABELS,  # film 可进视觉或动作，不屏蔽二者
    'math': _IMAGE_ONLY_LABELS | _STRUCTURAL_LABELS | _ACTION_LABELS | {'icon'},
}


def check_type_mismatch(chosen_label: str, element_type: str) -> bool:
    """检查标签与元素类型是否冲突，返回 True 表示 mismatch。"""
    et = (element_type or '').lower()
    if chosen_label in LABEL_REQUIRES_ETYPE:
        if et not in LABEL_REQUIRES_ETYPE[chosen_label]:
            return True
    if et in ETYPE_REQUIRES_LABEL:
        if chosen_label not in ETYPE_REQUIRES_LABEL[et]:
            return True
    return False


def get_light_blocked_labels(element_type: str) -> set:
    """返回给定元素类型下应被软屏蔽的标签集合。"""
    return LIGHT_BLOCK_RULES.get(element_type.lower(), set())

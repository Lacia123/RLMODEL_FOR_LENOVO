import json
import os
import re
from collections import Counter, defaultdict
from typing import Dict, List, Optional, Set, Tuple


IGNORE_TAGS = {"layout", "layout:row", "layout:gallery", "layout:column", "br", "by"}
OPEN_RE = re.compile(r"^\s*<([A-Za-z][\w:-]*)\b[^>]*>\s*$")
CLOSE_RE = re.compile(r"^\s*</([A-Za-z][\w:-]*)>\s*$")
INLINE_RE = re.compile(r"^\s*<([A-Za-z][\w:-]*)\b[^>]*>(.*?)</\1>\s*$")

# showcaseCard 条目容器 → 先验动作名 Parent-child
_SHOWCASE_ITEM_CONTAINERS = {
    "imagetextitem": "imageTextItem",
    "commonlistitem": "commonListItem",
    "doubleimageitem": "doubleImageItem",
}

_MISTAKES_ITEM_RE = re.compile(
    r"<mistakesCardItem\b([^>]*)>(.*?)</mistakesCardItem>",
    flags=re.IGNORECASE | re.DOTALL,
)
_MISTAKES_TYPE_ATTR_RE = re.compile(
    r"""type\s*=\s*['"]?(normal|warning|error)['"]?""",
    flags=re.IGNORECASE,
)
_MISTAKES_FIELDS = frozenset({"title", "text", "caption"})


def _normalize_card_name(tag: str, supported_cards: Set[str]) -> str:
    low = (tag or "").strip().lower()
    if low.startswith("card:"):
        low = low.split(":", 1)[1]
    for c in supported_cards:
        if c.lower() == low:
            return c
    return ""


def _detect_features(text: str) -> List[str]:
    txt = str(text or "")
    compact = re.sub(r"\s+", "", txt)
    feats: List[str] = []
    if re.search(r"https?://|www\.", txt):
        feats.append("url")
    if re.search(r"\d{4}[-年/.]\d{1,2}|\d{1,2}:\d{2}|刚刚|分钟前|今天|昨日|本周|本月", txt):
        feats.append("time")
    if re.search(r"\d+%|同比|环比|增长|下降|提升|回落|↑|↓", txt):
        feats.append("trend")
    if re.search(r"[¥￥$€£]|元|万|亿|价格|均价|票价", txt):
        feats.append("price")
    if re.search(r"地址|位置|地点|路|街|号|广场|大厦", txt):
        feats.append("location")
    if re.search(r"来源|数据来源|作者|发布|更新", txt):
        feats.append("meta")
    if 0 < len(compact) <= 14:
        feats.append("short")
    if len(compact) >= 80:
        feats.append("long")
    return feats


def build_card_label_priors(xml_dir: str, supported_cards: Set[str]) -> Dict:
    priors: Dict[str, Dict] = {}
    for c in sorted(supported_cards):
        priors[c] = {
            "label_freq": {},
            "feature_to_labels": {},
        }

    label_freq = defaultdict(Counter)
    feature_to_labels = defaultdict(lambda: defaultdict(Counter))

    if not os.path.isdir(xml_dir):
        return priors

    # 按“支持的 card 标签”逐个提取块，避免被 layout/by 等噪声标签干扰。
    # 这比按行扫描更稳，尤其是跨行子标签与混排场景。
    for fn in os.listdir(xml_dir):
        if not fn.lower().endswith(".xml"):
            continue
        path = os.path.join(xml_dir, fn)
        try:
            text = open(path, "r", encoding="utf-8", errors="ignore").read()
        except Exception:
            continue

        for card in supported_cards:
            block_pat = re.compile(
                rf"<{re.escape(card)}\b[^>]*>(.*?)</{re.escape(card)}>",
                flags=re.IGNORECASE | re.DOTALL,
            )
            for block in block_pat.findall(text):
                # 先抽出 showcase 条目容器，记为 Parent-child，并从块中剔除以免污染顶层槽位统计
                working = block
                for clow, prefix in _SHOWCASE_ITEM_CONTAINERS.items():
                    item_pat = re.compile(
                        rf"<({re.escape(prefix)})\b[^>]*>(.*?)</\1>",
                        flags=re.IGNORECASE | re.DOTALL,
                    )
                    for m in list(item_pat.finditer(working)):
                        item_body = m.group(2) or ""
                        for sub_tag, sub_body in re.findall(
                            r"<([A-Za-z][\w:-]*)\b[^>]*>(.*?)</\1>",
                            item_body,
                            flags=re.IGNORECASE | re.DOTALL,
                        ):
                            stag = (sub_tag or "").strip()
                            slow = stag.lower()
                            if slow in IGNORE_TAGS or slow in _SHOWCASE_ITEM_CONTAINERS:
                                continue
                            hier = f"{prefix}-{stag}"
                            label_freq[card][hier] += 1
                            scontent = " ".join((sub_body or "").split())
                            if scontent:
                                for feat in _detect_features(scontent):
                                    feature_to_labels[card][feat][hier] += 1
                        # 自闭合 <image ... />
                        for img_m in re.finditer(
                            r"<image\b([^>]*)/>",
                            item_body,
                            flags=re.IGNORECASE,
                        ):
                            hier = f"{prefix}-image"
                            label_freq[card][hier] += 1
                            attrs = img_m.group(1) or ""
                            if attrs:
                                for feat in _detect_features(attrs):
                                    feature_to_labels[card][feat][hier] += 1
                    working = item_pat.sub(" ", working)

                # mistakesCardItem：按 type 属性产出 mistakesCardItem_{type}_{field}
                for m in list(_MISTAKES_ITEM_RE.finditer(working)):
                    attrs = m.group(1) or ""
                    type_m = _MISTAKES_TYPE_ATTR_RE.search(attrs)
                    sev = (type_m.group(1).lower() if type_m else "normal")
                    item_body = m.group(2) or ""
                    for sub_tag, sub_body in re.findall(
                        r"<([A-Za-z][\w:-]*)\b[^>]*>(.*?)</\1>",
                        item_body,
                        flags=re.IGNORECASE | re.DOTALL,
                    ):
                        stag = (sub_tag or "").strip()
                        slow = stag.lower()
                        if slow not in _MISTAKES_FIELDS:
                            continue
                        hier = f"mistakesCardItem_{sev}_{slow}"
                        label_freq[card][hier] += 1
                        scontent = " ".join((sub_body or "").split())
                        if scontent:
                            for feat in _detect_features(scontent):
                                feature_to_labels[card][feat][hier] += 1
                working = _MISTAKES_ITEM_RE.sub(" ", working)

                # 在 card block 内提取顶层成对子标签
                for child_tag, child_body in re.findall(
                    r"<([A-Za-z][\w:-]*)\b[^>]*>(.*?)</\1>",
                    working,
                    flags=re.IGNORECASE | re.DOTALL,
                ):
                    ctag = (child_tag or "").strip()
                    clow = ctag.lower()
                    if clow in IGNORE_TAGS:
                        continue
                    if clow in _SHOWCASE_ITEM_CONTAINERS:
                        continue
                    if clow == "mistakescarditem":
                        continue
                    if _normalize_card_name(ctag, supported_cards):
                        # 过滤嵌套 card 标签，避免污染“标签先验”
                        continue

                    label_freq[card][ctag] += 1
                    content = " ".join((child_body or "").split())
                    if not content:
                        continue
                    for feat in _detect_features(content):
                        feature_to_labels[card][feat][ctag] += 1

                    # feedListCard 等场景里常见 <items> 的二级子标签，继续计入先验
                    if clow == "items":
                        for sub_tag, sub_body in re.findall(
                            r"<([A-Za-z][\w:-]*)\b[^>]*>(.*?)</\1>",
                            child_body,
                            flags=re.IGNORECASE | re.DOTALL,
                        ):
                            stag = (sub_tag or "").strip()
                            slow = stag.lower()
                            if slow in IGNORE_TAGS:
                                continue
                            if _normalize_card_name(stag, supported_cards):
                                continue
                            label_freq[card][stag] += 1
                            scontent = " ".join((sub_body or "").split())
                            if not scontent:
                                continue
                            for feat in _detect_features(scontent):
                                feature_to_labels[card][feat][stag] += 1

    for card in supported_cards:
        priors[card]["label_freq"] = dict(label_freq[card])
        priors[card]["feature_to_labels"] = {
            feat: dict(counter) for feat, counter in feature_to_labels[card].items()
        }
    return priors


def infer_labels_from_priors(
    card_type: str,
    element_type: str,
    text: str,
    priors: Optional[Dict],
    max_labels: int = 2,
) -> Set[str]:
    ranked, _ = rank_labels_from_priors(
        card_type=card_type,
        element_type=element_type,
        text=text,
        priors=priors,
        max_labels=max_labels,
    )
    return {label for label, _score in ranked[:max_labels]}


def rank_labels_from_priors(
    card_type: str,
    element_type: str,
    text: str,
    priors: Optional[Dict],
    max_labels: int = 3,
) -> Tuple[List[Tuple[str, float]], List[str]]:
    if not priors or card_type not in priors:
        return [], []
    card_prior = priors.get(card_type, {})
    label_freq = card_prior.get("label_freq", {}) or {}
    feature_to_labels = card_prior.get("feature_to_labels", {}) or {}
    if not label_freq:
        return [], []

    scores = Counter({k: float(v) * 0.05 for k, v in label_freq.items()})
    feats = _detect_features(text)
    for feat in feats:
        for label, cnt in (feature_to_labels.get(feat, {}) or {}).items():
            scores[label] += float(cnt)

    et = (element_type or "").lower()
    if et in {"image", "img", "image_group"}:
        for lbl in ["cover_image", "image", "avatar", "icon", "doubleImageItem-image"]:
            if lbl in scores:
                scores[lbl] += 3.0
        if "doubleImageItem-image" in scores or et == "image_group":
            scores["doubleImageItem-image"] = scores.get("doubleImageItem-image", 0.0) + 2.0
    elif et in {"link", "button", "a"}:
        for lbl in list(scores.keys()):
            if "cta" in lbl:
                scores[lbl] += 2.0
        for lbl in ["rating", "price", "command"]:
            if lbl in scores:
                scores[lbl] += 1.0
    elif et == "table":
        if "table" in scores:
            scores["table"] += 5.0
    elif et == "chart":
        for lbl in ["chart", "chart_mini", "trend_value"]:
            if lbl in scores:
                scores[lbl] += 2.0
    elif et == "code":
        if "command" in scores:
            scores["command"] += 3.0
    elif et.startswith("h"):
        for lbl in ["title", "event_title", "metric_label", "subtitle"]:
            if lbl in scores:
                scores[lbl] += 1.5

    if not scores:
        return [], feats
    best = [(k, float(v)) for k, v in scores.most_common(max_labels)]
    return best, feats


def load_or_build_card_label_priors(xml_dir: str, supported_cards: Set[str], cache_path: str) -> Dict:
    if cache_path and os.path.exists(cache_path):
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
        except Exception:
            pass

    priors = build_card_label_priors(xml_dir, supported_cards)
    if cache_path:
        try:
            os.makedirs(os.path.dirname(cache_path), exist_ok=True)
            with open(cache_path, "w", encoding="utf-8") as f:
                json.dump(priors, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
    return priors

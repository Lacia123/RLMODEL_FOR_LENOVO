"""
文件说明:
- 模型版 Step3 分配与训练模块，负责特征提取、模型训练、模型加载和 group 标签预测。
- 当前使用轻量特征工程 + softmax 线性分类器作为 `tools2` 独立模型实现。

输入:
- XML card 目录、模型配置、group 元素列表。

输出:
- 训练好的模型文件、加载后的模型对象、预测标签列表。

引用说明:
- 直接依赖: `card_xml.py`、`parser.py`、`runtime.py`。
- 主要被引用: `pipeline.py`、`run_model.py`、`export_steps.py`。
"""

from __future__ import annotations

import json
import math
import os
import random
import re

from .card_xml import parse_cards, strip_card_tag_lines
from .parser import build_sequences_from_text
from .runtime import CONFIG_PATH, DEFAULT_MODEL_PATH, DEFAULT_XML_DIR, ensure_dir


MODEL_TYPE = "gbost"
MODEL_TYPE_ALIASES = {MODEL_TYPE, "gboost", "gbdt", "gboost_stump", "gbdt_stump"}
SOFTMAX_MODEL_TYPE = "softmax"


def default_config():
    return {
        "xml_dir": DEFAULT_XML_DIR,
        "model_path": DEFAULT_MODEL_PATH,
        "model_type": SOFTMAX_MODEL_TYPE,
        "learning_rate": 0.1,
        "epochs": 40,
        "l2": 1e-4,
        "seed": 0,
    }


def load_config(config_path=CONFIG_PATH):
    cfg = default_config()
    if os.path.exists(config_path):
        with open(config_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            cfg.update(data)
    config_dir = os.path.dirname(os.path.abspath(config_path))
    for key in ("xml_dir", "model_path"):
        value = cfg.get(key)
        if isinstance(value, str) and value.strip() and not os.path.isabs(value):
            cfg[key] = os.path.abspath(os.path.join(config_dir, value))
    return cfg


def feature_names():
    return [
        "num_elements",
        "total_content",
        "avg_content",
        "max_content",
        "list_items",
        "url_count",
        "digit",
        "chinese",
        "alpha",
        "unique_types",
        "pipe",
        "md_table_like_lines",
        "chart_marker",
        "image_marker",
        "long_line",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "paragraph",
        "focus_paragraph",
        "long_p",
        "quote",
        "code",
        "icon",
        "image",
        "link",
        "button",
        "ul",
        "ol",
        "table",
        "chart",
        "math",
    ]


def build_feature_vector(elements):
    if not elements:
        return [0.0] * len(feature_names())
    type_counts = {}
    total_content = 0
    max_content = 0
    list_items = 0
    url_count = 0
    digit = 0
    chinese = 0
    alpha = 0
    pipe = 0
    md_table_like_lines = 0
    chart_marker = 0
    image_marker = 0
    long_line = 0
    unique_types = set()
    for el in elements:
        t = el.get("type")
        type_counts[t] = type_counts.get(t, 0) + 1
        unique_types.add(t)
        content = (el.get("content", "") or "").strip()
        if len(content) >= 80:
            long_line += 1
        content_no_space = re.sub(r"\s+", "", content)
        clen = len(content_no_space)
        total_content += clen
        if clen > max_content:
            max_content = clen
        if t in {"ul", "ol"}:
            items = [x for x in content.splitlines() if x.strip()]
            list_items += len(items)
        url_count += len(re.findall(r"https?://\S+", content))
        digit += len(re.findall(r"\d", content))
        chinese += len(re.findall(r"[\u4e00-\u9fff]", content))
        alpha += len(re.findall(r"[A-Za-z]", content))
        pipe += content.count("|")
        md_lines = [ln for ln in content.splitlines() if ln.strip()]
        for ln in md_lines:
            if ln.count("|") >= 2:
                md_table_like_lines += 1
        chart_marker += len(re.findall(r"\[chart:", content, flags=re.IGNORECASE))
        image_marker += len(re.findall(r"!\[.*?\]\(.*?\)", content))
    num_elements = len(elements)
    avg_content = total_content / num_elements if num_elements else 0.0
    return [
        float(num_elements),
        float(total_content),
        float(avg_content),
        float(max_content),
        float(list_items),
        float(url_count),
        float(digit),
        float(chinese),
        float(alpha),
        float(len(unique_types)),
        float(pipe),
        float(md_table_like_lines),
        float(chart_marker),
        float(image_marker),
        float(long_line),
        float(type_counts.get("h1", 0)),
        float(type_counts.get("h2", 0)),
        float(type_counts.get("h3", 0)),
        float(type_counts.get("h4", 0)),
        float(type_counts.get("h5", 0)),
        float(type_counts.get("h6", 0)),
        float(type_counts.get("paragraph", 0)),
        float(type_counts.get("focus_paragraph", 0)),
        float(type_counts.get("long_p", 0)),
        float(type_counts.get("quote", 0)),
        float(type_counts.get("code", 0)),
        float(type_counts.get("icon", 0)),
        float(type_counts.get("image", 0)),
        float(type_counts.get("link", 0)),
        float(type_counts.get("button", 0)),
        float(type_counts.get("ul", 0)),
        float(type_counts.get("ol", 0)),
        float(type_counts.get("table", 0)),
        float(type_counts.get("chart", 0)),
        float(type_counts.get("math", 0)),
    ]


def compute_mean_std(X):
    if not X:
        return [], []
    n = len(X[0])
    means = [0.0] * n
    for x in X:
        for i in range(n):
            means[i] += x[i]
    means = [m / len(X) for m in means]
    stds = [0.0] * n
    for x in X:
        for i in range(n):
            stds[i] += (x[i] - means[i]) ** 2
    stds = [math.sqrt(s / len(X)) if s > 0 else 1.0 for s in stds]
    return means, stds


def normalize_features(x, means, stds):
    if not means:
        return x
    return [(x[i] - means[i]) / (stds[i] if stds[i] else 1.0) for i in range(len(x))]


def dot(a, b):
    return sum(a[i] * b[i] for i in range(len(a)))


def elements_from_markdown(markdown_text):
    _, elements = build_sequences_from_text(markdown_text)
    return elements


def _softmax(scores):
    m = max(scores) if scores else 0.0
    exps = [math.exp(s - m) for s in scores]
    z = sum(exps) if exps else 1.0
    return [e / z for e in exps]


def train_softmax_model(xml_dir, lr=0.2, epochs=40, l2=1e-4, seed=0):
    if not os.path.exists(xml_dir):
        return None
    X = []
    y = []
    for name in os.listdir(xml_dir):
        if not name.endswith(".xml"):
            continue
        path = os.path.join(xml_dir, name)
        with open(path, "r", encoding="utf-8") as f:
            xml_text = f.read()
        cards = parse_cards(xml_text)
        for c in cards:
            lines = strip_card_tag_lines(c["lines"])
            md_text = "\n".join(lines).strip()
            elements = elements_from_markdown(md_text)
            if not elements:
                continue
            X.append(build_feature_vector(elements))
            y.append(c["tag"])
    if not X:
        return None

    classes = sorted(set(y))
    class_to_idx = {c: i for i, c in enumerate(classes)}
    means, stds = compute_mean_std(X)
    Xn = [normalize_features(x, means, stds) for x in X]
    d = len(Xn[0])
    weights = {c: [0.0] * (d + 1) for c in classes}
    rng = random.Random(seed)
    idxs = list(range(len(Xn)))
    for _ in range(epochs):
        rng.shuffle(idxs)
        for i in idxs:
            xi = Xn[i] + [1.0]
            yi = class_to_idx[y[i]]
            scores = [dot(weights[c], xi) for c in classes]
            probs = _softmax(scores)
            for k, c in enumerate(classes):
                coeff = (1.0 if k == yi else 0.0) - probs[k]
                w = weights[c]
                for j in range(d + 1):
                    w[j] += lr * (coeff * xi[j] - l2 * w[j])
    return {
        "model_type": SOFTMAX_MODEL_TYPE,
        "weights": weights,
        "classes": classes,
        "means": means,
        "stds": stds,
        "feature_names": feature_names(),
        "epochs": epochs,
        "learning_rate": lr,
        "l2": l2,
        "seed": seed,
    }


def save_model(model, model_path):
    ensure_dir(os.path.dirname(model_path))
    serial = {
        "model_type": model.get("model_type", SOFTMAX_MODEL_TYPE),
        "classes": model["classes"],
        "means": model["means"],
        "stds": model["stds"],
        "feature_names": model["feature_names"],
    }
    if "weights" in model:
        serial["weights"] = model["weights"]
    if "stumps" in model:
        serial["stumps"] = model["stumps"]
    if "learning_rate" in model:
        serial["learning_rate"] = model["learning_rate"]
    if "epochs" in model:
        serial["epochs"] = model["epochs"]
    if "l2" in model:
        serial["l2"] = model["l2"]
    if "seed" in model:
        serial["seed"] = model["seed"]
    with open(model_path, "w", encoding="utf-8") as f:
        json.dump(serial, f, ensure_ascii=False)


def load_model(model_path):
    if not os.path.exists(model_path):
        return None
    with open(model_path, "r", encoding="utf-8") as f:
        return json.load(f)


def train_and_save(xml_dir=None, model_path=None):
    cfg = load_config()
    xml_dir = xml_dir or cfg["xml_dir"]
    model_path = model_path or cfg["model_path"]
    model = train_softmax_model(
        xml_dir,
        lr=cfg.get("learning_rate", 0.2),
        epochs=cfg.get("epochs", 40),
        l2=cfg.get("l2", 1e-4),
        seed=cfg.get("seed", 0),
    )
    if not model:
        return None
    save_model(model, model_path)
    return model


def load_or_train_model(xml_dir=None, model_path=None):
    cfg = load_config()
    xml_dir = xml_dir or cfg["xml_dir"]
    model_path = model_path or cfg["model_path"]
    model = load_model(model_path)
    if model:
        fn = model.get("feature_names") or []
        if len(fn) == len(feature_names()):
            return model
    return train_and_save(xml_dir, model_path)


def predict_gbost_tags(group_elements, model):
    if not model:
        return [None for _ in group_elements]
    means = model["means"]
    stds = model["stds"]
    classes = model["classes"]
    stumps = model["stumps"]
    tags = []
    for elements in group_elements:
        x = build_feature_vector(elements)
        xn = normalize_features(x, means, stds)
        best_tag = None
        best_score = None
        for c in classes:
            score = 0.0
            for stump in stumps.get(c, []):
                score += stump["left"] if xn[stump["feature"]] <= stump["threshold"] else stump["right"]
            if best_score is None or score > best_score:
                best_score = score
                best_tag = c
        tags.append(best_tag)
    return tags


def predict_linear_tags(group_elements, model):
    if not model:
        return [None for _ in group_elements]
    weights = model["weights"]
    means = model["means"]
    stds = model["stds"]
    classes = model["classes"]
    tags = []
    for elements in group_elements:
        x = build_feature_vector(elements)
        xn = normalize_features(x, means, stds)
        xb = xn + [1.0]
        best_tag = None
        best_score = None
        for c in classes:
            score = dot(weights[c], xb)
            if best_score is None or score > best_score:
                best_score = score
                best_tag = c
        tags.append(best_tag)
    return tags


def predict_tags_by_model(group_elements, model):
    if model and model.get("model_type") in MODEL_TYPE_ALIASES and "stumps" in model:
        return predict_gbost_tags(group_elements, model)
    return predict_linear_tags(group_elements, model)

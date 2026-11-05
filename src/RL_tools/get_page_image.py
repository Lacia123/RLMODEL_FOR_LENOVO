"""
将完整 Markdown 提交到渲染服务，获取页面截图的 base64。

约定与 `topic_clustering/rl/tools/epoch_page_test.py` 一致：
  POST {url}
  JSON: {"markdown": str, "takeScreenshot": true}
  响应 JSON 中含字段 base64Image（可为纯 base64 或 data:image/...;base64,... 前缀形式）。
"""

from __future__ import annotations

import base64
import os
import re
from typing import Any, Dict, Union



try:
    import requests
except ImportError as e:  # pragma: no cover
    requests = None  # type: ignore
    _IMPORT_ERROR = e
else:
    _IMPORT_ERROR = None

DEFAULT_MARKDOWN_EVALUATE_URL = "http://localhost:3001/api/markdown-evaluate"
TEST_IMAGE_SAVE_PATH = r"C:\songql\songql2\MY_test_lab\topic_clustering\rl\env_online_data\rl\tools2\temp\image_save_path"

def gen_base_64(
    context: str,
    url: str = DEFAULT_MARKDOWN_EVALUATE_URL,
    timeout: float = 120.0,
) -> Dict[str, Any]:
    """
    将 Markdown 全文发到渲染服务，返回字典（至少含 base64Image）。

    Returns:
        成功时：服务端 JSON（通常含 base64Image）；并保证键 base64Image 存在（字符串）。
        失败时：{"base64Image": "", "ok": False, "error": "..."}。
    """
    if requests is None:
        return {
            "base64Image": "",
            "ok": False,
            "error": f"需要安装 requests: {_IMPORT_ERROR}",
        }

    payload = {
        "markdown": context,
        "takeScreenshot": True,
    }
    try:
        resp = requests.post(url, json=payload, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
    except requests.exceptions.RequestException as exc:
        return {"base64Image": "", "ok": False, "error": str(exc)}
    except ValueError as exc:
        return {"base64Image": "", "ok": False, "error": f"invalid JSON: {exc}"}

    if not isinstance(data, dict):
        return {"base64Image": "", "ok": False, "error": "response is not a JSON object"}

    out = dict(data)
    out.setdefault("base64Image", "")
    if out["base64Image"] is None:
        out["base64Image"] = ""
    out["base64Image"] = str(out["base64Image"])
    out.setdefault("ok", True)
    return out


_DATA_URL_PREFIX_RE = re.compile(r"^data:[^;]+;base64,", re.IGNORECASE)


def base64_to_image(b64_str: Union[str, Dict[str, Any], None], path: str) -> int:
    """
    将 base64 字符串解码并写入图片文件。

    支持带前缀：`data:image/png;base64,xxxx`。
    若传入 `gen_base_64` 返回的整份 dict，会自动取键 `base64Image`。

    Args:
        b64_str: base64 / data URL，或含 base64Image 的响应字典。
        path: 输出文件路径（父目录不存在时会创建）。

    Returns:
        写入的字节数；失败时返回 -1。
    """
    if isinstance(b64_str, dict):
        b64_str = b64_str.get("base64Image")
    if b64_str is None:
        b64_str = ""
    s = str(b64_str).strip()
    if not s:
        return -1

    if _DATA_URL_PREFIX_RE.match(s):
        s = _DATA_URL_PREFIX_RE.sub("", s, count=1)
    elif s.startswith("data:") and "," in s:
        s = s.split(",", 1)[1]

    try:
        raw = base64.b64decode(s, validate=False)
    except Exception:
        return -1

    abspath = os.path.abspath(path)
    parent = os.path.dirname(abspath)
    if parent:
        os.makedirs(parent, exist_ok=True)

    try:
        with open(abspath, "wb") as f:
            f.write(raw)
    except OSError:
        return -1

    return len(raw)



if __name__ == "__main__":


    context = """
    <actionCard>
  <icon>🚀</icon>
  <badge>限时优惠</badge>
  <title>升级到专业版</title>
  <description>解锁所有高级功能，享受专业级体验。现在升级可享受 30% 折扣优惠。</description>
  <cta_primary href="https://example.com/upgrade">立即升级</cta_primary>
  <cta_secondary href="https://example.com/features">了解功能</cta_secondary>
</actionCard>

<actionCard>
  <badge>新功能</badge>
  <title>开始使用 AI 助手</title>
  <description>让 AI 帮助您更高效地完成任务，提升工作效率。</description>
  <cta_primary href="https://example.com/ai-assistant">立即体验</cta_primary>
</actionCard>

<actionCard>
  <icon>📧</icon>
  <title>订阅我们的新闻通讯</title>
  <description>获取最新的产品更新、行业资讯和独家优惠信息。</description>
  <cta_primary href="https://example.com/subscribe">订阅</cta_primary>
  <cta_secondary href="https://example.com/unsubscribe">稍后再说</cta_secondary>
</actionCard>
    
    """

    result = gen_base_64(context)
    if not result.get("base64Image"):
        print("gen_base_64 failed or empty base64Image:", result.get("error", result))
    else:
        save_path = TEST_IMAGE_SAVE_PATH
        if save_path and not os.path.splitext(save_path)[1]:
            save_path = save_path + ".png"
        out = base64_to_image(result, save_path)
        print(f"saved bytes={out} -> {save_path}")
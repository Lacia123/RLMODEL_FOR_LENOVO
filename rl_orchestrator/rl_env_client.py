"""调用 RL_env：PSUIP / Markdown → HTML。"""

from __future__ import annotations

import json
from typing import Any

import requests

from .config import (
    RL_ENV_HTML_HEIGHT,
    RL_ENV_HTML_TIMEOUT,
    RL_ENV_HTML_URL,
    RL_ENV_HTML_WIDTH,
)


class RlEnvRenderError(RuntimeError):
    """渲染接口失败。"""


def post_markdown_to_html(
    markdown: str,
    *,
    url: str | None = None,
    width: int | None = None,
    height: int | None = None,
    timeout: float | None = None,
) -> dict[str, Any]:
    """POST 待渲染内容，返回接口原始 JSON（含 html）。"""
    endpoint = url or RL_ENV_HTML_URL
    payload = {
        "markdown": markdown,
        "width": int(width if width is not None else RL_ENV_HTML_WIDTH),
        "height": int(height if height is not None else RL_ENV_HTML_HEIGHT),
    }
    try:
        resp = requests.post(
            endpoint,
            headers={"Content-Type": "application/json"},
            json=payload,
            timeout=float(timeout if timeout is not None else RL_ENV_HTML_TIMEOUT),
        )
    except requests.RequestException as exc:
        raise RlEnvRenderError(f"请求失败: {endpoint}: {exc}") from exc

    try:
        data = resp.json()
    except Exception as exc:
        raise RlEnvRenderError(
            f"响应非 JSON: status={resp.status_code} body={resp.text[:300]}"
        ) from exc

    if resp.status_code >= 400:
        raise RlEnvRenderError(
            f"HTTP {resp.status_code}: {json.dumps(data, ensure_ascii=False)[:500]}"
        )
    if not isinstance(data, dict):
        raise RlEnvRenderError(f"响应不是对象: {type(data)}")
    if data.get("success") is False:
        raise RlEnvRenderError(f"接口失败: {json.dumps(data, ensure_ascii=False)[:500]}")
    return data


def fetch_html(
    markdown: str,
    *,
    url: str | None = None,
    width: int | None = None,
    height: int | None = None,
    timeout: float | None = None,
) -> str:
    """POST 后取出 html 字符串。"""
    data = post_markdown_to_html(
        markdown, url=url, width=width, height=height, timeout=timeout
    )
    html = data.get("html")
    if not isinstance(html, str) or not html.strip():
        raise RlEnvRenderError("响应缺少非空 html 字段")
    return html

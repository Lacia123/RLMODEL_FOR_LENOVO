"""调用 localhost 渲染服务：Markdown → HTML，或截图 PNG。"""

from __future__ import annotations

import argparse
import base64
import json
import re
import sys
from pathlib import Path

try:
    import requests
except ImportError as exc:  # pragma: no cover
    raise SystemExit("需要安装 requests: pip install requests") from exc

DEFAULT_HTML_URL = "http://localhost:3001/api/markdown-to-html"
DEFAULT_EVAL_URL = "http://localhost:3001/api/markdown-evaluate"
DEFAULT_DIR = Path(__file__).resolve().parent
DEFAULT_HTML_OUT = DEFAULT_DIR / "output.html"
DEFAULT_PNG_OUT = DEFAULT_DIR / "output.png"

_DATA_URL_PREFIX_RE = re.compile(r"^data:[^;]+;base64,", re.IGNORECASE)


def _post_json(url: str, payload: dict, timeout: float) -> dict:
    headers = {"Content-Type": "application/json"}
    resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
    resp.raise_for_status()
    data = resp.json()
    if not isinstance(data, dict):
        raise ValueError(f"响应不是 JSON 对象: {type(data)}")
    return data


def fetch_html(
    markdown: str,
    *,
    url: str = DEFAULT_HTML_URL,
    width: int = 800,
    height: int = 500,
    timeout: float = 60.0,
) -> str:
    data = _post_json(
        url,
        {"markdown": markdown, "width": width, "height": height},
        timeout,
    )
    if not data.get("success", False):
        raise RuntimeError(f"接口返回失败: {json.dumps(data, ensure_ascii=False)[:500]}")
    html = data.get("html")
    if not isinstance(html, str) or not html.strip():
        raise ValueError("响应缺少非空 html 字段")
    return html


def fetch_screenshot(
    markdown: str,
    *,
    url: str = DEFAULT_EVAL_URL,
    width: int = 1024,
    height: int = 768,
    take_screenshot: bool = True,
    timeout: float = 120.0,
) -> tuple[bytes, dict]:
    """调用 markdown-evaluate，返回 (png_bytes, 原始响应字典)。"""
    data = _post_json(
        url,
        {
            "markdown": markdown,
            "width": width,
            "height": height,
            "takeScreenshot": take_screenshot,
        },
        timeout,
    )
    # 兼容 success / ok / 直接带 base64Image
    if data.get("success") is False or data.get("ok") is False:
        err = data.get("error") or json.dumps(data, ensure_ascii=False)[:500]
        raise RuntimeError(f"截图接口返回失败: {err}")

    b64 = data.get("base64Image") or data.get("screenshot") or data.get("image") or ""
    if not isinstance(b64, str) or not b64.strip():
        raise ValueError(
            "响应缺少 base64Image（或 screenshot/image）字段；"
            f"keys={list(data.keys())}"
        )

    s = b64.strip()
    if _DATA_URL_PREFIX_RE.match(s):
        s = _DATA_URL_PREFIX_RE.sub("", s, count=1)
    elif s.startswith("data:") and "," in s:
        s = s.split(",", 1)[1]

    try:
        raw = base64.b64decode(s, validate=False)
    except Exception as exc:
        raise ValueError(f"base64 解码失败: {exc}") from exc
    if not raw:
        raise ValueError("解码后图片为空")
    return raw, data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Markdown → HTML 或截图（Eight Element 渲染服务）"
    )
    parser.add_argument(
        "--mode",
        choices=("html", "screenshot"),
        default="html",
        help="html=markdown-to-html；screenshot=markdown-evaluate 截图",
    )
    parser.add_argument(
        "--markdown",
        "-m",
        default="## Hello\n测试",
        help="要渲染的 Markdown / PSUIP 文本",
    )
    parser.add_argument(
        "--file",
        "-f",
        type=Path,
        help="从文件读取 Markdown（优先于 --markdown）",
    )
    parser.add_argument(
        "--url",
        default=None,
        help="覆盖默认接口 URL（html / screenshot 各有默认地址）",
    )
    parser.add_argument("--width", type=int, default=None)
    parser.add_argument("--height", type=int, default=None)
    parser.add_argument(
        "--out",
        "-o",
        type=Path,
        default=None,
        help="输出路径（html 默认 output.html；screenshot 默认 output.png）",
    )
    parser.add_argument(
        "--no-screenshot",
        action="store_true",
        help="仅 screenshot 模式：takeScreenshot=false（仍调 evaluate）",
    )
    parser.add_argument(
        "--save-html",
        action="store_true",
        help="screenshot 模式：若响应含 html，额外保存同名 .html（默认不保存）",
    )
    parser.add_argument("--timeout", type=float, default=None)
    args = parser.parse_args(argv)

    if args.file is not None:
        markdown = args.file.read_text(encoding="utf-8")
    else:
        markdown = args.markdown

    try:
        if args.mode == "html":
            url = args.url or DEFAULT_HTML_URL
            width = 800 if args.width is None else args.width
            height = 500 if args.height is None else args.height
            timeout = 60.0 if args.timeout is None else args.timeout
            out = args.out or DEFAULT_HTML_OUT
            html = fetch_html(
                markdown, url=url, width=width, height=height, timeout=timeout
            )
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(html, encoding="utf-8")
            print(f"已保存 HTML → {out.resolve()} ({len(html)} chars)")
            return 0

        url = args.url or DEFAULT_EVAL_URL
        width = 1024 if args.width is None else args.width
        height = 768 if args.height is None else args.height
        timeout = 120.0 if args.timeout is None else args.timeout
        out = args.out or DEFAULT_PNG_OUT
        png, data = fetch_screenshot(
            markdown,
            url=url,
            width=width,
            height=height,
            take_screenshot=not args.no_screenshot,
            timeout=timeout,
        )
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(png)
        print(f"已保存截图 → {out.resolve()} ({len(png)} bytes)")
        extra_html = data.get("html")
        if args.save_html and isinstance(extra_html, str) and extra_html.strip():
            html_side = out.with_suffix(".html")
            html_side.write_text(extra_html, encoding="utf-8")
            print(f"顺带保存 HTML → {html_side.resolve()}")
        return 0
    except requests.RequestException as exc:
        print(f"请求失败: {exc}", file=sys.stderr)
        return 1
    except (ValueError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""对 ``POST /api/llm-markdown/generate`` 做重复 HTTP 调用，便于压测或联调。

运行前请先启动 API，在仓库根目录（含 ``src`` 的目录）下执行::

    python -m uvicorn src.utils.RL_tools.api.main:app --host 127.0.0.1 --port 8000

在下方 **运行配置** 区修改变量即可，无需命令行参数。

``USER_INTENT`` 若为空：服务端会返回 400；填写非空意图可走完整生成。

每次调用的结果写入 ``<RL_tools 包目录>/temp/<意图>/``（或 ``OUTPUT_DIR``）下，按顺序保存为
``1.md``、``2.md``、…（成功为模型 Markdown；失败为说明性占位，保证编号连续）。
"""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

_here = Path(__file__).resolve()
_REPO_ROOT = next((p for p in _here.parents if (p / "src" / "utils" / "RL_tools").is_dir()), _here.parents[4])
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from src.utils.RL_tools.api.llm_markdown_service import DEFAULT_SYSTEM_PROMPT  # noqa: E402



# ---------------------------------------------------------------------------
# 运行配置（只改这里）
# ---------------------------------------------------------------------------
API_BASE_URL: str = "http://127.0.0.1:8000"
LOOP_COUNT: int = 10  # 循环调用次数，须 >= 1
SLEEP_BETWEEN_SEC: float = 0.0  # 两次请求之间的间隔（秒）
OUTPUT_DIR: Path | None = None  # None 则使用 DEFAULT_MARKDOWN_OUT_DIR
USER_INTENT: str = "ai公司股票信息概览"  # 对应请求体 intent；示例："每日新闻"
MAIN_in: str = "\n你应当参考例文先合理组织文本大纲，每个子方向应当采用不同的表述方式，根据文本大纲再完成该markdown"
SAVE_ARTIFACTS: bool = False
REQUEST_TIMEOUT_SEC: float = 120.0
MODEL: str = "qwen-plus"
TEMPERATURE: float = 0.7
TOP_P: float = 0.95
MAX_TOKENS: int = 4096
# ---------------------------------------------------------------------------
_RL_TOOLS_HOME = _here.parents[1]
DEFAULT_MARKDOWN_OUT_DIR = _RL_TOOLS_HOME / "temp" / USER_INTENT

def _post_json(url: str, payload: dict, timeout: float) -> tuple[int, dict | str]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                return resp.status, json.loads(raw)
            except json.JSONDecodeError:
                return resp.status, raw
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
        try:
            return e.code, json.loads(raw)
        except json.JSONDecodeError:
            return e.code, raw
    except urllib.error.URLError as e:
        return -1, f"URLError: {e}"


def _write_iteration_markdown(out_dir: Path, index: int, status: int, body: dict | str) -> Path:
    """将第 ``index`` 次调用的结果写入 ``{index}.md``。"""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{index}.md"
    if isinstance(body, dict) and status == 200:
        outputs = body.get("outputs")
        if isinstance(outputs, dict):
            md = outputs.get("markdown")
            if isinstance(md, str) and md.strip():
                path.write_text(md, encoding="utf-8")
                return path
    if isinstance(body, dict):
        detail = body.get("detail")
        errs = body.get("errors")
        extra = f"detail: {detail!r}\nerrors: {errs!r}\n"
    else:
        extra = repr(body)
    fallback = (
        f"# 第 {index} 次调用未得到可用 Markdown\n\n"
        f"- HTTP 状态: {status}\n\n"
        f"```\n{extra}\n```\n"
    )
    path.write_text(fallback, encoding="utf-8")
    return path


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass

    if LOOP_COUNT < 1:
        print("LOOP_COUNT 须 >= 1", file=sys.stderr)
        return 1

    
    intent =  USER_INTENT+MAIN_in or ""
    endpoint = API_BASE_URL.rstrip("/") + "/api/llm-markdown/generate"

    if not intent.strip():
        print(
            "[提示] USER_INTENT 为空：服务端将返回 400（用户意图不能为空）。",
            file=sys.stderr,
        )

    payload = {
        "intent": intent,
        "system_prompt": DEFAULT_SYSTEM_PROMPT,
        "save_artifacts": SAVE_ARTIFACTS,
        "model": MODEL,
        "temperature": TEMPERATURE,
        "top_p": TOP_P,
        "max_tokens": MAX_TOKENS,
    }

    out_dir = (OUTPUT_DIR if OUTPUT_DIR is not None else DEFAULT_MARKDOWN_OUT_DIR).resolve()

    print(f"POST {endpoint}  LOOP_COUNT={LOOP_COUNT}  SLEEP_BETWEEN_SEC={SLEEP_BETWEEN_SEC}  out_dir={out_dir}")
    for i in range(1, LOOP_COUNT + 1):
        if i > 1 and SLEEP_BETWEEN_SEC > 0:
            time.sleep(SLEEP_BETWEEN_SEC)
        t0 = time.perf_counter()
        status, body = _post_json(endpoint, payload, REQUEST_TIMEOUT_SEC)
        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        saved = _write_iteration_markdown(out_dir, i, status, body)
        if isinstance(body, dict):
            rid = body.get("request_id", "-")
            dms = body.get("duration_ms", "-")
            errs = body.get("errors") or body.get("detail")
            snippet = ""
            if status == 200 and isinstance(body.get("outputs"), dict):
                md = body["outputs"].get("markdown") or ""
                snippet = (md[:120] + "…") if len(md) > 120 else md
            print(
                f"[{i}/{LOOP_COUNT}] HTTP {status}  wall_ms={elapsed_ms}  "
                f"request_id={rid}  service_duration_ms={dms}  errors/detail={errs!r}  -> {saved}"
            )
            if snippet:
                print(f"    markdown 前缀: {snippet!r}")
        else:
            print(f"[{i}/{LOOP_COUNT}] HTTP {status}  wall_ms={elapsed_ms}  body={body!r}  -> {saved}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

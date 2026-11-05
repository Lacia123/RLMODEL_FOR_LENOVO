from __future__ import annotations

import asyncio
import logging
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

_T = TypeVar("_T")
LOGGER = logging.getLogger(__name__)


def _int_env(name: str, default: int, minimum: int = 1) -> int:
    raw = str(os.getenv(name, default)).strip()
    try:
        value = int(raw)
    except (TypeError, ValueError):
        value = default
    return max(value, minimum)


def _float_env(name: str, default: float, minimum: float = 0.0) -> float:
    raw = str(os.getenv(name, default)).strip()
    try:
        value = float(raw)
    except (TypeError, ValueError):
        value = default
    return max(value, minimum)


MAX_WORKERS = _int_env("RL_TOOLS_API_MAX_WORKERS", 4)
QUEUE_WAIT_SECONDS = _float_env("RL_TOOLS_API_QUEUE_WAIT_SECONDS", 1.0, minimum=0.1)
PROCESS_CONCURRENCY = _int_env("RL_TOOLS_API_PROCESS_CONCURRENCY", 2)
RENDER_CONCURRENCY = _int_env("RL_TOOLS_API_RENDER_CONCURRENCY", 1)
LLM_CONCURRENCY = _int_env("RL_TOOLS_API_LLM_CONCURRENCY", 1)

_HEAVY_TASK_EXECUTOR = ThreadPoolExecutor(
    max_workers=MAX_WORKERS,
    thread_name_prefix="rl-tools-api",
)
_PROCESS_SEMAPHORE = asyncio.Semaphore(PROCESS_CONCURRENCY)
_RENDER_SEMAPHORE = asyncio.Semaphore(RENDER_CONCURRENCY)
_LLM_SEMAPHORE = asyncio.Semaphore(LLM_CONCURRENCY)


async def _run_blocking(func: Callable[..., _T], /, *args, **kwargs) -> _T:
    """在专用线程池执行同步重任务，避免挤占默认线程池并拖慢健康检查。"""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_HEAVY_TASK_EXECUTOR, lambda: func(*args, **kwargs))


async def _acquire_capacity(semaphore: asyncio.Semaphore, service_name: str) -> None:
    try:
        await asyncio.wait_for(semaphore.acquire(), timeout=QUEUE_WAIT_SECONDS)
    except TimeoutError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"{service_name} 当前请求较多，请稍后重试。",
        ) from exc


async def _run_with_capacity(
    semaphore: asyncio.Semaphore,
    service_name: str,
    func: Callable[..., _T],
    /,
    *args,
    **kwargs,
) -> _T:
    await _acquire_capacity(semaphore, service_name)
    try:
        return await _run_blocking(func, *args, **kwargs)
    finally:
        semaphore.release()

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

if __package__ in {None, ""}:
    # 项目根需在 path 上（用 src.utils.*），勿把 src/utils 放首位——会遮蔽 stdlib 的 logging。
    _here = Path(__file__).resolve()
    _repo = next((p for p in _here.parents if (p / "src" / "utils" / "RL_tools").is_dir()), _here.parents[4])
    if str(_repo) not in sys.path:
        sys.path.insert(0, str(_repo))
    from src.utils.RL_tools.api.llm_markdown_service import DEFAULT_BASE_URL, DEFAULT_MODEL, DEFAULT_SYSTEM_PROMPT, generate_llm_markdown
    from src.utils.RL_tools.api.rl_render_service import list_rl_models, preload_default_rl_model, render_block_markdown
    from src.utils.RL_tools.api.schemas import (
        LLMMarkdownGenerateRequest,
        LLMMarkdownGenerateResponse,
        ProcessRequest,
        ProcessResponse,
        RenderBlocksRequest,
        RenderBlocksResponse,
    )
    from src.utils.RL_tools.api.service import process_markdown
else:
    from .llm_markdown_service import DEFAULT_BASE_URL, DEFAULT_MODEL, DEFAULT_SYSTEM_PROMPT, generate_llm_markdown
    from .rl_render_service import list_rl_models, preload_default_rl_model, render_block_markdown
    from .schemas import (
        LLMMarkdownGenerateRequest,
        LLMMarkdownGenerateResponse,
        ProcessRequest,
        ProcessResponse,
        RenderBlocksRequest,
        RenderBlocksResponse,
    )
    from .service import process_markdown


APP_DIR = Path(__file__).resolve().parent

app = FastAPI(
    title="RL_tools API",
    description="Markdown 分组流程、Step3、RL 渲染与 LLM 生成的本地可视化与 HTTP 接口。",
    version="0.1.0",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
templates = Jinja2Templates(directory=str(APP_DIR / "templates"))
app.mount("/static", StaticFiles(directory=str(APP_DIR / "static")), name="static")


def _template_response(request: Request, template_name: str, context: dict) -> HTMLResponse:
    """兼容不同 Starlette/FastAPI 版本的 TemplateResponse 签名。"""
    payload = {"request": request, **context}
    try:
        return templates.TemplateResponse(request, template_name, payload)
    except (TypeError, ValueError):
        return templates.TemplateResponse(template_name, payload)


@app.on_event("startup")
async def preload_rl_model_on_startup() -> None:
    try:
        preload_info = await _run_blocking(preload_default_rl_model)
        print(
            "[Startup] RL model ready:",
            f"path={preload_info['model_path']}",
            f"device={preload_info['device']}",
            f"cache_hit={preload_info['cache_hit']}",
        )
    except Exception as exc:
        print(f"[Startup] RL model preload skipped: {exc}")


@app.on_event("shutdown")
async def shutdown_executor() -> None:
    _HEAVY_TASK_EXECUTOR.shutdown(wait=False, cancel_futures=True)


@app.get("/", response_class=HTMLResponse, name="rl_visual_index")
async def index(request: Request) -> HTMLResponse:
    return _template_response(
        request,
        "index.html",
        {
            "title": "RL_tools Markdown Pipeline 可视化",
            "defaults": {
                "run_target": "all",
                "rule_mode": "weighted",
                "enable_step2_5": True,
                "save_artifacts": False,
                "len_tol": 100,
                "repeat_min_len": 3,
                "repeat_max_len": 15,
                "step2_repeat_len_tol": 100,
                "step2_repeat_min_len": 3,
                "step2_repeat_max_len": 15,
                "text_window": 13,
                "text_threshold": 0.001,
                "weighted_threshold": 0.001,
            },
        },
    )


@app.get("/rl-render", response_class=HTMLResponse, name="rl_visual_rl_render")
async def rl_render_page(request: Request) -> HTMLResponse:
    return _template_response(
        request,
        "rl_render.html",
        {
            "title": "RL 已分块渲染",
            "defaults": {
                "device": "auto",
                "deterministic": True,
                "seed": 0,
                "skip_illegal_in_md": True,
                "apply_image_label_fallback": True,
                "save_artifacts": False,
            },
        },
    )


@app.get("/llm-markdown", response_class=HTMLResponse, name="rl_visual_llm_markdown")
async def llm_markdown_page(request: Request) -> HTMLResponse:
    return _template_response(
        request,
        "llm_markdown.html",
        {
            "title": "Qwen Markdown 生成",
            "defaults": {
                "model": os.getenv("TOOLS2_LLM_DEFAULT_MODEL", DEFAULT_MODEL),
                "temperature": 0.7,
                "top_p": 0.95,
                "max_tokens": 5000,
                "save_artifacts": False,
                "system_prompt": DEFAULT_SYSTEM_PROMPT,
                "base_url": os.getenv("TOOLS2_LLM_BASE_URL", DEFAULT_BASE_URL),
            },
        },
    )


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/rl-models")
async def rl_models() -> dict:
    try:
        return await _run_blocking(list_rl_models)
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/process", response_model=ProcessResponse)
async def process_api(payload: ProcessRequest) -> ProcessResponse:
    try:
        return await _run_with_capacity(_PROCESS_SEMAPHORE, "Markdown pipeline", process_markdown, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/render-blocks", response_model=RenderBlocksResponse)
async def render_blocks_api(payload: RenderBlocksRequest) -> RenderBlocksResponse:
    try:
        return await _run_with_capacity(_RENDER_SEMAPHORE, "RL render", render_block_markdown, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/llm-markdown/generate", response_model=LLMMarkdownGenerateResponse)
async def llm_markdown_generate_api(payload: LLMMarkdownGenerateRequest) -> LLMMarkdownGenerateResponse:
    try:
        return await _run_with_capacity(_LLM_SEMAPHORE, "LLM Markdown", generate_llm_markdown, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    LOGGER.exception("Unhandled exception on RL_tools API: path=%s", request.url.path, exc_info=exc)
    return JSONResponse(status_code=500, content={"detail": "服务内部异常，请检查服务日志。"})


def main() -> None:
    import uvicorn

    host = os.getenv("TOOLS2_API_HOST", "127.0.0.1")
    port = int(os.getenv("TOOLS2_API_PORT", "8000"))
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    main()

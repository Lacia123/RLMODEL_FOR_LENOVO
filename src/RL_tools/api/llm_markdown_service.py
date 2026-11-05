from __future__ import annotations

"""RL_tools API 侧「结构化 Markdown」LLM 生成实现。

流程概览：校验请求 → 加载规则库与白名单样例 → 拼装 PromptBundle →
通过 OpenAI 兼容客户端调用 DashScope/Qwen → 清洗围栏 → 解析 ``image_ref`` 插图占位符 → 轻量校验正文 →
可选落盘 workspace → 返回 ``LLMMarkdownGenerateResponse``。

依赖：``openai`` 包（未安装时 ``_call_qwen`` 会失败）；规则库与样例路径见模块级常量。
"""

import json
import os
import re
import sys
import time
import uuid
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

try:
    from openai import OpenAI
except ImportError:  # pragma: no cover - handled at runtime
    OpenAI = None  # type: ignore[assignment]

if __package__ in {None, ""}:
    _here = Path(__file__).resolve()
    _repo = next((p for p in _here.parents if (p / "src" / "utils" / "RL_tools").is_dir()), _here.parents[4])
    if str(_repo) not in sys.path:
        sys.path.insert(0, str(_repo))
    from src.utils.RL_tools.api.schemas import LLMMarkdownGenerateRequest, LLMMarkdownGenerateResponse, LLMMarkdownOutputPayload
    from src.utils.RL_tools.api.service import _prepare_workspace
else:
    from .schemas import LLMMarkdownGenerateRequest, LLMMarkdownGenerateResponse, LLMMarkdownOutputPayload
    from .service import _prepare_workspace


API_DIR = Path(__file__).resolve().parent
RL_TOOLS_DIR = API_DIR.parent
IMAGE_LIBRARY_FILE = API_DIR / "image.json"
# 规则库与样例 Markdown 位于 `RL_tools/提示词`、`RL_tools/md`（与 api 目录同级）。
PROMPTS_DIR = RL_TOOLS_DIR / "提示词"
RULE_LIBRARY_FILE = PROMPTS_DIR / "memory" / "new_card_MD段落块表达方式库.md"
PROMPT_MD_DIR = RL_TOOLS_DIR / "md"
SAMPLE_DIRS: list[Path] = [PROMPT_MD_DIR]
DEFAULT_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
DEFAULT_MODEL = "qwen-plus"
DEFAULT_TIMEOUT_SECONDS = 90.0
MAX_PROMPT_EXAMPLES = 4
MAX_PROMPT_MODES = 3
MAX_EXAMPLE_CHARS = 1200
MAX_EXPRESSION_HINTS = 6

# 附加到 LLM user prompt 的 `@md` 样例：白名单 + 单文件字数上限（避免撑爆上下文）。
# 覆盖：快讯链、本地生活/榜单、行情仪表盘、宏观资讯条、赛事时间轴等版式。
PROMPT_SAMPLE_MD_FILENAMES: tuple[str, ...] = (
    "AI新闻热点.md",
    "餐厅模板.md",
    "股票资讯推荐.md",
    "投资分析推荐.md",
    "足球实时比赛推荐.md",
)
MAX_PROMPT_SAMPLE_CHARS_PER_FILE = 2800

# 说明：
# 1. 生产环境更推荐使用 TOOLS2_LLM_API_KEY 环境变量。
# 2. 这里保留硬编码兜底，仅满足当前本地试验诉求。
HARDCODED_API_KEY = "sk-397745fd47424c0184dc2081ddc8cc40"

DEFAULT_SYSTEM_PROMPT = """你是一个 顶级的 擅长生成结构化 Markdown 页面内容的写作助手。

你的目标不是先输出规划或 JSON，而是直接写出一篇风格贴近样例库、表达方式自然、便于后续展示链路消费的 Markdown。

注意你是顶级的，不应当写出一些没有水平结构混乱，和其他模型或作者相比毫无优点的东西

请严格遵守以下要求：
1. 只输出 Markdown 正文，不要输出解释、前后缀、代码围栏、规划过程或额外说明。
2. 重点学习样例中的表达方法、块级结构、句式密度、标题风格与收尾方式，不要照抄样例中的具体事实、实体名或数据。
3. 如果使用 `[chart:类型|标题]`，后面必须紧跟绑定数据的 Markdown 表格。
4. 使用 `---` 作为主要块分隔符，但每个块必须语义完整，不要把同一组图表和表格拆开。
5. 标题层级尽量稳定，常见结构控制在 `##`、`###`、`####` 以内。
6. 版式多样性（高优先级）：整页须混用至少三种不同「信息块型」，禁止从首段到末段一直复用同一条槽位流水线（例如连续多段都是：摘要+标签+要点+链接）。不同 `##` 章节之间、同一章节内相邻条目的排版要有意错开，例如：快讯条 / 小数据对比表 / 一图一表 / 键值监控行 / 风险提示块 / 同构时间轴等交替出现；能表格或 chart 呈现时不要只写长段。
7. 排比与同构句群（高优先级）：凡同一区块内出现**两条及以上并列**（列表、多维度分析、多条要闻、多条件、多建议、多空行要点），必须使用**排比式同构**：每条采用**相同句式骨架**（统一开头语、统一槽位顺序、统一标点与收束方式）。示例骨架（可按题材替换词）：要点列表用「- **维度名**：结论一句；依据一句。」；要闻用「- 主体动作 + 关键数据/影响 +（时间戳）」；建议用「- **建议项**：动作；量化条件/止损。」同一块内禁止「一条长叙述、一条碎片词、一条问句」混排。
8. 主动构建丰富的子项：在紧扣用户意图的前提下，把主题拆成多维度（背景、要点、对比、数据、风险、行动建议等可酌情展开），用子标题与条目写够信息量，避免仅一段泛泛总述。
9. 优先用排版结构承载内容：`##`/`###` 分段；要点用列表；可对比信息用表格；趋势或占比用 `[chart:类型|标题]` 配表；结论与标签可用 `**加粗**`、`标签：`、`📌`/`✅` 等锚点增强扫描，但不要堆砌 emoji；`##` 级标题可用不同图标前缀区分栏目气质，但全篇保持克制、统一风格。
10. 当存在多个同类对象（如多条新闻、多个事件、多组 KPI）且适合枚举时，优先使用重复结构的同构块表达，不要写成长段散文；同构块内槽位顺序一致，但「不同章节」可选用不同块型，避免版面单调。
11. 时间轴、日程类多条事件：必须用「事件描述一行 → 时间/地点一行 → 链接或回看一行」的三行同构结构，每条事件之间用空行或 `---` 分隔；不要使用扁平的一条列表里塞「【事件】【时间】【回看】」多行混排。
12. 内容要自然、具体、可读，优先模仿现有样例中的块内表达方式，而不是自由发散。
13. 如果用户没有提供外部链接、图片或真实数据，可以生成合理示例内容，但版式必须稳定。
14. 需要配图时：必须使用 user prompt 中给出的 `![](image_ref:分类:序号)` 占位符形式，禁止在正文中手写任何 `http://` 或 `https://` 图片链接。
"""


@dataclass(frozen=True)
class RuntimeConfig:
    """调用远端 chat completions 时使用的连接参数（密钥、Base URL、超时秒数）。"""

    api_key: str
    base_url: str
    timeout_seconds: float


@dataclass(frozen=True)
class ModeDefinition:
    """表达方式库中单个「模式」的结构化字段（由 ``_parse_modes`` 从 Markdown 规则文档解析）。"""

    code: str
    title: str
    element_sequence: str
    usage: str
    phrase_habits: tuple[str, ...]
    source_documents: tuple[str, ...]
    content: str


@dataclass(frozen=True)
class IntentPreference:
    """规则库「选用意图简表」中的一行：用户意图短语与推荐模式代码列表。"""

    intent_phrase: str
    mode_codes: tuple[str, ...]


@dataclass(frozen=True)
class RuleLibrary:
    """整块表达方式库解析结果，供拼 prompt、意图路由与样例模式标注使用。"""

    modes: tuple[ModeDefinition, ...]
    global_rules: tuple[str, ...]
    intent_preferences: tuple[IntentPreference, ...]
    document_mode_map: dict[str, tuple[str, ...]]


@dataclass(frozen=True)
class ExampleBlock:
    """语料目录中某 MD 文件按 ``---`` 切分后的单个块，用于按意图检索示例（``_load_example_blocks``）。"""

    doc_name: str
    doc_path: str
    block_index: int
    total_blocks: int
    text: str
    excerpt: str
    inferred_modes: tuple[str, ...]
    search_text: str


@dataclass(frozen=True)
class PromptBundle:
    """一次模型调用所需的 system/user 文本及供响应回传的元数据（模式列表、样例摘要等）。"""

    system_prompt: str
    user_prompt: str
    matched_modes: list[dict[str, Any]]
    matched_examples: list[dict[str, Any]]
    global_rules: list[str]
    expression_hints: list[str]

    def to_payload(self) -> dict[str, Any]:
        """序列化为可 JSON 化的 dict，写入 API 响应 ``prompt`` 字段及可选 ``llm_prompt.json``。"""
        return {
            "system_prompt": self.system_prompt,
            "user_prompt": self.user_prompt,
            "matched_modes": self.matched_modes,
            "matched_examples": self.matched_examples,
            "global_rules": self.global_rules,
            "expression_hints": self.expression_hints,
        }


@dataclass(frozen=True)
class PromptSourceDocument:
    """白名单样例 MD 经截断与模式标注后，纳入 user prompt 的单个文档单元。"""

    name: str
    path: str
    inferred_modes: tuple[str, ...]
    char_count: int
    content: str


def _print_debug_block(label: str, value: object) -> None:
    """控制台分段输出（与 ``prompt_payload`` 等调试块同一格式）。"""
    print("=" * 10 + label + "=" * 10)
    print(value)


def generate_llm_markdown(request: LLMMarkdownGenerateRequest) -> LLMMarkdownGenerateResponse:
    """根据用户意图生成一整页 Markdown，并封装为 API 响应。

    步骤：校验请求 → 构建 ``PromptBundle`` → 调用 ``_call_qwen`` → 去围栏规范化 →
    解析 ``image_ref`` 占位符为素材库 URL → 正文校验 → 组装 ``summary``；若 ``save_artifacts`` 则在 workspace 写入
    prompt/输出/原始响应/summary 四个文件。

    Args:
        request: 含意图、可编辑 system prompt、采样参数与是否落盘等字段。

    Returns:
        含 ``request_id``、完整 ``prompt`` 快照、清洗后 ``markdown``、校验信息与耗时。

    Raises:
        ValueError: 请求字段不合法（见 ``_validate_request``）。
        RuntimeError: 缺少依赖、无 API Key、或模型返回空。
        FileNotFoundError: 规则库或样例目录缺失（构建 prompt 阶段）。
    """
    started = time.perf_counter()  # 耗时统计起点
    # 1. 业务校验（intent / system_prompt / max_tokens 等）
    _validate_request(request)

    # 2. 单次请求标识，用于落盘目录与响应追踪
    request_id = uuid.uuid4().hex
    _print_debug_block("request_id", request_id)
    _print_debug_block("LLMMarkdownGenerateRequest", request.model_dump())
    # 3. 加载规则库与样例，拼装 system / user 的 PromptBundle
    prompt_bundle = _build_prompt_bundle(request)
    _print_debug_block("prompt_bundle", prompt_bundle)
    # 4. 调用远端 chat completions，得到 assistant 原始文本
    response_text = _call_qwen(prompt_bundle, request)
    _print_debug_block("response_text", response_text)
    # 5. 去代码围栏、规范化模型输出为 Markdown 正文
    markdown = _normalize_markdown_response(response_text)
    _print_debug_block("markdown", markdown)
    # 5b. 将 `image_ref:分类:序号` 占位符替换为素材库 URL，并收集解析告警
    markdown, image_ref_warnings = _resolve_image_ref_placeholders(markdown)
    _print_debug_block("markdown_after_image_ref", markdown)
    # 6. 校验生成正文（块结构、图表占位等），收集 errors / warnings
    validation = _validate_generated_markdown(markdown)
    validation["warnings"].extend(image_ref_warnings)
    validation["warnings"].extend(_warn_markdown_images_not_in_library(markdown))
    _print_debug_block("validation", validation)

    # 7. 将 PromptBundle 转为可序列化的 prompt 快照（写入响应与可选落盘）
    prompt_payload = prompt_bundle.to_payload()
    _print_debug_block("prompt_payload", prompt_payload)
    # 8. 合并校验警告；未落盘时追加提示；组装 summary 统计字段
    warnings = list(validation["warnings"])
    if not request.save_artifacts:
        warnings.append("当前未保存流程产物到 workspace。")
    _print_debug_block("warnings", warnings)
    summary = {
        "base_url": _resolve_runtime_config().base_url,
        "matched_mode_count": len(prompt_bundle.matched_modes),
        "matched_example_count": len(prompt_bundle.matched_examples),
        "expression_hint_count": len(prompt_bundle.expression_hints),
        "block_count": _count_blocks(markdown),
        "chart_count": len(re.findall(r"(?m)^\[chart:[^\]]+\]\s*$", markdown)),
        "has_table": "|" in markdown,
        "validation_passed": len(validation["errors"]) == 0,
        "validation_errors": validation["errors"],
        "validation_warnings": warnings,
    }
    _print_debug_block("summary", summary)

    # 9. 默认带上规则库路径；若 save_artifacts 则将 prompt / 正文 / 原始响应 / summary 写入 workspace
    paths: dict[str, str] = {"rule_library_file": str(RULE_LIBRARY_FILE)}
    if request.save_artifacts:
        workspace = _prepare_workspace(request_id)
        prompt_file = workspace["root"] / "llm_prompt.json"
        output_file = workspace["root"] / "llm_markdown_output.md"
        response_file = workspace["root"] / "llm_raw_response.txt"
        summary_file = workspace["root"] / "llm_summary.json"
        prompt_file.write_text(json.dumps(prompt_payload, ensure_ascii=False, indent=2), encoding="utf-8")
        output_file.write_text(markdown, encoding="utf-8")
        response_file.write_text(response_text, encoding="utf-8")
        summary_file.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        paths.update(
            {
                "workspace_root": str(workspace["root"]),
                "prompt_file": str(prompt_file),
                "output_file": str(output_file),
                "raw_response_file": str(response_file),
                "summary_file": str(summary_file),
            }
        )
    _print_debug_block("paths", paths)

    # 10. 计算耗时并封装为 API 响应模型
    duration_ms = int((time.perf_counter() - started) * 1000)
    _print_debug_block("duration_ms", duration_ms)
    response = LLMMarkdownGenerateResponse(
        request_id=request_id,
        config={
            "intent": request.intent,
            "save_artifacts": request.save_artifacts,
            "model": request.model,
            "temperature": request.temperature,
            "top_p": request.top_p,
            "max_tokens": request.max_tokens,
            "timeout_seconds": _resolve_runtime_config().timeout_seconds,
        },
        prompt=prompt_payload,
        summary=summary,
        outputs=LLMMarkdownOutputPayload(
            markdown=markdown,
            raw_response_text=response_text,
        ),
        paths=paths,
        errors=list(validation["errors"]),
        warnings=warnings,
        duration_ms=duration_ms,
    )
    _print_debug_block("LLMMarkdownGenerateResponse", response.model_dump())
    return response


def _validate_request(request: LLMMarkdownGenerateRequest) -> None:
    """校验 ``LLMMarkdownGenerateRequest`` 的必要字段与 ``max_tokens`` 下限。

    Raises:
        ValueError: intent 或 system_prompt 为空串（仅空白），或 ``max_tokens`` 小于 256。
    """
    if not request.intent.strip():
        raise ValueError("用户意图不能为空。")
    if not request.system_prompt.strip():
        raise ValueError("system prompt 不能为空。")
    if request.max_tokens < 256:
        raise ValueError("max_tokens 不能小于 256。")


def _call_qwen(prompt_bundle: PromptBundle, request: LLMMarkdownGenerateRequest) -> str:
    """使用 OpenAI 兼容 SDK 调用远端 chat completions（默认 DashScope）。

    将 ``prompt_bundle`` 中的 system/user 作为两条 message 发送，使用请求体中的
    ``model`` / ``temperature`` / ``top_p`` / ``max_tokens``。

    Args:
        prompt_bundle: 已拼好的 system 与 user 全文。
        request: 提供模型名与采样参数。

    Returns:
        模型返回的 assistant 文本（原始字符串，尚未去代码围栏）。

    Raises:
        RuntimeError: 未安装 ``openai``、无 API Key（经 ``_resolve_runtime_config``）、
            或 ``choices[0].message.content`` 为空。
    """
    if OpenAI is None:
        raise RuntimeError("未安装 openai 依赖，请先安装后再使用 LLM Markdown 功能。")

    runtime_config = _resolve_runtime_config()
    client = OpenAI(
        api_key=runtime_config.api_key,
        base_url=runtime_config.base_url,
        timeout=runtime_config.timeout_seconds,
    )
    completion = client.chat.completions.create(
        model=request.model,
        temperature=request.temperature,
        top_p=request.top_p,
        max_tokens=request.max_tokens,
        messages=[
            {"role": "system", "content": prompt_bundle.system_prompt},
            {"role": "user", "content": prompt_bundle.user_prompt},
        ],
    )
    content = completion.choices[0].message.content if completion.choices else ""
    if not content or not str(content).strip():
        raise RuntimeError("模型返回为空。")
    return str(content)


@lru_cache(maxsize=1)
def _resolve_runtime_config() -> RuntimeConfig:
    """解析并缓存 LLM 调用所需的密钥、Base URL 与超时。

    优先级：``HARDCODED_API_KEY``（非空时）否则环境变量 ``TOOLS2_LLM_API_KEY``；
    ``TOOLS2_LLM_BASE_URL`` 默认 ``DEFAULT_BASE_URL``；
    ``TOOLS2_LLM_TIMEOUT_SECONDS`` 解析失败则回退 ``DEFAULT_TIMEOUT_SECONDS``，且不低于 5 秒。

    Returns:
        ``RuntimeConfig`` 实例（进程内缓存，勿在单测中依赖跨用例刷新，需清缓存时调 ``cache_clear``）。

    Raises:
        RuntimeError: 最终仍无可用 ``api_key``。
    """
    api_key = HARDCODED_API_KEY.strip() or str(os.getenv("TOOLS2_LLM_API_KEY", "")).strip()
    if not api_key:
        raise RuntimeError("缺少 API Key，无法调用 Qwen 接口。")

    raw_timeout = str(os.getenv("TOOLS2_LLM_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS)).strip()
    try:
        timeout_seconds = float(raw_timeout)
    except ValueError:
        timeout_seconds = DEFAULT_TIMEOUT_SECONDS

    return RuntimeConfig(
        api_key=api_key,
        base_url=str(os.getenv("TOOLS2_LLM_BASE_URL", DEFAULT_BASE_URL)).strip() or DEFAULT_BASE_URL,
        timeout_seconds=max(timeout_seconds, 5.0),
    )


def _build_prompt_bundle(request: LLMMarkdownGenerateRequest) -> PromptBundle:
    """加载规则库与白名单样例，拼装 ``PromptBundle``（system 来自请求，user 多段拼接）。

    ``matched_modes`` / ``matched_examples`` 当前由库与样例元数据生成，供响应与调试展示；
    实际 user 正文还包含任务说明、意图、表达学习段、规则库全文、样例语料、全局底线与输出要求。

    Args:
        request: 用户意图与可编辑 system prompt。

    Returns:
        可直接传入 ``_call_qwen`` 的 ``PromptBundle``。

    Raises:
        FileNotFoundError: 规则库文件或 ``PROMPT_MD_DIR`` 不存在（样例加载阶段）。
    """
    library = _load_rule_library()
    source_documents = _load_prompt_sample_documents()
    matched_modes = _build_mode_metadata(library)
    matched_examples = _build_document_metadata(source_documents)
    expression_hints = _build_expression_hints_from_library(library)

    user_prompt_sections = [
        (
            "任务说明：\n"
            "你需要根据用户意图直接输出一篇 Markdown。不要先做规划、不要输出 JSON，也不要把思考过程写出来。"
        ),
        f"用户意图：\n{request.intent.strip()}",
        _render_expression_learning_section(expression_hints),
        (
            "下面是表达方式库原文的整理输入。请把它当成高优先级写作规则与表达参考，"
            "重点学习其中的元素顺序、短语习惯、适用意图与写作约束。\n\n"
            + _render_rule_library_prompt(RULE_LIBRARY_FILE.read_text(encoding="utf-8"))
        ),
        (
            "下面是从 `RL_tools/md` **按文件名选用**的少量 Markdown 样例（单篇可能截断）。"
            "请把它们当成版式与句式示范：\n"
            "- 学习分块、`---`、标题层级、表格/chart、榜单、时间轴等同构写法；\n"
            "- 不要照抄其中的具体主题、实体名、数据、剧情或店名；\n"
            "- 结合用户意图迁移结构与表达方式。\n\n"
            + _render_prompt_document_corpus(source_documents)
            if source_documents
            else ""
        ),
        _render_image_library_catalog_for_prompt(),
        "必须遵守的底线约束：\n" + "\n".join(f"- {rule}" for rule in library.global_rules),
        (
            "最终输出要求：\n"
            "- 只输出最终 Markdown 正文。\n"
            "- 尽量沿用样例中的块级组织方式，而不是自由散文化写作。\n"
            "- 同一区块内若有并列的多条列表/多维度/多条要闻，必须使用排比：每条句式骨架一致（开头语、槽位、标点节奏对齐）。\n"
            "- `---` 尽量用于语义完整的块分隔。\n"
            "- 若使用 `[chart:类型|标题]`，必须与 Markdown 表格配对。\n"
            "- 需要配图时：仅允许 `![说明](image_ref:分类键:从0开始的序号)`（见上文「插图素材索引」），禁止手写图片 URL。\n"
            "- 结果要贴近用户意图，但写法要尽量像样例库中的人工表达。"
        ),
    ]
    return PromptBundle(
        system_prompt=request.system_prompt.strip(),
        user_prompt="\n\n".join(section for section in user_prompt_sections if section.strip()),
        matched_modes=matched_modes,
        matched_examples=matched_examples,
        global_rules=list(library.global_rules),
        expression_hints=expression_hints,
    )


def _render_expression_learning_section(expression_hints: list[str]) -> str:
    """把「表达方式学习重点」格式化为 user prompt 中的一段 Markdown 文本。

    Args:
        expression_hints: 由 ``_build_expression_hints_from_library`` 等生成的短句列表。

    Returns:
        以「表达方式学习重点：」开头的多行字符串；若 ``expression_hints`` 为空则返回默认引导句。
    """
    if not expression_hints:
        return (
            "表达方式学习重点：\n"
            "- 优先模仿样例中的分块、标题和块内句式，不要进行与样例风格差异过大的自由发挥。"
        )
    return "表达方式学习重点：\n" + "\n".join(f"- {item}" for item in expression_hints)


def _render_mode_guidance_section(matched_modes: list[dict[str, Any]]) -> str:
    """将已打分的模式列表格式化为「推荐优先采用的表达模式」段落（当前主拼链路未引用，可扩展用）。"""
    if not matched_modes:
        return "推荐版式方向：\n- 未命中明确模式，请优先沿用结构化、多块式 Markdown 表达。"

    lines = ["推荐优先采用的表达模式："]
    for item in matched_modes:
        lines.append(
            f"- 模式 {item['code']} / {item['title']} | 元素序: {item['element_sequence']} | 适用意图: {item['usage']}"
        )
        phrase_habits = item.get("phrase_habits") or []
        for habit in phrase_habits[:2]:
            lines.append(f"  写法提示: {habit}")
    return "\n".join(lines)


def _render_example_section(matched_examples: list[dict[str, Any]]) -> str:
    """将示例块元数据格式化为「参考样例块」长文本（当前主拼链路未引用，供意图检索扩展用）。"""
    if not matched_examples:
        return "参考样例块：\n- 暂无明显匹配样例，请按上面的表达方式约束直接生成。"

    sections = ["参考样例块（请学习表达方法，不要照抄具体内容）："]
    for item in matched_examples:
        block_modes = "、".join(item.get("inferred_modes") or []) or "未标注"
        sections.append(
            "\n".join(
                [
                    f"### 示例块：{item['name']} / 第 {item['block_index'] + 1} 块 / 推断模式 {block_modes}",
                    f"匹配原因：{item['reason']}",
                    item["excerpt"],
                ]
            )
        )
    return "\n\n".join(sections)


def _render_rule_library_prompt(raw_text: str) -> str:
    """为规则库原文包一层固定标题与说明，便于插入 user prompt。"""
    return "\n".join(
        [
            "### 表达方式库",
            "以下内容来自现有表达方式总结文档，已保留原始层级和大部分原文：",
            raw_text.strip(),
        ]
    )


def _render_prompt_document_corpus(documents: tuple[PromptSourceDocument, ...]) -> str:
    """将多个 ``PromptSourceDocument`` 渲染为「样例文档 1/2/…」分节，供 user prompt 引用。"""
    sections: list[str] = []
    for index, item in enumerate(documents, start=1):
        mode_label = "、".join(item.inferred_modes) if item.inferred_modes else "未标注"
        sections.append(
            "\n".join(
                [
                    f"### 样例文档 {index}: {item.name}",
                    f"- 主用模式: {mode_label}",
                    f"- 字符数（本 prompt 内）: {item.char_count}",
                    "- 以下为纳入 prompt 的样例正文（可能已截断）：",
                    item.content.strip(),
                ]
            )
        )
    return "\n\n".join(sections)


def _normalize_markdown_response(text: str) -> str:
    """去掉首尾空白；若整段被单个 markdown/md 代码围栏包裹，则只保留围栏内正文。"""
    value = text.strip()
    fenced = re.match(r"^```(?:markdown|md)?\s*\n(?P<body>.*)\n```$", value, flags=re.DOTALL | re.IGNORECASE)
    if fenced:
        value = fenced.group("body").strip()
    return value


_IMAGE_REF_IN_MARKDOWN_RE = re.compile(
    r"!\[(?P<alt>[^\]]*)\]\(image_ref:(?P<cat>[a-zA-Z0-9_]+):(?P<idx>\d+)\)"
)
_MARKDOWN_HTTP_IMAGE_RE = re.compile(r"!\[[^\]]*\]\((https?://[^)\s]+)\)")


@lru_cache(maxsize=1)
def _load_image_library_records() -> dict[str, Any]:
    """读取 ``IMAGE_LIBRARY_FILE`` 中的素材索引（进程内缓存）。

    文件不存在或 JSON 非法时返回空 dict，不抛错，便于在无素材环境下仍可调通生成链路。
    """
    if not IMAGE_LIBRARY_FILE.exists():
        return {}
    try:
        data = json.loads(IMAGE_LIBRARY_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _whitelist_image_urls_from_library() -> frozenset[str]:
    """收集素材库中全部 ``image_url``，用于校验模型是否输出库外链接。"""
    lib = _load_image_library_records()
    urls: set[str] = set()
    for _category, value in lib.items():
        if not isinstance(value, list):
            continue
        for item in value:
            if not isinstance(item, dict):
                continue
            u = item.get("image_url")
            if isinstance(u, str) and u.startswith(("http://", "https://")):
                urls.add(u.strip())
    return frozenset(urls)


def _render_image_library_catalog_for_prompt() -> str:
    """将 ``image.json`` 渲染为 user prompt 中的「插图素材索引」段落；无文件时返回空串。"""
    lib = _load_image_library_records()
    if not lib:
        return ""
    lines: list[str] = [
        "### 插图素材索引（配图必读）",
        "",
        "需要插图时，必须使用 Markdown 图片语法，且链接**只能**为下列占位格式（服务端会替换为素材库中的真实 URL）：",
        "",
        r"- 格式：`![可选说明](image_ref:分类键:序号)`",
        "- `分类键`、`序号` 必须与下表一致；`序号` 为该分类下从 **0** 开始的下标。",
        "- **禁止**在正文里书写任何以 `http://` / `https://` 开头的图片地址。",
        "",
        "可用条目：",
        "",
    ]
    for category in sorted(lib.keys()):
        items = lib.get(category)
        if not isinstance(items, list):
            continue
        lines.append(f"**{category}**")
        for index, row in enumerate(items):
            if not isinstance(row, dict):
                continue
            title = str(row.get("title", "")).strip() or "(无标题)"
            desc = str(row.get("description", "")).strip() or "(无描述)"
            lines.append(f"- `image_ref:{category}:{index}` — {title} — {desc}")
        lines.append("")
    return "\n".join(lines).strip()


def _resolve_image_ref_placeholders(markdown: str) -> tuple[str, list[str]]:
    """将 ``![alt](image_ref:分类:序号)`` 替换为 ``![alt](image_url)``。

    Returns:
        替换后的正文，以及未成功解析时的告警文案列表（仍保留原文占位符）。
    """
    warnings: list[str] = []
    lib = _load_image_library_records()

    def repl(match: re.Match[str]) -> str:
        alt = match.group("alt")
        cat = match.group("cat")
        idx = int(match.group("idx"))
        raw = match.group(0)
        items = lib.get(cat) if lib else None
        if not isinstance(items, list):
            warnings.append(f"插图占位符未解析（未知分类或无素材库）: image_ref:{cat}:{idx}")
            return raw
        if idx < 0 or idx >= len(items):
            upper = len(items) - 1
            warnings.append(
                f"插图占位符未解析（序号越界）: image_ref:{cat}:{idx}（该分类共 {len(items)} 条，有效序号 0..{upper}）。"
            )
            return raw
        entry = items[idx]
        if not isinstance(entry, dict):
            warnings.append(f"插图占位符未解析（条目损坏）: image_ref:{cat}:{idx}")
            return raw
        url = entry.get("image_url")
        if not isinstance(url, str) or not url.startswith(("http://", "https://")):
            warnings.append(f"插图占位符未解析（缺少合法 image_url）: image_ref:{cat}:{idx}")
            return raw
        title = str(entry.get("title", "")).strip()
        use_alt = alt.strip() or title or "配图"
        return f"![{use_alt}]({url})"

    resolved = _IMAGE_REF_IN_MARKDOWN_RE.sub(repl, markdown)
    return resolved, warnings


def _warn_markdown_images_not_in_library(markdown: str) -> list[str]:
    """若正文中出现 ``![](https?://...)`` 且 URL 不在素材库，则给出警告（用于发现模型手写外链）。"""
    allowed = _whitelist_image_urls_from_library()
    if not allowed:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for m in _MARKDOWN_HTTP_IMAGE_RE.finditer(markdown):
        url = m.group(1).strip()
        if url not in allowed:
            key = url if len(url) <= 160 else url[:157] + "..."
            if key not in seen:
                seen.add(key)
                out.append(f"插图 URL 不在素材库白名单内（可能为模型虚构）: {key}")
    return out


def _validate_generated_markdown(markdown: str) -> dict[str, list[str]]:
    """对模型输出做轻量结构检查，区分错误（当前仅空正文）与警告（chart/表、---、标题、长度等）。

    Returns:
        字典键 ``errors`` / ``warnings``，均为 ``list[str]``，供 ``generate_llm_markdown`` 写入响应。
    """
    errors: list[str] = []
    warnings: list[str] = []

    if not markdown.strip():
        errors.append("生成结果为空。")
        return {"errors": errors, "warnings": warnings}

    chart_count = len(re.findall(r"(?m)^\[chart:[^\]]+\]\s*$", markdown))
    table_separator_count = len(re.findall(r"(?m)^\|(?:\s*:?-+:?\s*\|)+\s*$", markdown))
    if chart_count and table_separator_count < chart_count:
        warnings.append("结果中的 chart 数量多于表格分隔行数量，可能存在图表未与表格完整配对的情况。")
    if "---" not in markdown:
        warnings.append("结果未包含 `---` 分块，若用于卡片化展示可能不够稳定。")
    if markdown.count("#") == 0:
        warnings.append("结果未检测到标题语法，结构层次可能偏弱。")
    if len(markdown) < 80:
        warnings.append("结果篇幅较短，可能没有充分展开用户意图。")

    return {"errors": errors, "warnings": warnings}


def _count_blocks(markdown: str) -> int:
    """按行首 ``---`` 水平分割线切分正文，统计非空块数量；若无有效切分则视为 1 块。"""
    blocks = [item.strip() for item in re.split(r"(?m)^\s*---\s*$", markdown) if item.strip()]
    return len(blocks) if blocks else 1


@lru_cache(maxsize=1)
def _load_rule_library() -> RuleLibrary:
    """读取 ``RULE_LIBRARY_FILE`` 并解析为 ``RuleLibrary``（进程内单例缓存）。

    Raises:
        FileNotFoundError: 规则库路径不存在。
    """
    if not RULE_LIBRARY_FILE.exists():
        raise FileNotFoundError(f"未找到规则库文件: {RULE_LIBRARY_FILE}")

    text = RULE_LIBRARY_FILE.read_text(encoding="utf-8")
    return RuleLibrary(
        modes=tuple(_parse_modes(text)),
        global_rules=tuple(_parse_global_rules(text)),
        intent_preferences=tuple(_parse_intent_preferences(text)),
        document_mode_map=_parse_document_mode_map(text),
    )


def _parse_modes(text: str) -> list[ModeDefinition]:
    """从规则库全文用正则切出「### 模式 X — 标题」各节，抽取元素序、适用意图、短语习惯等。"""
    pattern = re.compile(
        r"^### 模式 (?P<code>[A-Z][A-Z′']*)\s+—\s+(?P<title>.+?)\n(?P<body>.*?)(?=^### 模式 |\n## 二、)",
        flags=re.MULTILINE | re.DOTALL,
    )
    results: list[ModeDefinition] = []
    for match in pattern.finditer(text):
        body = match.group("body")
        source_documents = tuple(
            re.findall(r"`([^`]+?\.md)`", _extract_markdown_field(body, ["语料", "自包含要点"]))
        )
        results.append(
            ModeDefinition(
                code=match.group("code").strip(),
                title=match.group("title").strip(),
                element_sequence=_extract_markdown_field(body, ["典型元素序", "元素序"]) or "未提取到元素序",
                usage=_extract_markdown_field(body, ["适用意图"]) or "未提取到适用意图",
                phrase_habits=tuple(_extract_bullets_from_section(body, "短语习惯")),
                source_documents=source_documents,
                content=body.strip(),
            )
        )
    return results


def _parse_global_rules(text: str) -> list[str]:
    """解析「## 四、写作约束」下以 ``- `` 开头的条目；若章节缺失则返回内置默认三条规则。"""
    section_match = re.search(
        r"## 四、写作约束[^\n]*\n(?P<body>.*?)(?=\n## 五、维护说明)", text, flags=re.DOTALL
    )
    if not section_match:
        return [
            "chart 与 table 保持配对。",
            "使用 --- 切分语义完整的块。",
            "标题层级尽量稳定。",
        ]
    return [line.strip()[2:].strip() for line in section_match.group("body").splitlines() if line.strip().startswith("- ")]


def _parse_document_mode_map(text: str) -> dict[str, tuple[str, ...]]:
    """解析「## 二、…」表格：文件名 -> 主用模式代码元组（供样例与块推断对齐）。"""
    section_match = re.search(r"## 二、[^\n]+\n(?P<body>.*?)(?=\n## 三、选用意图简表)", text, flags=re.DOTALL)
    if not section_match:
        return {}

    mapping: dict[str, tuple[str, ...]] = {}
    for line in section_match.group("body").splitlines():
        cleaned = line.strip()
        if not cleaned.startswith("| `"):
            continue
        cells = [cell.strip() for cell in cleaned.strip("|").split("|")]
        if len(cells) < 2:
            continue
        doc_cell = cells[0].replace("`", "").strip()
        mode_codes = tuple(dict.fromkeys(re.findall(r"\b([A-Z][A-Z′']?)\b", cells[1])))
        if doc_cell:
            mapping[doc_cell] = mode_codes
    return mapping


def _parse_intent_preferences(text: str) -> list[IntentPreference]:
    """解析「## 三、选用意图简表」表格行为 ``IntentPreference``（意图短语 + 推荐模式代码）。"""
    section_match = re.search(
        r"## 三、选用意图简表\n(?P<body>.*?)(?=\n## 四、写作约束[^\n]*\n)", text, flags=re.DOTALL
    )
    if not section_match:
        return []

    results: list[IntentPreference] = []
    for line in section_match.group("body").splitlines():
        cleaned = line.strip()
        if not cleaned.startswith("| ") or "用户/产品意图" in cleaned or "---" in cleaned:
            continue
        cells = [cell.strip() for cell in cleaned.strip("|").split("|")]
        if len(cells) < 2:
            continue
        results.append(
            IntentPreference(
                intent_phrase=re.sub(r"\*\*", "", cells[0]),
                mode_codes=tuple(dict.fromkeys(re.findall(r"\b([A-Z][A-Z′']?)\b", cells[1]))),
            )
        )
    return results


@lru_cache(maxsize=1)
def _load_example_blocks() -> tuple[ExampleBlock, ...]:
    """扫描 ``SAMPLE_DIRS`` 下所有 ``*.md``，按 ``---`` 切块并生成 ``ExampleBlock``（含摘录与推断模式）。

    用于 ``_select_example_blocks``：按用户意图与推荐模式从语料中检索最相关的示例块。
    结果进程内缓存；依赖 ``_load_rule_library`` 提供的 ``document_mode_map``。
    """
    library = _load_rule_library()
    blocks: list[ExampleBlock] = []
    for root in SAMPLE_DIRS:
        if not root.exists():
            continue
        for path in sorted(root.glob("*.md")):
            raw_text = path.read_text(encoding="utf-8")
            doc_modes = library.document_mode_map.get(path.name, ())
            raw_blocks = [item.strip() for item in re.split(r"(?m)^\s*---\s*$", raw_text) if item.strip()]
            total_blocks = len(raw_blocks)
            for index, block_text in enumerate(raw_blocks):
                inferred_modes = _infer_block_modes(block_text, doc_modes)
                blocks.append(
                    ExampleBlock(
                        doc_name=path.name,
                        doc_path=str(path),
                        block_index=index,
                        total_blocks=total_blocks,
                        text=block_text,
                        excerpt=_truncate_text(block_text, MAX_EXAMPLE_CHARS),
                        inferred_modes=inferred_modes,
                        search_text="\n".join([path.stem, block_text, " ".join(inferred_modes)]),
                    )
                )
    return tuple(blocks)


def _select_modes(intent: str, library: RuleLibrary) -> list[dict[str, Any]]:
    """根据用户意图短语与规则库内容做关键词重叠打分，选出至多 ``MAX_PROMPT_MODES`` 个推荐模式。

    先走「意图简表」加权命中，再走各 ``ModeDefinition`` 全文匹配；若无命中则返回 D/H/A 等兜底模式描述。
    """
    scored: dict[str, dict[str, Any]] = {}
    for preference in library.intent_preferences:
        preference_score, matched_tokens = _score_text_match(intent, preference.intent_phrase)
        if preference_score <= 0:
            continue
        for code in preference.mode_codes:
            mode = _find_mode_by_code(library, code)
            if mode is None:
                continue
            scored[code] = {
                "code": mode.code,
                "title": mode.title,
                "element_sequence": mode.element_sequence,
                "usage": mode.usage,
                "phrase_habits": list(mode.phrase_habits[:3]),
                "source_documents": list(mode.source_documents),
                "score": preference_score + 20.0,
                "reason": f"命中意图简表: {preference.intent_phrase} / {_build_reason(matched_tokens, '意图路由匹配')}",
            }

    for mode in library.modes:
        candidate_text = "\n".join([mode.title, mode.usage, mode.element_sequence, "\n".join(mode.phrase_habits), mode.content])
        mode_score, matched_tokens = _score_text_match(intent, candidate_text)
        if mode_score <= 0:
            continue
        existing = scored.get(mode.code)
        payload = {
            "code": mode.code,
            "title": mode.title,
            "element_sequence": mode.element_sequence,
            "usage": mode.usage,
            "phrase_habits": list(mode.phrase_habits[:3]),
            "source_documents": list(mode.source_documents),
            "score": mode_score,
            "reason": _build_reason(matched_tokens, "命中版式描述关键词"),
        }
        if existing is None or float(payload["score"]) > float(existing["score"]):
            scored[mode.code] = payload

    ranked = sorted(scored.values(), key=lambda item: float(item["score"]), reverse=True)
    if ranked:
        return ranked[:MAX_PROMPT_MODES]

    fallbacks: list[dict[str, Any]] = []
    for code in ("D", "H", "A"):
        mode = _find_mode_by_code(library, code)
        if mode is None:
            continue
        fallbacks.append(
            {
                "code": mode.code,
                "title": mode.title,
                "element_sequence": mode.element_sequence,
                "usage": mode.usage,
                "phrase_habits": list(mode.phrase_habits[:2]),
                "source_documents": list(mode.source_documents),
                "score": 0.0,
                "reason": "未命中强匹配，使用通用表达模式兜底",
            }
        )
    return fallbacks


def _select_example_blocks(intent: str, matched_modes: list[dict[str, Any]], library: RuleLibrary) -> list[dict[str, Any]]:
    """在 ``_load_example_blocks`` 语料上，综合意图词重叠、与推荐模式代码交集、版式结构加分排序，取前若干块。

    去重键为 ``(文档名, block_index)``；若无正分命中则依次尝试「模式接近兜底」「前 N 块通用兜底」。
    """
    blocks = _load_example_blocks()
    preferred_codes = {item["code"] for item in matched_modes}
    scored_blocks: list[dict[str, Any]] = []

    for block in blocks:
        score, matched_tokens = _score_text_match(intent, block.search_text)
        mode_overlap_bonus = 12.0 * len(preferred_codes.intersection(set(block.inferred_modes)))
        structure_bonus = _score_block_structure(block.text, preferred_codes)
        total_score = score + mode_overlap_bonus + structure_bonus
        if total_score <= 0:
            continue
        scored_blocks.append(
            {
                "name": block.doc_name,
                "path": block.doc_path,
                "block_index": block.block_index,
                "total_blocks": block.total_blocks,
                "excerpt": block.excerpt,
                "inferred_modes": list(block.inferred_modes),
                "score": total_score,
                "reason": _compose_example_reason(matched_tokens, preferred_codes, block.inferred_modes),
            }
        )

    ranked = sorted(scored_blocks, key=lambda item: float(item["score"]), reverse=True)
    unique_items: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, int]] = set()
    for item in ranked:
        key = (str(item["name"]), int(item["block_index"]))
        if key in seen_keys:
            continue
        seen_keys.add(key)
        unique_items.append(item)
        if len(unique_items) >= MAX_PROMPT_EXAMPLES:
            return unique_items

    if unique_items:
        return unique_items

    fallbacks: list[dict[str, Any]] = []
    fallback_mode_codes = tuple(item["code"] for item in matched_modes)
    for block in blocks:
        if fallback_mode_codes and not set(fallback_mode_codes).intersection(set(block.inferred_modes)):
            continue
        fallbacks.append(
            {
                "name": block.doc_name,
                "path": block.doc_path,
                "block_index": block.block_index,
                "total_blocks": block.total_blocks,
                "excerpt": block.excerpt,
                "inferred_modes": list(block.inferred_modes),
                "score": 0.0,
                "reason": "兜底样例块：与当前推荐模式接近",
            }
        )
        if len(fallbacks) >= MAX_PROMPT_EXAMPLES:
            break

    if fallbacks:
        return fallbacks

    generic_fallbacks: list[dict[str, Any]] = []
    for block in blocks[:MAX_PROMPT_EXAMPLES]:
        generic_fallbacks.append(
            {
                "name": block.doc_name,
                "path": block.doc_path,
                "block_index": block.block_index,
                "total_blocks": block.total_blocks,
                "excerpt": block.excerpt,
                "inferred_modes": list(block.inferred_modes),
                "score": 0.0,
                "reason": "通用样例块兜底",
            }
        )
    return generic_fallbacks


def _build_expression_hints(matched_modes: list[dict[str, Any]]) -> list[str]:
    """由已选模式生成短提示列表（元素序 + 短语习惯），上限 ``MAX_EXPRESSION_HINTS``。"""
    hints: list[str] = []
    for item in matched_modes:
        hints.append(f"优先沿用模式 {item['code']} 的块内元素顺序：{item['element_sequence']}")
        for habit in item.get("phrase_habits") or []:
            hints.append(f"学习这种写法习惯：{habit}")
        if len(hints) >= MAX_EXPRESSION_HINTS:
            break
    return hints[:MAX_EXPRESSION_HINTS]


def _build_expression_hints_from_library(library: RuleLibrary) -> list[str]:
    """拼固定版式/排比提示，并追加 ``global_rules`` 前两条，截断至 ``MAX_EXPRESSION_HINTS``。

    当前主拼链路用其替代「按意图选模式再抽 hint」，保证 prompt 稳定可控。
    """
    hints: list[str] = [
        "同一列表或多维度段落使用排比：每条统一句式骨架（如「- **X面**：判断；依据。」），禁止同一块内句式混搭。",
        "优先学习样例中的块级表达和句式，而不是先抽象成严格规划。",
        "将表达方式库视为写作规范，将 `@md` 目录样例视为风格语料。",
        "迁移表达方法，不照抄样例事实内容。",
    ]
    for rule in library.global_rules[:2]:
        hints.append(rule)
    return hints[:MAX_EXPRESSION_HINTS]


def _build_mode_metadata(library: RuleLibrary) -> list[dict[str, Any]]:
    """将 ``RuleLibrary.modes`` 全量转为 dict 列表，用于响应 ``prompt.matched_modes``（非按意图筛选）。

    每条带固定 ``reason`` 说明整体纳入 prompt，``score`` 置 0。
    """
    results: list[dict[str, Any]] = []
    for mode in library.modes:
        results.append(
            {
                "code": mode.code,
                "title": mode.title,
                "element_sequence": mode.element_sequence,
                "usage": mode.usage,
                "phrase_habits": list(mode.phrase_habits[:3]),
                "source_documents": list(mode.source_documents),
                "score": 0.0,
                "reason": "作为表达方式库整体纳入 prompt",
            }
        )
    return results


def _build_document_metadata(documents: tuple[PromptSourceDocument, ...]) -> list[dict[str, Any]]:
    """将白名单样例文档转为 dict 列表，用于响应 ``prompt.matched_examples``（含截断摘录与 char_count）。"""
    results: list[dict[str, Any]] = []
    for item in documents:
        results.append(
            {
                "name": item.name,
                "path": item.path,
                "block_index": None,
                "total_blocks": None,
                "excerpt": _truncate_text(item.content, 600),
                "inferred_modes": list(item.inferred_modes),
                "score": 0.0,
                "reason": "作为选用 @md 样例纳入 prompt",
                "char_count": item.char_count,
            }
        )
    return results


def _load_prompt_sample_documents() -> tuple[PromptSourceDocument, ...]:
    """仅加载 ``PROMPT_SAMPLE_MD_FILENAMES`` 中存在的文件，超长内容按 ``MAX_PROMPT_SAMPLE_CHARS_PER_FILE`` 截断。

    使用 ``document_mode_map`` 为每个文件标注 ``inferred_modes``；目录 ``PROMPT_MD_DIR`` 必须存在。

    Raises:
        FileNotFoundError: ``PROMPT_MD_DIR`` 不存在。
    """
    if not PROMPT_MD_DIR.exists():
        raise FileNotFoundError(f"未找到样例目录: {PROMPT_MD_DIR}")

    library = _load_rule_library()
    documents: list[PromptSourceDocument] = []
    for name in PROMPT_SAMPLE_MD_FILENAMES:
        path = PROMPT_MD_DIR / name
        if not path.is_file():
            continue
        raw = path.read_text(encoding="utf-8")
        if len(raw) > MAX_PROMPT_SAMPLE_CHARS_PER_FILE:
            content = (
                raw[:MAX_PROMPT_SAMPLE_CHARS_PER_FILE].rstrip()
                + "\n\n…（本样例已达单文件字数上限，下文已截断）"
            )
        else:
            content = raw
        inferred_modes = library.document_mode_map.get(path.name, ())
        documents.append(
            PromptSourceDocument(
                name=path.name,
                path=str(path),
                inferred_modes=inferred_modes,
                char_count=len(content),
                content=content,
            )
        )
    return tuple(documents)


def _score_block_structure(block_text: str, preferred_codes: set[str]) -> float:
    """对示例块做启发式版式加分：chart、榜单、简介块、标题等特征与 ``preferred_codes`` 组合加权。"""
    score = 0.0
    if "[chart:" in block_text and "|" in block_text:
        score += 4.0
    if "📖 简介" in block_text:
        score += 4.0
    if "热度TOP3" in block_text or "*热度TOP3*" in block_text:
        score += 4.0
    if "✅ 推荐优点" in block_text:
        score += 3.0
    if preferred_codes.intersection({"A", "A′"}) and "标签：" in block_text:
        score += 2.0
    if "### " in block_text or "## " in block_text:
        score += 1.0
    return score


def _compose_example_reason(tokens: list[str], preferred_codes: set[str], inferred_modes: list[str] | tuple[str, ...]) -> str:
    """拼装示例块被选中的可读原因：关键词、与推荐模式交集，或兜底「表达方式相近」。"""
    reasons: list[str] = []
    if tokens:
        reasons.append(_build_reason(tokens, "命中样例关键词"))
    matched_mode_codes = preferred_codes.intersection(set(inferred_modes))
    if matched_mode_codes:
        reasons.append("模式对齐: " + "、".join(sorted(matched_mode_codes)))
    if not reasons:
        reasons.append("表达方式相近")
    return "；".join(reasons)


def _infer_block_modes(block_text: str, doc_modes: tuple[str, ...]) -> tuple[str, ...]:
    """根据块内版式特征（简介、榜单、chart、时间轴等）推断模式代码；若无则回退文档级 ``doc_modes`` 或 ``generic``。"""
    inferred: list[str] = []
    if "📖 简介" in block_text and "# " in block_text:
        inferred.append("A′" if "标签：" in block_text else "A")
    if ("热度TOP3" in block_text or "*热度TOP3*" in block_text) and "|" in block_text:
        inferred.append("H")
    if "[chart:" in block_text and "|" in block_text:
        inferred.append("F")
    if "####" in block_text and re.search(r"(?m)^####\s*\d+%?\s*$", block_text):
        inferred.append("I")
    if "当前模型信号" in block_text or "📌 建议" in block_text:
        inferred.append("G")
    if re.search(r"(?m)^##\s*\d{2}\s*$", block_text) and "### " in block_text:
        inferred.append("D")
    if not inferred:
        inferred.extend(list(doc_modes[:2]))
    if not inferred:
        inferred.append("generic")
    return tuple(dict.fromkeys(inferred))


def _find_mode_by_code(library: RuleLibrary, code: str) -> ModeDefinition | None:
    """在 ``library.modes`` 中按 ``code`` 精确查找单个 ``ModeDefinition``，找不到返回 ``None``。"""
    return next((item for item in library.modes if item.code == code), None)


def _score_text_match(query: str, candidate: str) -> tuple[float, list[str]]:
    """对 query 与 candidate 做分词后取交集，得分为重叠 token 长度之和，并返回至多 5 个代表词。"""
    query_tokens = _tokenize(query)
    candidate_tokens = _tokenize(candidate)
    if not query_tokens or not candidate_tokens:
        return 0.0, []

    overlap = sorted(query_tokens.intersection(candidate_tokens), key=lambda item: (-len(item), item))
    if not overlap:
        return 0.0, []

    score = float(sum(max(len(token), 1) for token in overlap))
    return score, overlap[:5]


def _tokenize(text: str) -> set[str]:
    """小写后提取英文数字片段与连续中文（长度>=2），并对长中文串做 2/3 字滑窗子串以增召回。"""
    lowered = text.lower()
    base_tokens = re.findall(r"[a-z0-9_+-]{2,}|[\u4e00-\u9fff]{2,}", lowered)
    results: set[str] = set()
    for token in base_tokens:
        cleaned = token.strip()
        if len(cleaned) < 2:
            continue
        results.add(cleaned)
        if re.fullmatch(r"[\u4e00-\u9fff]{3,}", cleaned):
            for size in (2, 3):
                if len(cleaned) >= size:
                    for idx in range(0, len(cleaned) - size + 1):
                        results.add(cleaned[idx : idx + size])
    return results


def _build_reason(tokens: list[str], fallback: str) -> str:
    """将匹配到的关键词格式化为「关键词匹配: …」说明；无词则返回 ``fallback``。"""
    if not tokens:
        return fallback
    return "关键词匹配: " + "、".join(tokens)


def _extract_markdown_field(text: str, labels: list[str]) -> str:
    """在 ``text`` 中查找 ``**标签**：值`` 行（``labels`` 依次尝试），返回冒号后的值字符串。"""
    for label in labels:
        match = re.search(rf"\*\*{re.escape(label)}\*\*：(?P<value>.+)", text)
        if match:
            return match.group("value").strip()
    return ""


def _extract_bullets_from_section(text: str, section_title: str) -> list[str]:
    """在 ``**section_title**：`` 起始的小节内，收集以 ``- `` 开头的列表项正文（去掉 ``- ``）。"""
    pattern = re.compile(
        rf"\*\*{re.escape(section_title)}\*\*：\n(?P<body>.*?)(?=\n\*\*[^*]+\*\*：|\Z)",
        flags=re.DOTALL,
    )
    match = pattern.search(text)
    if not match:
        return []
    return [line.strip()[2:].strip() for line in match.group("body").splitlines() if line.strip().startswith("- ")]


def _truncate_text(text: str, max_chars: int) -> str:
    """strip 后若长度不超过 ``max_chars`` 则原样返回，否则截断并在末尾追加换行与 ``...`` 标记。"""
    value = text.strip()
    if len(value) <= max_chars:
        return value
    return value[:max_chars].rstrip() + "\n..."

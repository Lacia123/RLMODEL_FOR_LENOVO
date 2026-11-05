from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


RunTarget = Literal["all", "rule", "model"]
RuleMode = Literal["weighted", "text"]


class APIBaseModel(BaseModel):
    model_config = ConfigDict(protected_namespaces=())


class ProcessRequest(APIBaseModel):
    markdown_text: str = Field(..., description="Raw markdown input.")
    filename: str = Field("input.md", description="Virtual input filename for the request.")
    save_artifacts: bool = Field(False, description="Whether to persist request artifacts into api/workspace.")
    run_target: RunTarget = Field("all", description="Which pipeline path to execute.")
    rule_mode: RuleMode = Field("weighted", description="Rule-based step3 matching mode.")
    enable_step2_5: bool = Field(True, description="Enable repeat detection inside step2 groups.")
    len_tol: int = Field(100, ge=1)
    repeat_min_len: int = Field(3, ge=1)
    repeat_max_len: int = Field(15, ge=1)
    step2_repeat_len_tol: int = Field(100, ge=1)
    step2_repeat_min_len: int = Field(3, ge=1)
    step2_repeat_max_len: int = Field(15, ge=1)
    text_window: int = Field(13, ge=1)
    text_threshold: float = Field(0.001, ge=0.0)
    weighted_threshold: float = Field(0.001, ge=0.0)
    xml_dir: Optional[str] = Field(None, description="Optional override for XML card directory.")
    model_path: Optional[str] = Field(None, description="Optional override for model path.")


class OutputPayload(APIBaseModel):
    input_markdown: Optional[str] = None
    step1: Optional[str] = None
    step2: Optional[str] = None
    step2_5: Optional[str] = None
    step3_rule: Optional[str] = None
    step3_model: Optional[str] = None
    step3_blocks: Optional[Dict[str, Any]] = None


class ProcessResponse(APIBaseModel):
    request_id: str
    run_target: RunTarget
    config: Dict[str, Any]
    outputs: OutputPayload
    paths: Dict[str, str]
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    duration_ms: int = 0


class RenderBlocksRequest(APIBaseModel):
    markdown_text: str = Field(..., description="Blocked markdown with <card>...</card> groups.")
    filename: str = Field("grouped_input.md", description="Virtual filename for the blocked markdown.")
    save_artifacts: bool = Field(False, description="Whether to persist request artifacts into api/workspace.")
    model_path: Optional[str] = Field(None, description="Optional override for RL model checkpoint path.")
    device: str = Field("auto", description="Torch device selector, e.g. auto/cpu/cuda/cuda:0.")
    deterministic: bool = Field(True, description="Use argmax instead of sampling.")
    seed: int = Field(0, ge=0, description="0 means do not fix randomness.")
    skip_illegal_in_md: bool = Field(True, description="Skip illegal/type-mismatch elements in final markdown.")
    apply_image_label_fallback: bool = Field(True, description="Apply image/text fallback corrections.")


class RenderBlocksOutputPayload(APIBaseModel):
    input_markdown: str
    final_markdown: str = Field(
        ...,
        description="主输出：先经 RL 生成 labeled markdown，再过 `rule_cheak_list` + `restore_parsed_result_to_markdown`；若规则链失败或还原为空则回退为 RL 稿。",
    )
    blocks: List[Dict[str, Any]] = Field(default_factory=list)
    rl_labeled_markdown: Optional[str] = Field(
        None,
        description="RL 直接生成的 labeled markdown（写入 `rule_cheak_list` 之前）。",
    )
    rules_check: Optional[Dict[str, Any]] = Field(
        None,
        description="`rules_cheak.rule_cheak_list(rl_labeled_markdown)` 的解析结果。",
    )


class RenderBlocksResponse(APIBaseModel):
    request_id: str
    config: Dict[str, Any]
    summary: Dict[str, Any]
    outputs: RenderBlocksOutputPayload
    paths: Dict[str, str]
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    duration_ms: int = 0


class LLMMarkdownGenerateRequest(APIBaseModel):
    intent: str = Field(..., description="User intent for generating a markdown page.")
    system_prompt: str = Field(..., description="Editable system prompt used for the model call.")
    save_artifacts: bool = Field(False, description="Whether to persist prompt/response artifacts into api/workspace.")
    model: str = Field("qwen-plus", description="LLM model name.")
    temperature: float = Field(0.7, ge=0.0, le=2.0)
    top_p: float = Field(0.95, gt=0.0, le=1.0)
    max_tokens: int = Field(1800, ge=256, le=8192)


class LLMMarkdownOutputPayload(APIBaseModel):
    markdown: str
    raw_response_text: str


class LLMMarkdownGenerateResponse(APIBaseModel):
    request_id: str
    config: Dict[str, Any]
    prompt: Dict[str, Any]
    summary: Dict[str, Any]
    outputs: LLMMarkdownOutputPayload
    paths: Dict[str, str]
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    duration_ms: int = 0

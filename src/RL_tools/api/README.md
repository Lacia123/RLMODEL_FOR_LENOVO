# tools2 API

基于 FastAPI 的本地可视化与接口服务，用于把 `tools2` 的 Markdown 分组流程、Step3 结果、RL 渲染链路和 LLM 生成能力统一暴露成一个可交互的 Web 工具。

这个服务适合两类场景：

- 给研发或标注同学一个本地可视化入口，快速验证 Markdown 在各阶段的输出结果
- 给上层脚本或其他系统提供 HTTP API，复用 `tools2`、`rl_core(env2)` 和 LLM prompt 组装能力

## 功能概览

- Markdown 分组流程可视化：查看 `step1`、`step2`、`step2.5`
- Step3 规则版与模型版联调：输出 `step3_rule`、`step3_model`
- Step3 blocks 导出：返回结构化 `step3_blocks` 供后续接口消费
- RL 渲染：把带卡片标签的 Markdown 送入 `rl_core(env2)/test_model.py` 得到最终 labeled markdown
- LLM Markdown 生成：根据用户意图、样例库和表达方式库生成结构化 Markdown
- 可选落盘调试：把每次请求的输入、输出、摘要保存到 `api/workspace/`

## 页面预览

启动后会提供 3 个页面：

- `/`：Markdown Pipeline 可视化
- `/rl-render`：RL 已分块渲染页面
- `/llm-markdown`：LLM Markdown 生成页面

页面模板位于 `templates/`，前端脚本与样式位于 `static/`。

## 目录结构

```text
tools2/api/
├─ main.py                  # FastAPI 入口
├─ schemas.py               # Pydantic 请求/响应模型
├─ service.py               # Markdown pipeline 处理逻辑
├─ rl_render_service.py     # RL 渲染与模型选择逻辑
├─ llm_markdown_service.py  # LLM prompt 构造与调用
├─ requirements.txt
├─ templates/
│  ├─ index.html
│  ├─ rl_render.html
│  └─ llm_markdown.html
├─ static/
│  ├─ app.js
│  ├─ rl_render.js
│  ├─ llm_markdown.js
│  └─ styles.css
└─ workspace/               # save_artifacts=true 时生成
```

## 依赖安装

建议先切到 `topic_clustering/rl/env_online_data/rl` 目录，再安装：

```bash
python -m pip install -r tools2/api/requirements.txt
```

当前 `requirements.txt` 中声明的核心依赖为：

- `fastapi`
- `uvicorn`
- `jinja2`
- `openai`

注意：如果你要实际跑通 RL 渲染，还需要当前仓库中 `rl_core(env2)` 相关模型与 Python 依赖可正常使用。

## 快速启动

在 `topic_clustering/rl/env_online_data/rl` 目录下执行：

```bash
python -m uvicorn tools2.api.main:app --reload
```

默认访问地址：

```text
http://127.0.0.1:8000
```

也可以直接运行：

```bash
python -m tools2.api.main
```

服务监听地址可通过环境变量控制：

- `TOOLS2_API_HOST`：默认 `127.0.0.1`
- `TOOLS2_API_PORT`：默认 `8000`

## 工作流说明

### 1. Markdown Pipeline

`POST /api/process` 会调用 `service.py` 中的 `process_markdown()`，内部流程大致如下：

1. 将输入 Markdown 写入临时目录或 `workspace`
2. 调用 `tools2.pipeline.run_grouping_pipeline()`
3. 返回 `step1`、`step2`、`step2.5`
4. 视 `run_target` 决定是否调用：
   - `run_rule_pipeline()`
   - `run_model_pipeline()`
5. 额外返回 `step3_blocks` 结构化结果

### 2. RL Render

`POST /api/render-blocks` 会：

1. 加载 `rl_core(env2)/test_model.py`
2. 解析已带卡片标签的 Markdown
3. 对支持的 card 执行 RL rollout
4. 输出最终 labeled markdown 与 block 级摘要

如果遇到当前 RL 环境不支持的标签，会原样透传，并在 `warnings` 中说明。

### 3. LLM Markdown Generate

`POST /api/llm-markdown/generate` 会：

1. 从样例 Markdown 目录与表达方式库中检索匹配材料
2. 自动组装 prompt
3. 调用兼容 DashScope 的 OpenAI SDK 接口
4. 返回生成后的 Markdown、原始响应、prompt 摘要与校验结果

## API 列表

### `GET /api/health`

健康检查。

返回示例：

```json
{
  "status": "ok"
}
```

### `GET /api/rl-models`

列出 `rl_core(env2)` 可用模型文件，用于前端模型下拉选择。

返回内容包括：

- `models_root`
- `configured_model_path`
- `configured_model_exists`
- `options`
- `groups`

### `POST /api/process`

执行 `tools2` 的 Markdown 分组与 Step3 处理流程。

请求示例：

```json
{
  "markdown_text": "# 示例标题\n\n- 列表项 A\n- 列表项 B",
  "filename": "demo.md",
  "save_artifacts": false,
  "run_target": "all",
  "rule_mode": "weighted",
  "enable_step2_5": true,
  "len_tol": 100,
  "repeat_min_len": 3,
  "repeat_max_len": 15,
  "step2_repeat_len_tol": 100,
  "step2_repeat_min_len": 3,
  "step2_repeat_max_len": 15,
  "text_window": 13,
  "text_threshold": 0.001,
  "weighted_threshold": 0.001
}
```

关键返回字段：

- `request_id`
- `run_target`
- `config`
- `outputs.input_markdown`
- `outputs.step1`
- `outputs.step2`
- `outputs.step2_5`
- `outputs.step3_rule`
- `outputs.step3_model`
- `outputs.step3_blocks`
- `paths`
- `errors`
- `warnings`

### `POST /api/render-blocks`

对已分块、已带卡片标签的 Markdown 执行 RL 渲染。

请求示例：

```json
{
  "markdown_text": "<heroCard>\n# 标题\n副标题\n![cover](https://example.com/a.png)\n[查看详情](https://example.com)\n</heroCard>",
  "filename": "grouped_input.md",
  "save_artifacts": false,
  "device": "auto",
  "deterministic": true,
  "seed": 0,
  "skip_illegal_in_md": true,
  "apply_image_label_fallback": true
}
```

关键返回字段：

- `summary.model_path`
- `summary.block_count`
- `summary.total_reward`
- `summary.illegal_repeat_rate`
- `summary.type_mismatch_rate`
- `outputs.final_markdown`
- `outputs.blocks`
- `warnings`

### `POST /api/llm-markdown/generate`

根据用户意图生成一篇结构化 Markdown。

请求示例：

```json
{
  "intent": "生成一篇餐饮推荐首页，包含概览、排行榜和 2 张深度推荐卡",
  "system_prompt": "你是一个结构化 Markdown 生成助手，只输出最终 Markdown。",
  "save_artifacts": false,
  "model": "qwen-plus",
  "temperature": 0.7,
  "top_p": 0.95,
  "max_tokens": 1800
}
```

关键返回字段：

- `outputs.markdown`
- `outputs.raw_response_text`
- `prompt.system_prompt`
- `prompt.user_prompt`
- `prompt.matched_modes`
- `prompt.matched_examples`
- `summary.validation_passed`
- `summary.validation_errors`
- `summary.validation_warnings`

## `save_artifacts` 行为

当请求中 `save_artifacts=false` 时：

- 服务使用临时目录执行
- 响应中仍会返回结果
- 任务结束后临时目录会被清理

当请求中 `save_artifacts=true` 时：

- 服务会在 `tools2/api/workspace/<request_id>/` 下保留中间产物
- 便于排查输入、输出、prompt、summary 和模型结果

`workspace/` 会自动做简单清理，避免目录无限增长。

## LLM 环境变量

如果要启用 LLM 生成能力，建议配置以下环境变量：

- `TOOLS2_LLM_API_KEY`：必填，LLM 接口密钥
- `TOOLS2_LLM_BASE_URL`：可选，默认 `https://dashscope.aliyuncs.com/compatible-mode/v1`
- `TOOLS2_LLM_DEFAULT_MODEL`：可选，页面默认模型名
- `TOOLS2_LLM_TIMEOUT_SECONDS`：可选，请求超时秒数

## 使用建议

- 想看纯分组效果时，用 `POST /api/process`
- 想验证 RL 最终标签渲染时，用 `POST /api/render-blocks`
- 想从自然语言意图直接生成 Markdown 时，用 `POST /api/llm-markdown/generate`
- 调试问题时优先打开 `save_artifacts`

## 注意事项

- `render-blocks` 依赖本地可用的 RL 模型权重
- `llm-markdown` 依赖样例库、表达方式库以及外部 LLM 服务
- 本服务默认更偏向本地研发调试，不是严格意义上的生产网关
- 若要对外部署，建议补充鉴权、限流、日志脱敏和错误分级

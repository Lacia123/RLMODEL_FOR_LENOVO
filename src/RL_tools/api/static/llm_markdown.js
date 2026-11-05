(function () {
    const PATH_PREFIX = (typeof window !== "undefined" && window.__RL_TOOLS_PATH_PREFIX__)
        ? String(window.__RL_TOOLS_PATH_PREFIX__).replace(/\/$/, "")
        : "";
    const ENDPOINTS = (typeof window !== "undefined" && window.__RL_TOOLS_ENDPOINTS__)
        ? window.__RL_TOOLS_ENDPOINTS__
        : {};
    function apiUrl(path) {
        const p = path && path.charAt(0) === "/" ? path : "/" + (path || "");
        return PATH_PREFIX + p;
    }
    function endpointUrl(name, fallbackPath) {
        return ENDPOINTS[name] || apiUrl(fallbackPath);
    }

    const STORAGE_KEY = "tools2-api:llm-markdown-state";
    const SHARED_STATE_KEY = "tools2-api:shared-page-state";
    const submitButton = document.getElementById("submitButton");
    const copyButton = document.getElementById("copyButton");
    const copyMarkdownButton = document.getElementById("copyMarkdownButton");
    const statusBar = document.getElementById("statusBar");
    const metaBar = document.getElementById("metaBar");
    const messageBar = document.getElementById("messageBar");
    const tabs = document.getElementById("tabs");
    const resultViewer = document.getElementById("resultViewer");
    const baseUrlHint = document.getElementById("baseUrlHint");

    const fieldMap = {
        intent: document.getElementById("intentInput"),
        system_prompt: document.getElementById("systemPromptInput"),
        save_artifacts: document.getElementById("saveArtifacts"),
        model: document.getElementById("modelInput"),
        temperature: document.getElementById("temperatureInput"),
        top_p: document.getElementById("topPInput"),
        max_tokens: document.getElementById("maxTokensInput")
    };

    const labelMap = {
        markdown: "生成 Markdown",
        user_prompt: "拼装后的 User Prompt",
        system_prompt: "实际 System Prompt",
        prompt_summary: "命中规则与样例",
        raw_response_text: "模型原始返回",
        validation_summary: "校验摘要"
    };

    let latestResult = null;
    let activeTab = "markdown";

    applyDefaults(window.LLM_MARKDOWN_DEFAULTS || {});
    restoreState();
    registerEvents();

    function registerEvents() {
        submitButton.addEventListener("click", handleSubmit);
        copyButton.addEventListener("click", copyCurrentOutput);
        copyMarkdownButton.addEventListener("click", copyMarkdownOnly);
        window.addEventListener("pagehide", persistState);
        document.querySelectorAll(".page-nav a").forEach((link) => {
            link.addEventListener("click", persistState);
        });
        Object.values(fieldMap).forEach((field) => {
            if (!field) {
                return;
            }
            field.addEventListener("input", persistState);
            field.addEventListener("change", persistState);
        });
    }

    function applyDefaults(defaults) {
        fieldMap.system_prompt.value = defaults.system_prompt || "";
        if (fieldMap.save_artifacts) {
            fieldMap.save_artifacts.checked = false;
        }
        fieldMap.model.value = defaults.model || "qwen-plus";
        fieldMap.temperature.value = String(defaults.temperature ?? 0.7);
        fieldMap.top_p.value = String(defaults.top_p ?? 0.95);
        fieldMap.max_tokens.value = String(defaults.max_tokens ?? 1800);
        baseUrlHint.textContent = `当前 base_url: ${defaults.base_url || "(未设置)"}`;
    }

    async function handleSubmit() {
        const payload = buildPayload();
        if (!payload.intent.trim()) {
            renderError("用户意图不能为空。");
            return;
        }
        if (!payload.system_prompt.trim()) {
            renderError("system prompt 不能为空。");
            return;
        }

        setLoading(true);
        clearMessages();
        statusBar.textContent = "生成中...";
        metaBar.textContent = "";

        try {
            const response = await fetch(endpointUrl("llm_generate", "/api/llm-markdown/generate"), {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload)
            });
            const data = await response.json();
            if (!response.ok) {
                throw new Error(data.detail || "请求失败");
            }
            latestResult = data;
            activeTab = "markdown";
            renderResult(data);
        } catch (error) {
            renderError(error.message || "生成失败");
        } finally {
            setLoading(false);
        }
    }

    function buildPayload() {
        return {
            intent: fieldMap.intent.value,
            system_prompt: fieldMap.system_prompt.value,
            save_artifacts: false,
            model: fieldMap.model.value.trim() || "qwen-plus",
            temperature: Number(fieldMap.temperature.value),
            top_p: Number(fieldMap.top_p.value),
            max_tokens: Number(fieldMap.max_tokens.value)
        };
    }

    function renderResult(data) {
        const summary = data.summary || {};
        const config = data.config || {};
        statusBar.textContent = data.errors && data.errors.length ? "生成完成，包含错误" : "生成完成";
        metaBar.textContent = `request_id: ${data.request_id} | model: ${config.model} | 保存产物: 否（前端已关闭落盘） | blocks: ${summary.block_count} | 用时: ${data.duration_ms} ms`;
        renderMessages(data.errors || [], data.warnings || []);
        renderTabs();
        renderActiveOutput();
        copyButton.disabled = false;
        copyMarkdownButton.disabled = false;
        persistState();
    }

    function renderTabs() {
        tabs.innerHTML = "";
        Object.keys(labelMap).forEach((key) => {
            const button = document.createElement("button");
            button.className = `tab-button${key === activeTab ? " active" : ""}`;
            button.textContent = labelMap[key];
            button.addEventListener("click", function () {
                activeTab = key;
                renderTabs();
                renderActiveOutput();
                persistState();
            });
            tabs.appendChild(button);
        });
    }

    function renderActiveOutput() {
        if (!latestResult) {
            return;
        }
        if (activeTab === "markdown") {
            resultViewer.textContent = latestResult.outputs.markdown || "";
            return;
        }
        if (activeTab === "user_prompt") {
            resultViewer.textContent = latestResult.prompt.user_prompt || "";
            return;
        }
        if (activeTab === "system_prompt") {
            resultViewer.textContent = latestResult.prompt.system_prompt || "";
            return;
        }
        if (activeTab === "raw_response_text") {
            resultViewer.textContent = latestResult.outputs.raw_response_text || "";
            return;
        }
        if (activeTab === "prompt_summary") {
            resultViewer.textContent = JSON.stringify(
                {
                    matched_modes: latestResult.prompt.matched_modes || [],
                    matched_examples: latestResult.prompt.matched_examples || [],
                    global_rules: latestResult.prompt.global_rules || []
                },
                null,
                2
            );
            return;
        }
        if (activeTab === "validation_summary") {
            resultViewer.textContent = JSON.stringify(
                {
                    summary: latestResult.summary || {},
                    errors: latestResult.errors || [],
                    warnings: latestResult.warnings || []
                },
                null,
                2
            );
        }
    }

    async function copyCurrentOutput() {
        if (!latestResult) {
            return;
        }
        let value = "";
        if (activeTab === "markdown") {
            value = latestResult.outputs.markdown || "";
        } else if (activeTab === "user_prompt") {
            value = latestResult.prompt.user_prompt || "";
        } else if (activeTab === "system_prompt") {
            value = latestResult.prompt.system_prompt || "";
        } else if (activeTab === "raw_response_text") {
            value = latestResult.outputs.raw_response_text || "";
        } else if (activeTab === "prompt_summary") {
            value = JSON.stringify(
                {
                    matched_modes: latestResult.prompt.matched_modes || [],
                    matched_examples: latestResult.prompt.matched_examples || [],
                    global_rules: latestResult.prompt.global_rules || []
                },
                null,
                2
            );
        } else if (activeTab === "validation_summary") {
            value = JSON.stringify(
                {
                    summary: latestResult.summary || {},
                    errors: latestResult.errors || [],
                    warnings: latestResult.warnings || []
                },
                null,
                2
            );
        }
        await navigator.clipboard.writeText(value);
        statusBar.textContent = `已复制 ${labelMap[activeTab] || activeTab}`;
    }

    async function copyMarkdownOnly() {
        if (!latestResult) {
            return;
        }
        await navigator.clipboard.writeText(latestResult.outputs.markdown || "");
        statusBar.textContent = "已复制生成 Markdown";
    }

    function renderMessages(errors, warnings) {
        messageBar.innerHTML = "";
        errors.forEach((message) => appendMessage("error", message));
        warnings.forEach((message) => appendMessage("warning", message));
    }

    function appendMessage(type, text) {
        const item = document.createElement("div");
        item.className = `message-item ${type}`;
        item.textContent = text;
        messageBar.appendChild(item);
    }

    function clearMessages() {
        messageBar.innerHTML = "";
    }

    function renderError(message) {
        latestResult = null;
        activeTab = "markdown";
        statusBar.textContent = "生成失败";
        metaBar.textContent = "";
        tabs.innerHTML = "";
        resultViewer.textContent = message;
        copyButton.disabled = true;
        copyMarkdownButton.disabled = true;
        messageBar.innerHTML = "";
        appendMessage("error", message);
        persistState();
    }

    function setLoading(isLoading) {
        submitButton.disabled = isLoading;
        submitButton.textContent = isLoading ? "生成中..." : "生成 Markdown";
    }

    function persistState() {
        const state = {
            form: {
                intent: fieldMap.intent.value,
                system_prompt: fieldMap.system_prompt.value,
                save_artifacts: false,
                model: fieldMap.model.value,
                temperature: fieldMap.temperature.value,
                top_p: fieldMap.top_p.value,
                max_tokens: fieldMap.max_tokens.value
            },
            latestResult,
            activeTab,
            statusBarText: statusBar.textContent,
            metaBarText: metaBar.textContent,
            resultViewerText: resultViewer.textContent,
            messageBarHtml: messageBar.innerHTML,
            copyDisabled: copyButton.disabled,
            copyMarkdownDisabled: copyMarkdownButton.disabled
        };
        sessionStorage.setItem(STORAGE_KEY, JSON.stringify(state));
        persistSharedState();
    }

    function restoreState() {
        const raw = sessionStorage.getItem(STORAGE_KEY);
        if (!raw) {
            importSharedIntentIfEmpty();
            return;
        }
        try {
            const state = JSON.parse(raw);
            const form = state.form || {};
            setFieldValue(fieldMap.intent, form.intent);
            setFieldValue(fieldMap.system_prompt, form.system_prompt);
            if (fieldMap.save_artifacts) {
                fieldMap.save_artifacts.checked = false;
            }
            setFieldValue(fieldMap.model, form.model);
            setFieldValue(fieldMap.temperature, form.temperature);
            setFieldValue(fieldMap.top_p, form.top_p);
            setFieldValue(fieldMap.max_tokens, form.max_tokens);

            latestResult = state.latestResult || null;
            activeTab = state.activeTab || "markdown";

            if (latestResult) {
                renderResult(latestResult);
                importSharedIntentIfEmpty();
                return;
            }

            statusBar.textContent = state.statusBarText || "等待生成";
            metaBar.textContent = state.metaBarText || "";
            resultViewer.textContent = state.resultViewerText || "生成后将在这里展示 Markdown 与提示词调试信息。";
            messageBar.innerHTML = state.messageBarHtml || "";
            copyButton.disabled = state.copyDisabled !== undefined ? state.copyDisabled : true;
            copyMarkdownButton.disabled = state.copyMarkdownDisabled !== undefined ? state.copyMarkdownDisabled : true;
            importSharedIntentIfEmpty();
        } catch (error) {
            sessionStorage.removeItem(STORAGE_KEY);
            importSharedIntentIfEmpty();
        }
    }

    function persistSharedState() {
        writeSharedState({
            source: "llm-markdown",
            intent: fieldMap.intent.value || "",
            generatedMarkdown: latestResult && latestResult.outputs ? (latestResult.outputs.markdown || "") : "",
            updatedAt: Date.now()
        });
    }

    function importSharedIntentIfEmpty() {
        if (fieldMap.intent.value.trim()) {
            return;
        }
        const shared = readSharedState();
        if (!shared.intent || !String(shared.intent).trim()) {
            return;
        }
        fieldMap.intent.value = shared.intent;
        persistState();
    }

    function readSharedState() {
        try {
            return JSON.parse(sessionStorage.getItem(SHARED_STATE_KEY) || "{}");
        } catch (error) {
            return {};
        }
    }

    function writeSharedState(nextState) {
        const current = readSharedState();
        sessionStorage.setItem(SHARED_STATE_KEY, JSON.stringify({ ...current, ...nextState }));
    }

    function setFieldValue(field, value) {
        if (field && value !== undefined && value !== null) {
            field.value = value;
        }
    }

    function setCheckboxValue(field, value) {
        if (field && value !== undefined) {
            field.checked = Boolean(value);
        }
    }
})();

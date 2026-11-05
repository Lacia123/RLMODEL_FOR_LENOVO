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

    const STORAGE_KEY = "tools2-api:rl-render-state";
    const SHARED_STATE_KEY = "tools2-api:shared-page-state";
    const submitButton = document.getElementById("submitButton");
    const copyButton = document.getElementById("copyButton");
    const reloadModelListButton = document.getElementById("reloadModelListButton");
    const useDefaultModelButton = document.getElementById("useDefaultModelButton");
    const statusBar = document.getElementById("statusBar");
    const metaBar = document.getElementById("metaBar");
    const messageBar = document.getElementById("messageBar");
    const tabs = document.getElementById("tabs");
    const resultViewer = document.getElementById("resultViewer");
    const modelListHint = document.getElementById("modelListHint");
    const selectedModelLabel = document.getElementById("selectedModelLabel");
    const modelGroupList = document.getElementById("modelGroupList");

    const fieldMap = {
        filename: document.getElementById("filename"),
        markdown_text: document.getElementById("markdownInput"),
        model_path: document.getElementById("modelPath"),
        device: document.getElementById("device"),
        seed: document.getElementById("seed"),
        save_artifacts: document.getElementById("saveArtifacts"),
        deterministic: document.getElementById("deterministic"),
        skip_illegal_in_md: document.getElementById("skipIllegal"),
        apply_image_label_fallback: document.getElementById("applyFallback")
    };

    const labelMap = {
        input_markdown: "输入 Markdown",
        final_markdown: "最终 Markdown（过规则）",
        rl_labeled_markdown: "RL 原始 Markdown",
        rules_check_json: "规则检查 JSON",
        summary_json: "汇总 JSON",
        blocks_json: "Blocks JSON"
    };

    let latestResult = null;
    let activeTab = "final_markdown";
    let latestModelData = null;
    let restoredModelPath = "";

    applyDefaults(window.RL_RENDER_DEFAULTS || {});
    restoreState();
    registerEvents();
    loadModelOptions();

    function registerEvents() {
        submitButton.addEventListener("click", handleSubmit);
        copyButton.addEventListener("click", copyCurrentOutput);
        window.addEventListener("pagehide", persistState);
        document.querySelectorAll(".page-nav a").forEach((link) => {
            link.addEventListener("click", persistState);
        });
        reloadModelListButton.addEventListener("click", function () {
            loadModelOptions(true);
        });
        useDefaultModelButton.addEventListener("click", function () {
            selectDefaultModel();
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
        fieldMap.device.value = defaults.device || "auto";
        fieldMap.seed.value = String(defaults.seed || 0);
        if (fieldMap.save_artifacts) {
            fieldMap.save_artifacts.checked = false;
        }
        fieldMap.deterministic.checked = defaults.deterministic !== false;
        fieldMap.skip_illegal_in_md.checked = defaults.skip_illegal_in_md !== false;
        fieldMap.apply_image_label_fallback.checked = defaults.apply_image_label_fallback !== false;
    }

    async function loadModelOptions(isManualRefresh) {
        latestModelData = null;
        fieldMap.model_path.value = "";
        modelGroupList.innerHTML = '<div class="model-empty-state">正在加载模型列表...</div>';
        selectedModelLabel.textContent = "正在加载模型列表...";
        reloadModelListButton.disabled = true;
        useDefaultModelButton.disabled = true;
        if (isManualRefresh) {
            modelListHint.textContent = "正在刷新当前模型列表...";
        }

        try {
            const response = await fetch(endpointUrl("rl_models", "/api/rl-models"));
            const data = await response.json();
            if (!response.ok) {
                throw new Error(data.detail || "模型列表加载失败");
            }
            populateModelOptions(data);
        } catch (error) {
            latestModelData = null;
            fieldMap.model_path.value = "";
            modelGroupList.innerHTML = '<div class="model-empty-state">模型列表加载失败</div>';
            selectedModelLabel.textContent = "模型列表加载失败";
            modelListHint.textContent = error.message || "模型列表加载失败";
        } finally {
            reloadModelListButton.disabled = false;
            useDefaultModelButton.disabled = false;
        }
    }

    function populateModelOptions(data) {
        latestModelData = data;
        const options = Array.isArray(data.options) ? data.options : [];
        const groups = Array.isArray(data.groups) ? data.groups : [];
        const configured = data.configured_model_path || "";

        modelGroupList.innerHTML = "";
        appendDefaultModelButton();

        if (groups.length) {
            groups.forEach((group) => {
                appendGroupSection(group, configured);
            });
        }

        if (restoredModelPath && options.some((item) => item.value === restoredModelPath)) {
            setSelectedModel(restoredModelPath, findOptionLabel(options, restoredModelPath), false);
        } else if (configured && options.some((item) => item.value === configured)) {
            setSelectedModel(configured, findOptionLabel(options, configured), false);
        } else {
            setSelectedModel("", "使用默认模型（test_model.py 当前配置）", false);
        }

        if (!options.length) {
            modelGroupList.innerHTML = '<div class="model-empty-state">未找到可用模型文件。</div>';
            modelListHint.textContent = `未在 ${data.models_root || "models"} 下找到 .pth 模型文件。`;
            return;
        }

        if (data.configured_model_exists && configured) {
            const picked = options.find((item) => item.value === configured);
            modelListHint.textContent = `已加载 ${options.length} 个模型，当前默认模型为 ${picked ? picked.label : configured}。`;
            return;
        }

        modelListHint.textContent = `已加载 ${options.length} 个模型。默认项会回退到 test_model.py 当前配置或最新 checkpoint。`;
    }

    function appendDefaultModelButton() {
        const button = document.createElement("button");
        button.type = "button";
        button.id = "defaultModelButton";
        button.className = "model-default-button";
        button.textContent = "使用默认模型（test_model.py 当前配置）";
        button.addEventListener("click", function () {
            selectDefaultModel();
        });
        modelGroupList.appendChild(button);
    }

    function appendGroupSection(group, configuredPath) {
        const details = document.createElement("details");
        const count = Number(group.count || 0);
        details.className = "model-group";
        const items = Array.isArray(group.options) ? group.options : [];
        details.open = items.some((item) => item.value === configuredPath);

        const summary = document.createElement("summary");
        summary.textContent = count > 0 ? `${group.group} (${count})` : String(group.group || "ungrouped");
        details.appendChild(summary);

        const list = document.createElement("div");
        list.className = "model-group-options";
        items.forEach((item) => {
            const button = document.createElement("button");
            button.type = "button";
            button.className = "model-option-button";
            button.dataset.value = item.value || "";
            button.dataset.label = item.label || item.short_label || item.value || "";
            button.innerHTML = `
                <span>${escapeHtml(item.short_label || item.label || item.value || "")}</span>
                <span class="model-option-meta">${escapeHtml(item.label || item.value || "")}</span>
            `;
            button.addEventListener("click", function () {
                setSelectedModel(
                    button.dataset.value || "",
                    button.dataset.label || button.textContent || "",
                    true
                );
            });
            list.appendChild(button);
        });
        details.appendChild(list);
        modelGroupList.appendChild(details);
    }

    function selectDefaultModel() {
        setSelectedModel("", "使用默认模型（test_model.py 当前配置）", true);
    }

    function setSelectedModel(value, label, shouldRefreshButtons) {
        fieldMap.model_path.value = value || "";
        selectedModelLabel.textContent = value ? `当前已选: ${label}` : "当前已选: 默认模型（test_model.py 当前配置）";
        if (shouldRefreshButtons) {
            refreshModelSelectionState();
        } else {
            refreshModelSelectionState();
        }
        persistState();
    }

    function refreshModelSelectionState() {
        const selectedValue = fieldMap.model_path.value || "";
        const defaultButton = document.getElementById("defaultModelButton");
        if (defaultButton) {
            defaultButton.classList.toggle("active", !selectedValue);
        }

        modelGroupList.querySelectorAll(".model-option-button").forEach((button) => {
            button.classList.toggle("active", button.dataset.value === selectedValue);
        });
    }

    function findOptionLabel(options, value) {
        const matched = options.find((item) => item.value === value);
        return matched ? (matched.label || matched.short_label || matched.value) : value;
    }

    function escapeHtml(text) {
        return String(text)
            .replaceAll("&", "&amp;")
            .replaceAll("<", "&lt;")
            .replaceAll(">", "&gt;")
            .replaceAll('"', "&quot;")
            .replaceAll("'", "&#39;");
    }

    async function handleSubmit() {
        const payload = buildPayload();
        if (!payload.markdown_text.trim()) {
            renderError("已分块 Markdown 输入不能为空。");
            return;
        }

        setLoading(true);
        clearMessages();
        statusBar.textContent = "运行中...";
        metaBar.textContent = "";

        try {
            const response = await fetch(endpointUrl("render_blocks", "/api/render-blocks"), {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload)
            });
            const data = await response.json();
            if (!response.ok) {
                throw new Error(data.detail || "请求失败");
            }
            latestResult = data;
            activeTab = "final_markdown";
            renderResult(data);
        } catch (error) {
            renderError(error.message || "运行失败");
        } finally {
            setLoading(false);
        }
    }

    function buildPayload() {
        return {
            filename: fieldMap.filename.value,
            markdown_text: fieldMap.markdown_text.value,
            model_path: fieldMap.model_path.value.trim() || null,
            device: fieldMap.device.value,
            seed: Number(fieldMap.seed.value),
            save_artifacts: false,
            deterministic: fieldMap.deterministic.checked,
            skip_illegal_in_md: fieldMap.skip_illegal_in_md.checked,
            apply_image_label_fallback: fieldMap.apply_image_label_fallback.checked
        };
    }

    function renderResult(data) {
        statusBar.textContent = "运行完成";
        metaBar.textContent = `request_id: ${data.request_id} | 保存产物: 否（前端已关闭落盘） | blocks: ${data.summary.block_count} | 规则检查块: ${data.summary.rules_check_block_count ?? "-"} | skipped: ${data.summary.skipped_blocks} | steps: ${data.summary.step_count} | 用时: ${data.duration_ms} ms`;
        renderMessages(data.errors || [], data.warnings || []);
        renderTabs();
        renderActiveOutput();
        persistState();
    }

    function renderTabs() {
        tabs.innerHTML = "";
        ["final_markdown", "rl_labeled_markdown", "rules_check_json", "input_markdown", "summary_json", "blocks_json"].forEach((key) => {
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
        copyButton.disabled = false;
    }

    function renderActiveOutput() {
        if (!latestResult) {
            return;
        }
        if (activeTab === "final_markdown") {
            resultViewer.textContent = latestResult.outputs.final_markdown || "";
            return;
        }
        if (activeTab === "rl_labeled_markdown") {
            resultViewer.textContent = latestResult.outputs.rl_labeled_markdown || "";
            return;
        }
        if (activeTab === "rules_check_json") {
            resultViewer.textContent = JSON.stringify(latestResult.outputs.rules_check || {}, null, 2);
            return;
        }
        if (activeTab === "input_markdown") {
            resultViewer.textContent = latestResult.outputs.input_markdown || "";
            return;
        }
        if (activeTab === "summary_json") {
            resultViewer.textContent = JSON.stringify(latestResult.summary || {}, null, 2);
            return;
        }
        if (activeTab === "blocks_json") {
            resultViewer.textContent = JSON.stringify(latestResult.outputs.blocks || [], null, 2);
        }
    }

    async function copyCurrentOutput() {
        if (!latestResult) {
            return;
        }
        let value = "";
        if (activeTab === "final_markdown") {
            value = latestResult.outputs.final_markdown || "";
        } else if (activeTab === "rl_labeled_markdown") {
            value = latestResult.outputs.rl_labeled_markdown || "";
        } else if (activeTab === "rules_check_json") {
            value = JSON.stringify(latestResult.outputs.rules_check || {}, null, 2);
        } else if (activeTab === "input_markdown") {
            value = latestResult.outputs.input_markdown || "";
        } else if (activeTab === "summary_json") {
            value = JSON.stringify(latestResult.summary || {}, null, 2);
        } else if (activeTab === "blocks_json") {
            value = JSON.stringify(latestResult.outputs.blocks || [], null, 2);
        }
        await navigator.clipboard.writeText(value);
        statusBar.textContent = `已复制 ${labelMap[activeTab]}`;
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
        statusBar.textContent = "运行失败";
        metaBar.textContent = "";
        tabs.innerHTML = "";
        resultViewer.textContent = message;
        copyButton.disabled = true;
        messageBar.innerHTML = "";
        appendMessage("error", message);
        persistState();
    }

    function setLoading(isLoading) {
        submitButton.disabled = isLoading;
        submitButton.textContent = isLoading ? "运行中..." : "运行 RL 渲染";
    }

    function persistState() {
        const state = {
            form: {
                filename: fieldMap.filename.value,
                markdown_text: fieldMap.markdown_text.value,
                model_path: fieldMap.model_path.value,
                device: fieldMap.device.value,
                seed: fieldMap.seed.value,
                save_artifacts: false,
                deterministic: fieldMap.deterministic.checked,
                skip_illegal_in_md: fieldMap.skip_illegal_in_md.checked,
                apply_image_label_fallback: fieldMap.apply_image_label_fallback.checked
            },
            latestResult,
            activeTab,
            statusBarText: statusBar.textContent,
            metaBarText: metaBar.textContent,
            resultViewerText: resultViewer.textContent,
            messageBarHtml: messageBar.innerHTML,
            copyDisabled: copyButton.disabled
        };
        sessionStorage.setItem(STORAGE_KEY, JSON.stringify(state));
        persistSharedState();
    }

    function restoreState() {
        const raw = sessionStorage.getItem(STORAGE_KEY);
        if (!raw) {
            importSharedMarkdownIfEmpty();
            return;
        }
        try {
            const state = JSON.parse(raw);
            const form = state.form || {};
            setFieldValue(fieldMap.filename, form.filename);
            setFieldValue(fieldMap.markdown_text, form.markdown_text);
            setFieldValue(fieldMap.model_path, form.model_path);
            setFieldValue(fieldMap.device, form.device);
            setFieldValue(fieldMap.seed, form.seed);
            if (fieldMap.save_artifacts) {
                fieldMap.save_artifacts.checked = false;
            }
            setCheckboxValue(fieldMap.deterministic, form.deterministic);
            setCheckboxValue(fieldMap.skip_illegal_in_md, form.skip_illegal_in_md);
            setCheckboxValue(fieldMap.apply_image_label_fallback, form.apply_image_label_fallback);

            restoredModelPath = form.model_path || "";
            latestResult = state.latestResult || null;
            activeTab = state.activeTab || "final_markdown";
            if (activeTab === "markdown_after_rules") {
                activeTab = "rl_labeled_markdown";
            }

            if (latestResult) {
                renderResult(latestResult);
                importSharedMarkdownIfEmpty();
                return;
            }

            statusBar.textContent = state.statusBarText || "等待运行";
            metaBar.textContent = state.metaBarText || "";
            resultViewer.textContent = state.resultViewerText || "运行后将在这里展示最终 labeled markdown 与调试信息。";
            messageBar.innerHTML = state.messageBarHtml || "";
            copyButton.disabled = state.copyDisabled !== undefined ? state.copyDisabled : true;
            importSharedMarkdownIfEmpty();
        } catch (error) {
            sessionStorage.removeItem(STORAGE_KEY);
            importSharedMarkdownIfEmpty();
        }
    }

    function persistSharedState() {
        writeSharedState({
            source: "rl-render",
            filename: fieldMap.filename.value || "grouped_input.md",
            markdownText: fieldMap.markdown_text.value || "",
            groupedMarkdown: fieldMap.markdown_text.value || "",
            renderedMarkdown: latestResult && latestResult.outputs ? (latestResult.outputs.final_markdown || "") : "",
            updatedAt: Date.now()
        });
    }

    function importSharedMarkdownIfEmpty() {
        if (fieldMap.markdown_text.value.trim()) {
            return;
        }
        const shared = readSharedState();
        const markdown = shared.groupedMarkdown || shared.generatedMarkdown || shared.markdownText || "";
        if (!markdown.trim()) {
            return;
        }
        fieldMap.markdown_text.value = markdown;
        if (shared.filename && fieldMap.filename.value === "grouped_input.md") {
            fieldMap.filename.value = shared.filename;
        }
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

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

    const STORAGE_KEY = "tools2-api:index-state";
    const SHARED_STATE_KEY = "tools2-api:shared-page-state";
    const submitButton = document.getElementById("submitButton");
    const copyButton = document.getElementById("copyButton");
    const statusBar = document.getElementById("statusBar");
    const metaBar = document.getElementById("metaBar");
    const messageBar = document.getElementById("messageBar");
    const tabs = document.getElementById("tabs");
    const resultViewer = document.getElementById("resultViewer");

    const fieldMap = {
        filename: document.getElementById("filename"),
        markdown_text: document.getElementById("markdownInput"),
        run_target: document.getElementById("runTarget"),
        rule_mode: document.getElementById("ruleMode"),
        enable_step2_5: document.getElementById("enableStep25"),
        save_artifacts: document.getElementById("saveArtifacts"),
        len_tol: document.getElementById("lenTol"),
        repeat_min_len: document.getElementById("repeatMinLen"),
        repeat_max_len: document.getElementById("repeatMaxLen"),
        step2_repeat_len_tol: document.getElementById("step2RepeatLenTol"),
        step2_repeat_min_len: document.getElementById("step2RepeatMinLen"),
        step2_repeat_max_len: document.getElementById("step2RepeatMaxLen"),
        text_window: document.getElementById("textWindow"),
        text_threshold: document.getElementById("textThreshold"),
        weighted_threshold: document.getElementById("weightedThreshold"),
        xml_dir: document.getElementById("xmlDir"),
        model_path: document.getElementById("modelPath")
    };

    const labelMap = {
        input_markdown: "原始 Markdown",
        step1: "Step1",
        step2: "Step2",
        step2_5: "Step2.5",
        step3_rule: "规则版 Step3",
        step3_model: "模型版 Step3",
        step3_blocks: "Step3 Blocks JSON"
    };

    let latestResult = null;
    let activeTab = "input_markdown";

    applyDefaults(window.DEFAULT_FORM || {});
    restoreState();
    registerEvents();

    function registerEvents() {
        submitButton.addEventListener("click", handleSubmit);
        copyButton.addEventListener("click", copyCurrentOutput);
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
        if (defaults.run_target) {
            fieldMap.run_target.value = defaults.run_target;
        }
        if (defaults.rule_mode) {
            fieldMap.rule_mode.value = defaults.rule_mode;
        }
        fieldMap.enable_step2_5.checked = defaults.enable_step2_5 !== false;
        if (fieldMap.save_artifacts) {
            fieldMap.save_artifacts.checked = false;
        }
        setNumeric("len_tol", defaults.len_tol);
        setNumeric("repeat_min_len", defaults.repeat_min_len);
        setNumeric("repeat_max_len", defaults.repeat_max_len);
        setNumeric("step2_repeat_len_tol", defaults.step2_repeat_len_tol);
        setNumeric("step2_repeat_min_len", defaults.step2_repeat_min_len);
        setNumeric("step2_repeat_max_len", defaults.step2_repeat_max_len);
        setNumeric("text_window", defaults.text_window);
        setNumeric("text_threshold", defaults.text_threshold);
        setNumeric("weighted_threshold", defaults.weighted_threshold);
    }

    function setNumeric(key, value) {
        if (value !== undefined && fieldMap[key]) {
            fieldMap[key].value = String(value);
        }
    }

    async function handleSubmit() {
        const payload = buildPayload();
        if (!payload.markdown_text.trim()) {
            renderError("Markdown 输入不能为空。");
            return;
        }

        setLoading(true);
        clearMessages();
        statusBar.textContent = "运行中...";
        metaBar.textContent = "";

        try {
            const response = await fetch(endpointUrl("process", "/api/process"), {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload)
            });
            const data = await response.json();
            if (!response.ok) {
                throw new Error(data.detail || "请求失败");
            }
            latestResult = data;
            activeTab = pickInitialTab(data.outputs);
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
            run_target: fieldMap.run_target.value,
            rule_mode: fieldMap.rule_mode.value,
            enable_step2_5: fieldMap.enable_step2_5.checked,
            save_artifacts: false,
            len_tol: Number(fieldMap.len_tol.value),
            repeat_min_len: Number(fieldMap.repeat_min_len.value),
            repeat_max_len: Number(fieldMap.repeat_max_len.value),
            step2_repeat_len_tol: Number(fieldMap.step2_repeat_len_tol.value),
            step2_repeat_min_len: Number(fieldMap.step2_repeat_min_len.value),
            step2_repeat_max_len: Number(fieldMap.step2_repeat_max_len.value),
            text_window: Number(fieldMap.text_window.value),
            text_threshold: Number(fieldMap.text_threshold.value),
            weighted_threshold: Number(fieldMap.weighted_threshold.value),
            xml_dir: fieldMap.xml_dir.value.trim() || null,
            model_path: fieldMap.model_path.value.trim() || null
        };
    }

    function renderResult(data) {
        const config = data.config || {};
        statusBar.textContent = data.errors && data.errors.length ? "运行完成，包含部分错误" : "运行完成";
        metaBar.textContent = `request_id: ${data.request_id} | run_target: ${data.run_target} | 保存产物: 否（前端已关闭落盘） | 用时: ${data.duration_ms} ms | rule_mode: ${config.rule_mode}`;
        renderMessages(data.errors || [], data.warnings || []);
        renderTabs(data.outputs || {});
        renderActiveOutput();
        persistState();
    }

    function renderTabs(outputs) {
        tabs.innerHTML = "";
        getAvailableTabs(outputs).forEach((key) => {
            const button = document.createElement("button");
            button.className = `tab-button${key === activeTab ? " active" : ""}`;
            button.textContent = labelMap[key] || key;
            button.addEventListener("click", function () {
                activeTab = key;
                renderTabs(outputs);
                renderActiveOutput();
                persistState();
            });
            tabs.appendChild(button);
        });
        copyButton.disabled = false;
    }

    function getAvailableTabs(outputs) {
        return Object.keys(labelMap).filter((key) => outputs[key] !== null && outputs[key] !== undefined);
    }

    function pickInitialTab(outputs) {
        const preferred = ["step3_rule", "step3_model", "step2_5", "step2", "step1", "input_markdown", "step3_blocks"];
        return preferred.find((key) => outputs[key] !== null && outputs[key] !== undefined) || "input_markdown";
    }

    function renderActiveOutput() {
        if (!latestResult) {
            return;
        }
        const outputs = latestResult.outputs || {};
        const value = outputs[activeTab];
        if (activeTab === "step3_blocks") {
            resultViewer.textContent = JSON.stringify(value || {}, null, 2);
            return;
        }
        resultViewer.textContent = value || "当前输出为空。";
    }

    async function copyCurrentOutput() {
        if (!latestResult) {
            return;
        }
        const outputs = latestResult.outputs || {};
        const value = activeTab === "step3_blocks"
            ? JSON.stringify(outputs[activeTab] || {}, null, 2)
            : (outputs[activeTab] || "");
        await navigator.clipboard.writeText(value);
        statusBar.textContent = `已复制 ${labelMap[activeTab] || activeTab}`;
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
        activeTab = "input_markdown";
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
        submitButton.textContent = isLoading ? "运行中..." : "运行 pipeline";
    }

    function persistState() {
        const state = {
            form: {
                filename: fieldMap.filename.value,
                markdown_text: fieldMap.markdown_text.value,
                run_target: fieldMap.run_target.value,
                rule_mode: fieldMap.rule_mode.value,
                enable_step2_5: fieldMap.enable_step2_5.checked,
                save_artifacts: false,
                len_tol: fieldMap.len_tol.value,
                repeat_min_len: fieldMap.repeat_min_len.value,
                repeat_max_len: fieldMap.repeat_max_len.value,
                step2_repeat_len_tol: fieldMap.step2_repeat_len_tol.value,
                step2_repeat_min_len: fieldMap.step2_repeat_min_len.value,
                step2_repeat_max_len: fieldMap.step2_repeat_max_len.value,
                text_window: fieldMap.text_window.value,
                text_threshold: fieldMap.text_threshold.value,
                weighted_threshold: fieldMap.weighted_threshold.value,
                xml_dir: fieldMap.xml_dir.value,
                model_path: fieldMap.model_path.value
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
            setFieldValue(fieldMap.run_target, form.run_target);
            setFieldValue(fieldMap.rule_mode, form.rule_mode);
            setCheckboxValue(fieldMap.enable_step2_5, form.enable_step2_5);
            if (fieldMap.save_artifacts) {
                fieldMap.save_artifacts.checked = false;
            }
            setFieldValue(fieldMap.len_tol, form.len_tol);
            setFieldValue(fieldMap.repeat_min_len, form.repeat_min_len);
            setFieldValue(fieldMap.repeat_max_len, form.repeat_max_len);
            setFieldValue(fieldMap.step2_repeat_len_tol, form.step2_repeat_len_tol);
            setFieldValue(fieldMap.step2_repeat_min_len, form.step2_repeat_min_len);
            setFieldValue(fieldMap.step2_repeat_max_len, form.step2_repeat_max_len);
            setFieldValue(fieldMap.text_window, form.text_window);
            setFieldValue(fieldMap.text_threshold, form.text_threshold);
            setFieldValue(fieldMap.weighted_threshold, form.weighted_threshold);
            setFieldValue(fieldMap.xml_dir, form.xml_dir);
            setFieldValue(fieldMap.model_path, form.model_path);

            latestResult = state.latestResult || null;
            activeTab = state.activeTab || "input_markdown";

            if (latestResult) {
                renderResult(latestResult);
                importSharedMarkdownIfEmpty();
                return;
            }

            statusBar.textContent = state.statusBarText || "等待运行";
            metaBar.textContent = state.metaBarText || "";
            resultViewer.textContent = state.resultViewerText || "运行后将在这里展示结果。";
            messageBar.innerHTML = state.messageBarHtml || "";
            copyButton.disabled = state.copyDisabled !== undefined ? state.copyDisabled : true;
            importSharedMarkdownIfEmpty();
        } catch (error) {
            sessionStorage.removeItem(STORAGE_KEY);
            importSharedMarkdownIfEmpty();
        }
    }

    function persistSharedState() {
        const outputs = latestResult && latestResult.outputs ? latestResult.outputs : {};
        const groupedMarkdown = pickSharedGroupedMarkdown(outputs);
        const markdownText = fieldMap.markdown_text.value || "";
        writeSharedState({
            source: "pipeline",
            filename: fieldMap.filename.value || "input.md",
            markdownText,
            groupedMarkdown,
            updatedAt: Date.now()
        });
    }

    function pickSharedGroupedMarkdown(outputs) {
        if (activeTab && activeTab !== "input_markdown" && typeof outputs[activeTab] === "string" && outputs[activeTab].trim()) {
            return outputs[activeTab];
        }
        return ["step3_model", "step3_rule", "step2_5", "step2", "step1", "input_markdown"]
            .map((key) => outputs[key])
            .find((value) => typeof value === "string" && value.trim()) || "";
    }

    function importSharedMarkdownIfEmpty() {
        if (fieldMap.markdown_text.value.trim()) {
            return;
        }
        const shared = readSharedState();
        const markdown = shared.generatedMarkdown || shared.markdownText || shared.groupedMarkdown || "";
        if (!markdown.trim()) {
            return;
        }
        fieldMap.markdown_text.value = markdown;
        if (shared.filename && fieldMap.filename.value === "input.md") {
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

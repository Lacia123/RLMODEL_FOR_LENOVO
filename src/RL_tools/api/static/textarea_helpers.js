(function () {
    function normalizeEscapedNewlines(value) {
        return value
            .replace(/\\r\\n/g, "\n")
            .replace(/\\n/g, "\n")
            .replace(/\\r/g, "\n");
    }

    function normalizeTextarea(textarea) {
        if (!textarea || textarea.tagName !== "TEXTAREA") {
            return;
        }
        const original = textarea.value;
        const normalized = normalizeEscapedNewlines(original);
        if (normalized === original) {
            return;
        }
        const cursorStart = textarea.selectionStart;
        const cursorEnd = textarea.selectionEnd;
        const nextStart = normalizeEscapedNewlines(original.slice(0, cursorStart)).length;
        const nextEnd = normalizeEscapedNewlines(original.slice(0, cursorEnd)).length;
        textarea.value = normalized;
        textarea.setSelectionRange(nextStart, nextEnd);
        textarea.dispatchEvent(new Event("change", { bubbles: true }));
    }

    function normalizeAllTextareas() {
        document.querySelectorAll("textarea").forEach(normalizeTextarea);
    }

    document.addEventListener("input", function (event) {
        if (event.target && event.target.tagName === "TEXTAREA") {
            normalizeTextarea(event.target);
        }
    });

    document.addEventListener("paste", function (event) {
        if (event.target && event.target.tagName === "TEXTAREA") {
            window.setTimeout(function () {
                normalizeTextarea(event.target);
            }, 0);
        }
    });

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", normalizeAllTextareas);
    } else {
        normalizeAllTextareas();
    }

    window.normalizeEscapedNewlinesInTextareas = normalizeAllTextareas;
})();

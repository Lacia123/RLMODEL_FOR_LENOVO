"""临时测试：分块后对每个 mode 依次试填，打印「卡 / 规则映射 / 校验」。

所有参数读自同目录配置文件 ``fill_random_config.json``（无命令行 args）。

用法（仓库根目录）::

    python temp_test/run_fill_random.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from rl_train_legacy.tools.md_cut import markdowncut

from rl_orchestrator.config import RL_ENV_HTML_URL
from rl_orchestrator.fill import rule_fill
from rl_orchestrator.html_check import check_html_against_elements
from rl_orchestrator.modes import MODE_TYPES, action_mask, get_mode_spec, rule_select_mode
from rl_orchestrator.render_psuip import render_fill_snippet
from rl_orchestrator.rl_env_client import RlEnvRenderError, fetch_html
from rl_orchestrator.signals import extract_block_signals
from rl_orchestrator.validate import validate_fill_result

_DIR = Path(__file__).resolve().parent
_CONFIG_PATH = _DIR / "fill_random_config.json"


def _load_config(path: Path = _CONFIG_PATH) -> dict[str, Any]:
    """读取测试配置；缺省键用下方默认值补齐。"""
    defaults: dict[str, Any] = {
        "files": ["rl_orchestrator/mock/source"],
        "legal_only": False,
        "out": "fill_random_result.txt",
        "html_check": False,
        "html_url": None,
        "save_html": False,
        "save_html_dir": "html_dumps",
        "preview_lines": 80,
    }
    if not path.is_file():
        raise SystemExit(f"配置文件不存在: {path}")
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise SystemExit(f"配置须为 JSON object: {path}")
    cfg = {**defaults, **raw}
    if not isinstance(cfg["files"], list) or not cfg["files"]:
        raise SystemExit("配置 files 须为非空数组（md 文件或目录路径）")
    return cfg


def _collect_md_files(paths: list[Path]) -> list[Path]:
    """文件直接加入；目录则收集其下 *.md（一层）。"""
    out: list[Path] = []
    for p in paths:
        p = _resolve(p)
        if p.is_file() and p.suffix.lower() == ".md":
            out.append(p)
        elif p.is_dir():
            out.extend(sorted(p.glob("*.md")))
    seen: set[Path] = set()
    uniq: list[Path] = []
    for f in out:
        key = f.resolve()
        if key in seen:
            continue
        seen.add(key)
        uniq.append(f)
    return uniq


def _resolve(path: Path) -> Path:
    if path.exists():
        return path
    alt = _REPO / path
    return alt if alt.exists() else path


def _resolve_under_temp(path_str: str | None, *, default_name: str) -> Path:
    """相对路径一律落在 temp_test/ 下。"""
    if not path_str:
        return _DIR / default_name
    p = Path(path_str)
    return p if p.is_absolute() else _DIR / p


def _wrap_for_render(snippet: str) -> str:
    """单卡片段包一层 column，便于 RL_env 稳定解析。"""
    s = (snippet or "").strip()
    if s.startswith("<layout:root>") or s.startswith("[table:"):
        return s
    return (
        "<layout:root>\n"
        '  <layout:column alignItems="stretch">\n'
        f"{s}\n"
        "  </layout:column>\n"
        "</layout:root>\n"
    )


def _elem_lines(elements: list) -> list[str]:
    lines = []
    for i, el in enumerate(elements):
        t = str(el.get("type", ""))
        text = str(el.get("text") or el.get("content") or el.get("label") or el.get("alt") or "")
        text = text.replace("\n", "\\n")
        extra = []
        if el.get("src"):
            extra.append(f"src={el.get('src')}")
        if el.get("href"):
            extra.append(f"href={el.get('href')}")
        suffix = f" ({', '.join(extra)})" if extra else ""
        if len(text) > 80:
            text = text[:79] + "…"
        lines.append(f"    [{i}] {t}: {text}{suffix}" if text else f"    [{i}] {t}{suffix}")
    return lines


def _slot_lines(fill) -> list[str]:
    lines = []
    for s in fill.slots:
        bits = []
        if s.text:
            bits.append(repr(s.text if len(s.text) <= 80 else s.text[:79] + "…"))
        if s.src:
            bits.append(f"src={s.src}")
        if s.href:
            bits.append(f"href={s.href}")
        if s.alt:
            bits.append(f"alt={s.alt}")
        if s.sources:
            bits.append(f"←元素{s.sources}")
        body = ", ".join(bits) if bits else "(空)"
        lines.append(f"    - {s.name}: {body}")
    if not lines:
        lines.append("    (无槽位被填入)")
    return lines


def _iter_modes(
    *,
    rule_mode: str,
    legal: list[str],
    legal_only: bool,
) -> list[tuple[str, str]]:
    """按 MODE_TYPES 顺序遍历；规则推荐标 RULE，其余 LEGAL / ILLEGAL。"""
    legal_set = set(legal)
    chosen: list[tuple[str, str]] = []
    for m in MODE_TYPES:
        if legal_only and m not in legal_set:
            continue
        if m == rule_mode:
            tag = "RULE"
        elif m in legal_set:
            tag = "LEGAL"
        else:
            tag = "ILLEGAL"
        chosen.append((tag, m))
    if rule_mode not in {x[1] for x in chosen}:
        chosen.insert(0, ("RULE", rule_mode))
    return chosen


def run_file(
    path: Path,
    *,
    legal_only: bool,
    out_lines: list[str],
    html_check: bool = False,
    html_url: str | None = None,
    save_html_dir: Path | None = None,
    html_stats: dict | None = None,
) -> None:
    text = path.read_text(encoding="utf-8")
    blocks = markdowncut(text, use_separator=True)
    out_lines.append("#" * 72)
    out_lines.append(f"# 文件: {path}")
    out_lines.append(f"# 块数: {len(blocks)}")
    out_lines.append("#" * 72)

    for bi, elements in enumerate(blocks):
        signals = extract_block_signals(elements)
        mask = action_mask(signals)
        legal = [m for m in MODE_TYPES if mask[MODE_TYPES.index(m)] > 0]
        illegal = [m for m in MODE_TYPES if mask[MODE_TYPES.index(m)] <= 0]
        rule_mode = rule_select_mode(signals)
        trials = _iter_modes(rule_mode=rule_mode, legal=legal, legal_only=legal_only)

        out_lines.append("")
        out_lines.append("=" * 72)
        out_lines.append(f"【块 {bi}】原始内容（共 {len(elements)} 个元素）")
        out_lines.append("=" * 72)
        out_lines.extend(_elem_lines(elements))
        out_lines.append("")
        out_lines.append(
            f"结构提示: can_stat={signals.can_fill_stat}, can_mistakes={signals.can_fill_mistakes}, "
            f"image={signals.n_image}, long_risk={signals.content_risk_long}"
        )
        out_lines.append(f"规则推荐 mode: {rule_mode} → card={get_mode_spec(rule_mode).card}")
        out_lines.append(
            f"合法 mode ({len(legal)}): {legal}  |  非法 ({len(illegal)}): {illegal}"
        )
        out_lines.append(
            "本块遍历 mode: " + ", ".join(f"{tag}:{m}" for tag, m in trials)
        )

        for trial_i, (tag, mode) in enumerate(trials, start=1):
            fill = rule_fill(mode, elements)
            report = validate_fill_result(fill, elements)
            legal_flag = "合法候选" if mode in legal else "非法(已被mask)"

            out_lines.append("")
            out_lines.append("-" * 72)
            out_lines.append(f"【块 {bi} · 试填 #{trial_i}/{len(trials)} · {tag}】")
            out_lines.append(f"  使用卡片: {fill.card}")
            out_lines.append(f"  选用模式: {mode}  (layout={fill.layout_mode}, {legal_flag})")
            if mode == "fallback_column":
                out_lines.append(
                    "  说明: fallback_column 仍渲染为 textCard（与 text_note 同卡，layout 标记不同）"
                )
            out_lines.append("  规则映射结果 (元素 → 槽位):")
            out_lines.extend(_slot_lines(fill))
            if fill.used_element_indices:
                out_lines.append(f"  用到的元素下标: {fill.used_element_indices}")
            unused = [i for i in range(len(elements)) if i not in set(fill.used_element_indices)]
            if unused:
                out_lines.append(f"  未使用的元素下标: {unused}")

            out_lines.append("  校验情况:")
            out_lines.append(f"    通过: {'是' if report.ok else '否'}")
            out_lines.append(f"    覆盖率 coverage: {report.coverage:.2f}")
            out_lines.append(f"    遗留元素 uncovered: {report.uncovered or '无'}")
            out_lines.append(f"    硬错误 hard: {report.hard_errors or '无'}")
            out_lines.append(f"    软警告 soft: {report.soft_warnings or '无'}")
            out_lines.append(f"    填槽自报缺失 missing: {fill.missing_required or '无'}")
            if report.uncovered:
                out_lines.append("    解读: 有遗留 → 视为本 mode/card 选不合适（训练硬负信号）")

            snippet = render_fill_snippet(fill)
            out_lines.append("  渲染预览:")
            for ln in snippet.splitlines()[:16]:
                out_lines.append(f"    {ln}")
            if len(snippet.splitlines()) > 16:
                out_lines.append("    ...")

            if not html_check:
                continue

            out_lines.append("  HTML检测 (POST RL_env):")
            if html_stats is not None:
                html_stats["n"] = html_stats.get("n", 0) + 1
            try:
                markdown = _wrap_for_render(snippet)
                html = fetch_html(markdown, url=html_url)
                # 按块内原始 element 逐一对照 HTML，而非按填槽结果
                html_report = check_html_against_elements(html, elements)
                if save_html_dir is not None:
                    # html_dumps/{md名}/block_{i}/{mode}/result.html
                    mode_dir = save_html_dir / path.stem / f"block_{bi}" / mode
                    mode_dir.mkdir(parents=True, exist_ok=True)
                    (mode_dir / "result.html").write_text(html, encoding="utf-8")
                missing_elems = [e for e in html_report.element_results if not e.ok]
                out_lines.append(f"    通过: {'是' if html_report.ok else '否'}")
                out_lines.append(f"    html_len: {html_report.html_len}")
                out_lines.append(
                    f"    元素命中: {sum(1 for e in html_report.element_results if e.ok)}"
                    f"/{len(html_report.element_results)}"
                )
                out_lines.append("    逐元素对照:")
                for e in html_report.element_results:
                    status = "命中" if e.ok else "缺失"
                    found_s = ",".join(e.found) if e.found else "-"
                    miss_s = "; ".join(e.missing) if e.missing else "-"
                    out_lines.append(
                        f"      [{e.index}] {e.type} {status} | 摘要={e.preview} "
                        f"| found={found_s} | missing={miss_s}"
                    )
                if missing_elems:
                    out_lines.append(
                        "    缺失元素下标: "
                        + ", ".join(str(e.index) for e in missing_elems)
                    )
                    out_lines.append(f"    缺失明细: {html_report.missing or '无'}")
                out_lines.append(f"    软警告 soft: {html_report.soft_warnings or '无'}")
                if html_stats is not None:
                    if html_report.ok:
                        html_stats["ok"] = html_stats.get("ok", 0) + 1
                    else:
                        html_stats["fail"] = html_stats.get("fail", 0) + 1
                        html_stats["hard"] = html_stats.get("hard", 0) + len(html_report.hard_errors)
                        html_stats["missing_elems"] = (
                            html_stats.get("missing_elems", 0) + len(missing_elems)
                        )
            except RlEnvRenderError as exc:
                out_lines.append("    通过: 否")
                out_lines.append(f"    硬错误 hard: ['render_error:{exc}']")
                if html_stats is not None:
                    html_stats["fail"] = html_stats.get("fail", 0) + 1
                    html_stats["errors"] = html_stats.get("errors", 0) + 1


def main() -> None:
    cfg = _load_config()
    print(f"配置: {_CONFIG_PATH}")

    raw_files = [str(x) for x in cfg["files"]]
    paths = _collect_md_files([Path(f) for f in raw_files])
    if not paths:
        raise SystemExit("未找到任何测试 Markdown（检查 fill_random_config.json 的 files）")

    legal_only = bool(cfg["legal_only"])
    html_check = bool(cfg["html_check"])
    html_url = cfg.get("html_url") or None
    save_html = bool(cfg["save_html"])
    preview_lines = int(cfg.get("preview_lines") or 80)

    # 要落盘必须先调接口；save_html=true 时自动打开 html_check
    if save_html and not html_check:
        html_check = True
        print("提示: save_html=true，已自动开启 html_check（否则不会请求/保存 HTML）")

    html_stats: dict = {}
    save_dir = _resolve_under_temp(cfg.get("save_html_dir"), default_name="html_dumps") if save_html else None
    if save_dir is not None:
        print(f"HTML 将保存到: {save_dir}/{{md名}}/block_*/{{mode}}/result.html")
        print(f"接口: {html_url or RL_ENV_HTML_URL}")
    mode_scope = "仅合法 mode" if legal_only else f"全部 MODE_TYPES({len(MODE_TYPES)})"
    lines: list[str] = [
        "填槽规则 mode 遍历试填报告",
        f"配置文件: {_CONFIG_PATH}",
        f"范围={mode_scope}",
        f"文件数={len(paths)}  html_check={html_check}  save_html={save_html}",
        "说明: RULE=规则推荐; LEGAL=mask合法; ILLEGAL=mask屏蔽(看校验是否拦住)",
        "数据集: " + ", ".join(raw_files),
        f"HTML接口: {html_url or RL_ENV_HTML_URL}" if html_check else "",
        f"HTML保存: {save_dir}" if save_dir is not None else "",
        "",
    ]
    lines = [ln for ln in lines if ln is not None]

    for path in paths:
        run_file(
            path,
            legal_only=legal_only,
            out_lines=lines,
            html_check=html_check,
            html_url=html_url,
            save_html_dir=save_dir,
            html_stats=html_stats if html_check else None,
        )
        lines.append("")

    if html_check and html_stats:
        lines.append("#" * 72)
        lines.append(
            f"# HTML检测汇总: n={html_stats.get('n', 0)} ok={html_stats.get('ok', 0)} "
            f"fail={html_stats.get('fail', 0)} hard={html_stats.get('hard', 0)} "
            f"missing_elems={html_stats.get('missing_elems', 0)} "
            f"render_errors={html_stats.get('errors', 0)}"
        )
        lines.append("#" * 72)

    text = "\n".join(lines) + "\n"
    out = _resolve_under_temp(cfg.get("out"), default_name="fill_random_result.txt")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"已写入: {out}")
    n_trials = sum(1 for ln in lines if "· 试填 #" in ln)
    print(f"共 {n_trials} 次试填；打开该文件查看完整结果。")
    if html_check:
        print(
            f"HTML检测: n={html_stats.get('n', 0)} ok={html_stats.get('ok', 0)} "
            f"fail={html_stats.get('fail', 0)}"
        )
    n_prev = max(0, preview_lines)
    print(f"\n----- 预览（前 {n_prev} 行）-----\n")
    print("\n".join(lines[:n_prev]))


if __name__ == "__main__":
    main()

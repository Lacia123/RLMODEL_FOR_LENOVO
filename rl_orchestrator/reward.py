"""奖励：可行性 + 覆盖 + 轻量 fit + 搭配 + 终局。

训练信号（每步）::

    reward = 1.2*R_feas + 0.8*R_cov + 0.4*R_fit + 0.3*R_step + 1.0*R_page[+ W_gold*R_gold]

- R_feas: 结构校验。hard（含 uncovered_elements）→ -1；缺必填 → -0.5；仅 soft → 0.2；干净 → 1
- R_cov:  元素覆盖率。全覆盖 → 1；否则 coverage-1（半覆盖约 0，遗留多则负）
- R_fit:  与规则推荐 mode 一致性（同族 0.4，否则 -0.2）
- R_step / R_page: 页内搭配
- 非法 mask 动作额外 -0.5

因此：选错 card → 规则填不完 → uncovered hard → R_feas=-1 且 R_cov<1，形成可学习负信号。
"""

from __future__ import annotations

from typing import Any

from . import config
from .composition import page_composition_score, step_composition_score
from .fill import FillResult
from .modes import rule_select_mode
from .signals import BlockSignals
from .validate import ValidateReport


def _feasibility_reward(report: ValidateReport, fill: FillResult) -> float:
    """结构可行性：hard→-1，缺必填→-0.5，仅 soft→0.2，干净→1。"""
    if report.hard_errors:
        return -1.0
    if fill.missing_required:
        return -0.5
    if report.soft_warnings:
        return 0.2
    return 1.0


def _coverage_reward(
    signals: BlockSignals,
    fill: FillResult,
    report: ValidateReport,
) -> float:
    """元素覆盖奖励；有 uncovered 则 coverage-1，并叠加错配惩罚。"""
    # 主信号：覆盖率（1=全用尽；有遗留则 <1，折到 [-1,1]）
    cov = float(getattr(report, "coverage", 1.0))
    if report.uncovered:
        score = cov - 1.0  # 全遗留 -1；用了 70% → -0.3
    else:
        score = 1.0

    if signals.n_topology > 0 and fill.mode not in {
        "showcase_preview",
        "showcase_list",
        "fallback_column",
        "markdown_passthrough",
    }:
        score -= 0.3
    if signals.content_risk_long and fill.mode in {"stat_metric", "showcase_preview"}:
        score -= 0.5
    if any(w.startswith("card_cannot_hold_images") or w == "dropped_images" for w in report.soft_warnings):
        score -= 0.2
    if signals.can_fill_table and fill.mode != "table_block":
        score -= 0.4
    return float(max(-1.0, min(1.0, score)))


def _fit_reward(mode: str, signals: BlockSignals) -> float:
    """与规则推荐 mode 的一致性：同 mode=1，同族=0.4，否则 -0.2。"""
    rule = rule_select_mode(signals)
    if mode == rule:
        return 1.0
    families = [
        {"stat_metric"},
        {"mistakes_list"},
        {"showcase_preview", "showcase_list", "summary_visual"},
        {"text_note", "fallback_column", "markdown_passthrough"},
        {"table_block"},
        {"service_row"},
        {"paired_media", "hero_block"},
    ]
    for fam in families:
        if mode in fam and rule in fam:
            return 0.4
    return -0.2


def compute_reward(
    mode: str,
    *,
    signals: BlockSignals,
    fill: FillResult,
    report: ValidateReport,
    gold_mode: str | None = None,
    history_before: list[str] | None = None,
    block_index: int = 0,
    n_blocks: int = 1,
    page_done: bool = False,
    history_after: list[str] | None = None,
) -> tuple[float, dict[str, Any]]:
    """加权合成逐步奖励，并返回各项分项 info。"""
    hist_before = history_before or []
    r_feas = _feasibility_reward(report, fill)
    r_cov = _coverage_reward(signals, fill, report)
    r_fit = _fit_reward(mode, signals)
    r_step = step_composition_score(
        mode, hist_before, block_index=block_index, n_blocks=n_blocks
    )
    r_page = 0.0
    if page_done:
        r_page = page_composition_score(history_after or (hist_before + [mode]))

    r_gold = 0.0
    if gold_mode is not None:
        r_gold = 1.0 if mode == gold_mode else -1.0

    reward = (
        config.W_FEAS * r_feas
        + config.W_COV * r_cov
        + config.W_FIT * r_fit
        + config.W_STEP_COMP * r_step
        + config.W_PAGE * r_page
        + (config.W_GOLD * r_gold if gold_mode is not None else 0.0)
    )

    info = {
        "r_feas": r_feas,
        "r_cov": r_cov,
        "r_fit": r_fit,
        "step_composition": r_step,
        "page_composition": r_page,
        "r_gold": r_gold,
        "reward": reward,
        "hard_errors": list(report.hard_errors),
        "soft_warnings": list(report.soft_warnings),
        "uncovered": list(report.uncovered),
        "coverage": float(report.coverage),
        "rule_mode": rule_select_mode(signals),
        "hit": mode == (gold_mode or rule_select_mode(signals)),
        "validate_ok": report.ok,
    }
    return float(reward), info

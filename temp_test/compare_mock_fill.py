"""对比 mock：规则填槽产出 vs 人类标注 PSUIP。

目录约定（--mock 根下）::

    mock/
      source/   原始 Markdown  *.md
      human/    人工标注      *.psuip.md
      rule/     规则填槽产出  *.psuip.md

用法（仓库根）::

    python temp_test/compare_mock_fill.py
    python temp_test/compare_mock_fill.py --mock rl_orchestrator/mock
    python temp_test/compare_mock_fill.py --save-pred
"""

from __future__ import annotations

import argparse
import difflib
import re
import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
if str(_REPO) not in sys.path:
    sys.path.insert(0, str(_REPO))

from rl_orchestrator.env import ModeSelectEnv
from rl_orchestrator.render_psuip import assemble_document

_TAG_RE = re.compile(r"</?([A-Za-z0-9_:-]+)(?:\s[^>]*)?>")
_LAYOUT_ROW_RE = re.compile(r"<layout:row\b", re.I)


def _norm(text: str) -> str:
    """去掉首尾空白、统一换行，压缩多余空行，便于 diff。"""
    lines = [ln.rstrip() for ln in (text or "").replace("\r\n", "\n").split("\n")]
    out: list[str] = []
    blank = False
    for ln in lines:
        if not ln.strip():
            if not blank and out:
                out.append("")
            blank = True
            continue
        blank = False
        out.append(ln.strip() if ln.strip().startswith("<") or ln.strip().startswith("[") else ln)
    return "\n".join(out).strip() + "\n"


def _top_tags(text: str) -> list[str]:
    """提取顶层组件/伪卡标签（忽略 layout:*）。"""
    tags: list[str] = []
    for m in _TAG_RE.finditer(text):
        name = m.group(1)
        if name.startswith("layout:") or name.startswith("/"):
            continue
        # 开标签
        if not m.group(0).startswith("</"):
            if name not in {"layout:root", "layout:column", "layout:row"}:
                tags.append(name)
    # table 伪标签
    for m in re.finditer(r"\[table:[^\]]+\]", text):
        tags.append(m.group(0))
    return tags


def _run_rule(md_text: str) -> tuple[str, list[dict]]:
    env = ModeSelectEnv()
    env.reset(md_text)
    infos: list[dict] = []
    done = False
    while not done:
        action = env.rule_action()
        _, reward, done, info = env.step(action)
        info = dict(info)
        info["reward"] = reward
        infos.append(info)
    psuip = assemble_document(env.fills, modes=env.history)
    return psuip, infos


def compare_one(md_path: Path, gold_path: Path) -> dict:
    raw = md_path.read_text(encoding="utf-8")
    gold = gold_path.read_text(encoding="utf-8")
    pred, infos = _run_rule(raw)
    pred_n = _norm(pred)
    gold_n = _norm(gold)
    identical = pred_n == gold_n
    pred_tags = _top_tags(pred)
    gold_tags = _top_tags(gold)
    diff = list(
        difflib.unified_diff(
            gold_n.splitlines(),
            pred_n.splitlines(),
            fromfile=f"human/{gold_path.name}",
            tofile=f"rule/{md_path.stem}.psuip.md",
            lineterm="",
        )
    )
    return {
        "name": md_path.stem,
        "identical": identical,
        "n_blocks": len(infos),
        "modes": [i.get("mode") for i in infos],
        "cards": [i.get("card") for i in infos],
        "ok": [bool(i.get("validate_ok")) for i in infos],
        "rewards": [float(i.get("reward", 0)) for i in infos],
        "pred_tags": pred_tags,
        "gold_tags": gold_tags,
        "pred": pred,
        "gold": gold,
        "diff": diff[:80],
        "infos": infos,
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="mock 规则填槽 vs 人类标注对比")
    parser.add_argument(
        "--mock",
        type=Path,
        default=_REPO / "rl_orchestrator" / "mock",
        help="mock 根目录（其下应有 source/ human/ rule/）",
    )
    parser.add_argument(
        "--save-pred",
        action="store_true",
        help="把规则产出写到 mock/rule/<stem>.psuip.md",
    )
    args = parser.parse_args(argv)

    mock_dir = args.mock if args.mock.is_absolute() else _REPO / args.mock
    if not mock_dir.is_dir():
        raise SystemExit(f"mock 目录不存在: {mock_dir}")

    source_dir = mock_dir / "source"
    human_dir = mock_dir / "human"
    rule_dir = mock_dir / "rule"

    # 兼容旧扁平布局：若尚无 source/，则仍从 mock 根收集 *.md
    if source_dir.is_dir():
        md_files = sorted(p for p in source_dir.glob("*.md") if not p.name.endswith(".psuip.md"))
    else:
        md_files = sorted(
            p
            for p in mock_dir.glob("*.md")
            if not p.name.endswith(".psuip.md") and not p.name.endswith(".rule.psuip.md")
        )
        human_dir = mock_dir
        rule_dir = mock_dir

    if not md_files:
        raise SystemExit(f"未找到原始 md: {source_dir if source_dir.is_dir() else mock_dir}")

    results = []
    print(f"mock={mock_dir} source={len(md_files)} files\n")

    for md in md_files:
        if human_dir == mock_dir:
            gold = human_dir / f"{md.stem}.psuip.md"
            rule_out = rule_dir / f"{md.stem}.rule.psuip.md"
        else:
            gold = human_dir / f"{md.stem}.psuip.md"
            rule_out = rule_dir / f"{md.stem}.psuip.md"
        if not gold.exists():
            print(f"[SKIP] {md.name} 无对应 human/{gold.name}")
            continue
        r = compare_one(md, gold)
        results.append(r)
        if args.save_pred:
            rule_dir.mkdir(parents=True, exist_ok=True)
            rule_out.write_text(r["pred"], encoding="utf-8")

        status = "MATCH" if r["identical"] else "DIFF"
        print("=" * 72)
        print(f"[{status}] {r['name']}  blocks={r['n_blocks']}")
        print(f"  rule modes : {r['modes']}")
        print(f"  rule cards : {r['cards']}")
        print(f"  validate_ok: {r['ok']}")
        print(f"  rewards    : {[round(x, 3) for x in r['rewards']]}")
        print(f"  gold tags  : {r['gold_tags']}")
        print(f"  pred tags  : {r['pred_tags']}")
        if not r["identical"]:
            print("  --- unified diff (human → rule, truncated) ---")
            for line in r["diff"][:60]:
                print("  " + line)
            if len(r["diff"]) > 60:
                print(f"  ... ({len(r['diff']) - 60} more diff lines)")
        print()

    n = len(results)
    n_match = sum(1 for r in results if r["identical"])
    n_all_ok = sum(1 for r in results if all(r["ok"]))
    print("=" * 72)
    print(f"summary: {n_match}/{n} exact match; {n_all_ok}/{n} all blocks validate_ok")
    for r in results:
        tag = "OK " if r["identical"] else "DIFF"
        print(
            f"  {tag} {r['name']}: modes={r['modes']} "
            f"gold_cards≈{r['gold_tags']} pred_cards≈{r['pred_tags']}"
        )


if __name__ == "__main__":
    main()

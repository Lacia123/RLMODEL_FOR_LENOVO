"""轨迹采集。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable

import torch

from . import config
from .env import ModeSelectEnv
from .model import ModeSelectActorCritic
from .modes import rule_select_mode
from .ppo import RolloutBatch
from .signals import extract_block_signals


def iter_markdown_files(data_dir: Path | str) -> list[Path]:
    """递归列出训练用 *.md（跳过 psuip/modes/指定目录名）。"""
    root = Path(data_dir)
    if not root.exists():
        return []
    skip = getattr(config, "DATA_SKIP_DIR_NAMES", frozenset())
    files: list[Path] = []
    for path in sorted(root.rglob("*.md")):
        if not path.is_file():
            continue
        if path.name.endswith(".psuip.md") or path.name.endswith(".modes.txt"):
            continue
        if skip and any(part in skip for part in path.parts):
            continue
        files.append(path)
    return files


def _load_optional_gold(md_path: Path, n_blocks: int) -> list[str | None] | None:
    """若存在旁路 *.modes.txt 则加载为金标 mode 列表。"""
    gold_path = md_path.with_suffix(".modes.txt")
    if not gold_path.exists():
        # 也尝试 stem.modes.txt
        gold_path = md_path.parent / f"{md_path.stem}.modes.txt"
    if not gold_path.exists():
        return None
    lines = [ln.strip() for ln in gold_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not lines:
        return None
    gold: list[str | None] = list(lines[:n_blocks])
    if len(gold) < n_blocks:
        gold.extend([None] * (n_blocks - len(gold)))
    return gold


def rollout_document(
    model: ModeSelectActorCritic,
    markdown_text: str,
    *,
    device: torch.device | None = None,
    gold_modes: list[str | None] | None = None,
    deterministic: bool = False,
    use_rule_as_gold: bool | None = None,
) -> tuple[RolloutBatch, dict[str, Any]]:
    """对单篇 Markdown 采完整 episode 轨迹，并返回摘要统计。"""
    device = device or config.DEVICE
    use_rule_as_gold = config.USE_RULE_AS_GOLD if use_rule_as_gold is None else use_rule_as_gold

    env = ModeSelectEnv()
    obs = env.reset(markdown_text)

    if gold_modes is None and use_rule_as_gold:
        gold_modes = [
            rule_select_mode(extract_block_signals(block)) for block in env.blocks
        ]
        # obs：首块（block_index=0）的固定维观测向量（见 features.OBS_DIM）：
        #   [块特征] 元素类型直方图(20) + 填槽可行性标量(20)
        #   [页上下文] 进度/剩余块/连续stat/heavy比例/多样性(5) + 上一mode one-hot(11，reset 后 history 为空故全 0)
        obs = env.reset(markdown_text, gold_modes=gold_modes)

    batch = RolloutBatch()
    infos: list[dict[str, Any]] = []
    done = False
    model.eval()

    while not done:
        mask = env.current_mask()
        obs_t = torch.tensor([obs], dtype=torch.float32, device=device)
        mask_t = torch.tensor([mask], dtype=torch.float32, device=device)
        with torch.no_grad():
            action_t, logp_t, value_t = model.act(
                obs_t, action_mask=mask_t, deterministic=deterministic
            )
        action = int(action_t.item())
        next_obs, reward, done, info = env.step(action)
        batch.obs.append(list(obs))
        batch.actions.append(action)
        batch.log_probs.append(float(logp_t.item()))
        batch.rewards.append(float(reward))
        batch.values.append(float(value_t.item()))
        batch.dones.append(bool(done))
        batch.masks.append(list(mask))
        infos.append(info)
        obs = next_obs if next_obs is not None else obs

    n = max(len(infos), 1)
    summary = {
        "n_steps": len(batch),
        "episode_reward": float(sum(batch.rewards)),
        "modes": [i.get("mode") for i in infos],
        "cards": [i.get("card") for i in infos],
        "hit_rate": float(sum(1 for i in infos if i.get("hit")) / n),
        "validate_ok_rate": float(sum(1 for i in infos if i.get("validate_ok")) / n),
        "mean_local_feas": float(sum(float(i.get("r_feas", 0)) for i in infos) / n),
        "page_composition": float(infos[-1].get("page_composition", 0.0)) if infos else 0.0,
        "fills": list(env.fills),
        "infos": infos,
    }
    return batch, summary


def rollout_files(
    model: ModeSelectActorCritic,
    files: Iterable[Path],
    *,
    device: torch.device | None = None,
    deterministic: bool = False,
) -> tuple[RolloutBatch, dict[str, float]]:
    """对多篇文件依次 rollout，合并轨迹并汇总均值指标。"""
    device = device or config.DEVICE
    merged = RolloutBatch()
    ep_rewards: list[float] = []
    hit_rates: list[float] = []
    ok_rates: list[float] = []
    page_cs: list[float] = []

    for path in files:
        text = path.read_text(encoding="utf-8")
        probe = ModeSelectEnv()
        probe.reset(text)
        gold = _load_optional_gold(path, probe.n_blocks)
        batch, summary = rollout_document(
            model,
            text,
            device=device,
            gold_modes=gold,
            deterministic=deterministic,
        )
        merged.extend(batch)
        ep_rewards.append(summary["episode_reward"])
        hit_rates.append(summary["hit_rate"])
        ok_rates.append(summary["validate_ok_rate"])
        page_cs.append(summary["page_composition"])

    n = max(len(ep_rewards), 1)
    stats = {
        "n_docs": float(len(ep_rewards)),
        "n_steps": float(len(merged)),
        "mean_episode_reward": float(sum(ep_rewards) / n),
        "mean_hit_rate": float(sum(hit_rates) / n),
        "mean_validate_ok": float(sum(ok_rates) / n),
        "mean_page_composition": float(sum(page_cs) / n),
    }
    return merged, stats

"""
轨迹采集：Markdown 文档 → CardSelectEnv → (obs, action, logp, reward, value, done)
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable

import torch

from . import config
from .env import CardSelectEnv
from .model import CardSelectActorCritic
from .ppo import RolloutBatch
from .reward import rule_select_card


def iter_markdown_files(data_dir: Path | str) -> list[Path]:
    root = Path(data_dir)
    if not root.exists():
        return []
    skip = getattr(config, "DATA_SKIP_DIR_NAMES", frozenset())
    files: list[Path] = []
    for path in sorted(root.rglob("*.md")):
        if not path.is_file():
            continue
        if skip and any(part in skip for part in path.parts):
            continue
        files.append(path)
    return files


def _load_optional_gold(md_path: Path, n_blocks: int) -> list[str | None] | None:
    """
    可选金标文件：同名 ``*.cards.txt``，每行一个 card 名，与块顺序对齐。
    不存在则返回 None（走纯 reward shaping / 规则伪标）。
    """
    gold_path = md_path.with_suffix(".cards.txt")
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
    model: CardSelectActorCritic,
    markdown_text: str,
    *,
    device: torch.device | None = None,
    gold_cards: list[str | None] | None = None,
    deterministic: bool = False,
    use_rule_as_gold: bool | None = None,
) -> tuple[RolloutBatch, dict[str, Any]]:
    """对单篇文档采集一条 episode。"""
    device = device or config.DEVICE
    use_rule_as_gold = config.USE_RULE_AS_GOLD if use_rule_as_gold is None else use_rule_as_gold

    env = CardSelectEnv()
    obs = env.reset(markdown_text)

    # 规则伪金标：先用规则扫一遍块（不改变 env 状态需重新 reset）
    if gold_cards is None and use_rule_as_gold:
        gold_cards = [rule_select_card(block) for block in env.blocks]
        obs = env.reset(markdown_text, gold_cards=gold_cards)

    batch = RolloutBatch()
    infos: list[dict[str, Any]] = []
    done = False
    model.eval()

    while not done:
        obs_t = torch.tensor([obs], dtype=torch.float32, device=device)
        with torch.no_grad():
            action_t, logp_t, value_t = model.act(obs_t, deterministic=deterministic)
        action = int(action_t.item())
        log_prob = float(logp_t.item())
        value = float(value_t.item())

        next_obs, reward, done, info = env.step(action)
        batch.obs.append(list(obs))
        batch.actions.append(action)
        batch.log_probs.append(log_prob)
        batch.rewards.append(float(reward))
        batch.values.append(value)
        batch.dones.append(bool(done))
        infos.append(info)
        obs = next_obs if next_obs is not None else obs

    n = max(len(infos), 1)
    local_rs = [float(i.get("local_reward", 0.0)) for i in infos]
    step_cs = [float(i.get("step_composition", 0.0)) for i in infos]
    page_cs = [float(i.get("page_composition", 0.0)) for i in infos if i.get("page_done") or i.get("mode") == "page"]
    if not page_cs and infos:
        # 终局 page 分挂在最后一步
        page_cs = [float(infos[-1].get("page_composition", 0.0))]

    summary = {
        "n_steps": len(batch),
        "episode_reward": float(sum(batch.rewards)),
        "cards": [info.get("card") for info in infos],
        "rule_cards": [info.get("rule_card") for info in infos],
        "hit_rate": float(sum(1 for i in infos if i.get("hit")) / n),
        "mean_local_reward": float(sum(local_rs) / n),
        "mean_step_composition": float(sum(step_cs) / n),
        "page_composition": float(sum(page_cs) / max(len(page_cs), 1)),
    }
    return batch, summary


def rollout_files(
    model: CardSelectActorCritic,
    files: Iterable[Path],
    *,
    device: torch.device | None = None,
    deterministic: bool = False,
) -> tuple[RolloutBatch, dict[str, float]]:
    """多文档采集并汇总指标。"""
    device = device or config.DEVICE
    merged = RolloutBatch()
    ep_rewards: list[float] = []
    hit_rates: list[float] = []
    local_rs: list[float] = []
    step_cs: list[float] = []
    page_cs: list[float] = []

    for path in files:
        text = path.read_text(encoding="utf-8")
        # 先 reset 拿块数，再决定 gold
        probe = CardSelectEnv()
        probe.reset(text)
        gold = _load_optional_gold(path, probe.n_blocks)

        batch, summary = rollout_document(
            model,
            text,
            device=device,
            gold_cards=gold,
            deterministic=deterministic,
        )
        merged.extend(batch)
        ep_rewards.append(summary["episode_reward"])
        hit_rates.append(summary["hit_rate"])
        local_rs.append(summary["mean_local_reward"])
        step_cs.append(summary["mean_step_composition"])
        page_cs.append(summary["page_composition"])

    n = max(len(ep_rewards), 1)
    stats = {
        "n_docs": float(len(ep_rewards)),
        "n_steps": float(len(merged)),
        "mean_episode_reward": float(sum(ep_rewards) / n),
        "mean_hit_rate": float(sum(hit_rates) / n),
        "mean_local_reward": float(sum(local_rs) / n),
        "mean_step_composition": float(sum(step_cs) / n),
        "mean_page_composition": float(sum(page_cs) / n),
    }
    return merged, stats

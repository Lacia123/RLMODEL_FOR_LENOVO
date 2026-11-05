"""使用训练好的策略模型做确定性推理并输出动作计划。"""

from __future__ import annotations

import argparse
from pathlib import Path

import torch

from .env import SlabLayoutPlanningEnv
from .model import PlannerActorCritic
from .renderer import render_page_psuip


def load_model(checkpoint_path: str | Path, env: SlabLayoutPlanningEnv, device: torch.device) -> PlannerActorCritic:
    payload = torch.load(checkpoint_path, map_location=device)
    model = PlannerActorCritic(
        obs_dim=payload["obs_dim"],
        action_dim=payload["action_dim"],
    ).to(device)
    model.load_state_dict(payload["model_state_dict"])
    model.eval()
    return model


def infer_page(
    env: SlabLayoutPlanningEnv,
    model: PlannerActorCritic,
    device: torch.device,
    page_id: str,
) -> tuple[list[dict[str, str]], str]:
    obs, info = env.reset(page_id)
    done = False
    trace: list[dict[str, str]] = []
    while not done:
        obs_tensor = torch.tensor([obs], dtype=torch.float32, device=device)
        mask_tensor = torch.tensor([info["action_mask"]], dtype=torch.float32, device=device)
        action, _, _ = model.act(obs_tensor, mask_tensor, deterministic=True)
        obs, reward, terminated, truncated, next_info = env.step(int(action.item()))
        trace.append(
            {
                "phase": info["phase"],
                "predicted": next_info["predicted_token"],
                # gold 必须读取“动作执行前”的 phase 信息；
                # 如果读取 next_info，最后一步会因为 episode 已结束而变成 None。
                "gold": info.get("gold_token") or "",
                "reward_reason": next_info["reward_reason"],
                "matched": str(next_info["matched"]),
                "reward": f"{reward:.3f}",
            }
        )
        info = next_info
        done = terminated or truncated
    plan = env.export_plan()
    if env.state is None or plan["page_template"] is None:
        raise RuntimeError("推理结束后无法导出页面计划")
    psuip = render_page_psuip(env.state.sample, plan["page_template"], plan["decisions"])
    return trace, psuip


def main() -> None:
    parser = argparse.ArgumentParser(description="RL_GPT 推理")
    parser.add_argument("--checkpoint", required=True)
    parser.add_argument("--page-id", default=None)
    parser.add_argument("--expect-dir", default=str(Path(__file__).resolve().parents[1] / "expect"))
    parser.add_argument("--cpu", action="store_true")
    args = parser.parse_args()

    device = torch.device("cuda" if torch.cuda.is_available() and not args.cpu else "cpu")
    env = SlabLayoutPlanningEnv(args.expect_dir)
    model = load_model(args.checkpoint, env, device)

    page_ids = [args.page_id] if args.page_id else env.sample_ids()
    for page_id in page_ids:
        print(f"== {page_id} ==")
        trace, psuip = infer_page(env, model, device, page_id)
        for item in trace:
            print(
                f"{item['phase']:>5} | pred={item['predicted']:<48} "
                f"| gold={item['gold']:<48} | matched={item['matched']}"
            )
        print(psuip)


if __name__ == "__main__":
    main()

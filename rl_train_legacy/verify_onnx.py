"""
对比 PyTorch checkpoint 与 onnx_export 中逐卡 ONNX 的 policy/value 输出。

用法（仓库根目录）:
    python -m rl_train_legacy_legacy.verify_onnx
    python -m rl_train_legacy_legacy.verify_onnx --onnx_dir rl_train_legacy/onnx_export --cases 8
"""

from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np
import onnxruntime as ort
import torch


def _repo_root() -> str:
    return os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def _load_meta(onnx_dir: str) -> dict:
    meta_path = os.path.join(onnx_dir, "meta.json")
    with open(meta_path, "r", encoding="utf-8") as f:
        return json.load(f)


def _load_pytorch(model_path: str, meta: dict, device: str = "cpu"):
    here = os.path.dirname(os.path.abspath(__file__))
    repo_root = os.path.dirname(here)
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)

    if __package__ in {None, ""}:
        from model2 import EnhancedTokenActorCriticV7
    else:
        from .model2 import EnhancedTokenActorCriticV7

    cards = meta["cards"]
    model = EnhancedTokenActorCriticV7(
        num_element_types=int(meta["num_element_types"]),
        num_card_types=int(meta["num_card_types"]),
        num_labels=int(meta["max_labels"]),
        action_dims={k: int(v) for k, v in cards.items()},
    )
    ckpt = torch.load(model_path, map_location=device)
    state = ckpt["model"] if isinstance(ckpt, dict) and "model" in ckpt else ckpt
    model.load_state_dict(state, strict=True)
    model.to(device)
    model.eval()
    return model


def _rand_state(meta: dict, rng: np.random.Generator, device: str = "cpu") -> dict:
    max_labels = int(meta["max_labels"])
    ctx_type_dim = int(meta["dim_ctx_type"])
    num_elem = int(meta["num_element_types"])
    num_card = int(meta["num_card_types"])

    label_status = rng.integers(0, 2, size=(1, max_labels * 2)).astype(np.float32)
    num = rng.random((1, int(meta["dim_num"])), dtype=np.float32)
    binary = rng.integers(0, 2, size=(1, int(meta["dim_binary"]))).astype(np.float32)
    struct = rng.random((1, int(meta["dim_struct"])), dtype=np.float32)
    ctx_num = rng.random((1, int(meta["dim_ctx_num"])), dtype=np.float32)
    ctx_type = rng.integers(0, 5, size=(1, ctx_type_dim)).astype(np.float32)

    return {
        "Element Type ID": torch.tensor([int(rng.integers(0, num_elem))], dtype=torch.long, device=device),
        "Card Type ID": torch.tensor([int(rng.integers(0, num_card))], dtype=torch.long, device=device),
        "Label Status Vector": torch.from_numpy(label_status).to(device),
        "Num": torch.from_numpy(num).to(device),
        "Binary": torch.from_numpy(binary).to(device),
        "Struct": torch.from_numpy(struct).to(device),
        "Ctx Num": torch.from_numpy(ctx_num).to(device),
        "Ctx Type": torch.from_numpy(ctx_type).to(device),
    }


def _to_numpy_batch(state: dict) -> dict:
    return {
        "element_type_id": state["Element Type ID"].detach().cpu().numpy().astype(np.int64),
        "card_type_id": state["Card Type ID"].detach().cpu().numpy().astype(np.int64),
        "label_status_vector": state["Label Status Vector"].detach().cpu().numpy().astype(np.float32),
        "num": state["Num"].detach().cpu().numpy().astype(np.float32),
        "binary": state["Binary"].detach().cpu().numpy().astype(np.float32),
        "struct": state["Struct"].detach().cpu().numpy().astype(np.float32),
        "ctx_num": state["Ctx Num"].detach().cpu().numpy().astype(np.float32),
        "ctx_type": state["Ctx Type"].detach().cpu().numpy().astype(np.float32),
    }


def _run_onnx(session: ort.InferenceSession, feeds: dict):
    outs = session.run(None, feeds)
    # export: output_names = ["policy", "value"]
    policy = np.asarray(outs[0], dtype=np.float32)
    value = np.asarray(outs[1], dtype=np.float32)
    return policy, value


def verify(
    model_path: str,
    onnx_dir: str,
    cases: int = 8,
    seed: int = 0,
    atol: float = 1e-4,
    rtol: float = 1e-4,
) -> dict:
    meta = _load_meta(onnx_dir)
    if not model_path:
        model_path = meta.get("model_path", "")
    if not os.path.isfile(model_path):
        raise FileNotFoundError(f"PyTorch model not found: {model_path}")

    device = "cpu"
    model = _load_pytorch(model_path, meta, device=device)
    rng = np.random.default_rng(seed)

    so = ort.SessionOptions()
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

    per_card = []
    all_ok = True
    for card_name, action_dim in meta["cards"].items():
        onnx_path = os.path.join(onnx_dir, f"{card_name}.onnx")
        if not os.path.isfile(onnx_path):
            per_card.append({"card": card_name, "ok": False, "error": f"missing {onnx_path}"})
            all_ok = False
            continue

        session = ort.InferenceSession(onnx_path, sess_options=so, providers=["CPUExecutionProvider"])
        max_pol = 0.0
        max_val = 0.0
        argmax_mismatch = 0
        case_ok = 0

        for _ in range(cases):
            state = _rand_state(meta, rng, device=device)
            with torch.no_grad():
                logits, value = model(state, card_name)
            if isinstance(logits, (tuple, list)):
                # 当前导出均为单头；若出现双头则取 label 头
                logits = logits[1]
            pt_policy = logits.detach().cpu().numpy().astype(np.float32)
            pt_value = value.detach().cpu().numpy().astype(np.float32)

            feeds = _to_numpy_batch(state)
            onnx_policy, onnx_value = _run_onnx(session, feeds)

            if pt_policy.shape != onnx_policy.shape:
                raise RuntimeError(
                    f"{card_name}: policy shape mismatch pt={pt_policy.shape} onnx={onnx_policy.shape}"
                )
            if int(action_dim) != int(pt_policy.shape[-1]):
                raise RuntimeError(
                    f"{card_name}: meta action_dim={action_dim} != policy dim={pt_policy.shape[-1]}"
                )

            d_pol = float(np.max(np.abs(pt_policy - onnx_policy)))
            d_val = float(np.max(np.abs(pt_value - onnx_value)))
            max_pol = max(max_pol, d_pol)
            max_val = max(max_val, d_val)

            if int(np.argmax(pt_policy.reshape(-1))) != int(np.argmax(onnx_policy.reshape(-1))):
                argmax_mismatch += 1

            if np.allclose(pt_policy, onnx_policy, atol=atol, rtol=rtol) and np.allclose(
                pt_value, onnx_value, atol=atol, rtol=rtol
            ):
                case_ok += 1

        ok = (case_ok == cases) and (argmax_mismatch == 0)
        all_ok = all_ok and ok
        per_card.append(
            {
                "card": card_name,
                "action_dim": int(action_dim),
                "cases": cases,
                "cases_allclose": case_ok,
                "argmax_mismatch": argmax_mismatch,
                "max_abs_policy": max_pol,
                "max_abs_value": max_val,
                "ok": ok,
            }
        )

    summary = {
        "model_path": os.path.abspath(model_path),
        "onnx_dir": os.path.abspath(onnx_dir),
        "cases_per_card": cases,
        "atol": atol,
        "rtol": rtol,
        "all_ok": all_ok,
        "cards": per_card,
    }
    return summary


def main():
    parser = argparse.ArgumentParser(description="Verify ONNX vs PyTorch RL model outputs")
    parser.add_argument(
        "--model_path",
        default="",
        help="PyTorch .pth；默认读 onnx_dir/meta.json 的 model_path",
    )
    parser.add_argument(
        "--onnx_dir",
        default=os.path.join(os.path.dirname(__file__), "onnx_export"),
    )
    parser.add_argument("--cases", type=int, default=8)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--atol", type=float, default=1e-4)
    parser.add_argument("--rtol", type=float, default=1e-4)
    args = parser.parse_args()

    summary = verify(
        model_path=args.model_path,
        onnx_dir=args.onnx_dir,
        cases=args.cases,
        seed=args.seed,
        atol=args.atol,
        rtol=args.rtol,
    )

    print("\n===== ONNX vs PyTorch =====")
    print(json.dumps({k: summary[k] for k in ("model_path", "onnx_dir", "cases_per_card", "atol", "rtol", "all_ok")}, ensure_ascii=False, indent=2))
    print("\nPer card:")
    for row in summary["cards"]:
        flag = "OK" if row.get("ok") else "FAIL"
        if "error" in row:
            print(f"  [{flag}] {row['card']}: {row['error']}")
        else:
            print(
                f"  [{flag}] {row['card']}: "
                f"max|d_policy|={row['max_abs_policy']:.3e} "
                f"max|d_value|={row['max_abs_value']:.3e} "
                f"argmax_mismatch={row['argmax_mismatch']} "
                f"allclose={row['cases_allclose']}/{row['cases']}"
            )

    out_path = os.path.join(args.onnx_dir, "verify_report.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print(f"\nReport saved: {out_path}")
    if not summary["all_ok"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

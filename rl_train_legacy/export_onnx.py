"""
将 PyTorch RL 模型按 card_type 拆分导出为 ONNX 文件。
所有维度（num_element_types、max_labels、action_dims）均从 checkpoint 权重自动推断。

用法（在 Lenovo_rlmodel 根目录）：
    python -m rl_train_legacy_legacy.export_onnx \
        --model_path rl_train_legacy/Model/<run>/model2_epoch_200.pth \
        --output_dir rl_train_legacy/onnx_export \
        [--opset 17]
"""

import argparse
import collections
import json
import os
import re
import sys

import torch
import torch.nn as nn


# ── 与 model2.py / state_rl.py 固定一致的维度常量 ──
_DIM_NUM = 2
_DIM_BINARY = 10
_DIM_STRUCT = 10
_DIM_CTX_NUM = 4


def _infer_from_checkpoint(model_path: str):
    """
    从 checkpoint 张量形状推断所有维度，返回：
      num_element_types, num_card_types, max_labels,
      card_action_dims (OrderedDict), ctx_type_dim
    """
    ckpt = torch.load(model_path, map_location="cpu")
    w = ckpt["model"]

    # 1) elem_embed.weight: [num_element_types, 16]
    num_element_types = w["state_encoder.elem_embed.weight"].shape[0]

    # 2) status_proj.0.weight: [16, max_labels*2]
    max_labels = w["state_encoder.status_proj.0.weight"].shape[1] // 2

    # 3) policy_heads.*.weight: [num_actions, 512]
    head_pat = re.compile(r"^policy_heads\.(.+)\.weight$")
    card_action_dims = collections.OrderedDict()
    for key in sorted(w.keys()):
        m = head_pat.match(key)
        if not m:
            continue
        safe_name = m.group(1)
        num_actions = w[key].shape[0]
        # 将 safe_key 反向映射为原始 card_type_name
        # safe_name 是 card_type_name.replace('[','').replace(']','').replace(':','_')
        # 由于当前 Slab 卡名不含特殊字符，直接还原
        card_action_dims[safe_name] = num_actions

    # 4) ctx_type: 推测等于 num_element_types（与 TYPE_LIST 长度一致）
    ctx_type_dim = num_element_types

    num_card_types = len(card_action_dims)

    return num_element_types, num_card_types, max_labels, card_action_dims, ctx_type_dim


def _load_model_for_export(
    model_path: str,
    num_element_types: int,
    num_card_types: int,
    max_labels: int,
    card_action_dims: dict,
    device: str = "cpu",
):
    """
    按推断出的维度构建 EnhancedTokenActorCriticV7 并加载权重。
    """
    here = os.path.dirname(os.path.abspath(__file__))
    repo_root = os.path.dirname(here)
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)
    if __package__ in {None, ""}:
        from model2 import EnhancedTokenActorCriticV7
    else:
        from .model2 import EnhancedTokenActorCriticV7

    model = EnhancedTokenActorCriticV7(
        num_element_types=num_element_types,
        num_card_types=num_card_types,
        num_labels=max_labels,
        action_dims=dict(card_action_dims),
    )
    model.to(device)

    ckpt = torch.load(model_path, map_location=device)
    model.load_state_dict(ckpt["model"], strict=True)
    model.eval()
    return model


def _build_dummy_inputs(
    max_labels: int,
    ctx_type_dim: int,
    device: str = "cpu",
):
    return {
        "Element Type ID": torch.zeros(1, dtype=torch.long, device=device),
        "Card Type ID": torch.zeros(1, dtype=torch.long, device=device),
        "Label Status Vector": torch.zeros(1, max_labels * 2, dtype=torch.float32, device=device),
        "Num": torch.zeros(1, _DIM_NUM, dtype=torch.float32, device=device),
        "Binary": torch.zeros(1, _DIM_BINARY, dtype=torch.float32, device=device),
        "Struct": torch.zeros(1, _DIM_STRUCT, dtype=torch.float32, device=device),
        "Ctx Num": torch.zeros(1, _DIM_CTX_NUM, dtype=torch.float32, device=device),
        "Ctx Type": torch.zeros(1, ctx_type_dim, dtype=torch.float32, device=device),
    }


class _OnnxExportWrapper(nn.Module):
    def __init__(self, model: nn.Module, card_type_name: str):
        super().__init__()
        self.model = model
        self.card_type_name = card_type_name

    def forward(
        self,
        element_type_id,
        card_type_id,
        label_status_vector,
        num,
        binary,
        struct,
        ctx_num,
        ctx_type,
    ):
        state_dict = {
            "Element Type ID": element_type_id,
            "Card Type ID": card_type_id,
            "Label Status Vector": label_status_vector,
            "Num": num,
            "Binary": binary,
            "Struct": struct,
            "Ctx Num": ctx_num,
            "Ctx Type": ctx_type,
        }
        logits, value = self.model(state_dict, self.card_type_name)
        return logits, value


def export_one_card(
    model: nn.Module,
    card_type_name: str,
    max_labels: int,
    ctx_type_dim: int,
    output_path: str,
    device: str = "cpu",
    opset_version: int = 17,
):
    wrapper = _OnnxExportWrapper(model, card_type_name).to(device).eval()
    dummy = _build_dummy_inputs(max_labels, ctx_type_dim, device)

    input_names = [
        "element_type_id",
        "card_type_id",
        "label_status_vector",
        "num",
        "binary",
        "struct",
        "ctx_num",
        "ctx_type",
    ]
    output_names = ["policy", "value"]

    dynamic_axes = {}
    for name in input_names:
        dynamic_axes[name] = {0: "batch"}
    for name in output_names:
        dynamic_axes[name] = {0: "batch"}

    torch.onnx.export(
        wrapper,
        (
            dummy["Element Type ID"],
            dummy["Card Type ID"],
            dummy["Label Status Vector"],
            dummy["Num"],
            dummy["Binary"],
            dummy["Struct"],
            dummy["Ctx Num"],
            dummy["Ctx Type"],
        ),
        output_path,
        input_names=input_names,
        output_names=output_names,
        dynamic_axes=dynamic_axes,
        opset_version=opset_version,
        export_params=True,
        do_constant_folding=True,
    )
    print(f"  [OK] {card_type_name} -> {os.path.basename(output_path)}")


def main():
    parser = argparse.ArgumentParser(description="Export RL model to per-card ONNX files")
    parser.add_argument("--model_path", required=True)
    parser.add_argument("--output_dir", required=True)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--opset", type=int, default=17)
    args = parser.parse_args()

    os.makedirs(args.output_dir, exist_ok=True)

    print("Inferring dimensions from checkpoint ...")
    num_elem, num_card, max_labels, card_dims, ctx_type_dim = _infer_from_checkpoint(
        args.model_path
    )
    print(
        f"  num_element_types={num_elem}  num_card_types={num_card}"
        f"  max_labels={max_labels}  ctx_type_dim={ctx_type_dim}"
    )
    for name, dim in card_dims.items():
        print(f"    {name}: {dim}")

    model = _load_model_for_export(
        args.model_path, num_elem, num_card, max_labels, card_dims, args.device
    )

    # ── meta.json ──
    meta = {
        "model_path": os.path.abspath(args.model_path),
        "num_element_types": num_elem,
        "num_card_types": num_card,
        "max_labels": max_labels,
        "dim_num": _DIM_NUM,
        "dim_binary": _DIM_BINARY,
        "dim_struct": _DIM_STRUCT,
        "dim_ctx_num": _DIM_CTX_NUM,
        "dim_ctx_type": ctx_type_dim,
        "cards": {name: int(dim) for name, dim in card_dims.items()},
    }
    meta_path = os.path.join(args.output_dir, "meta.json")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    print(f"\nmeta.json -> {meta_path}")

    # ── 逐卡导出 ──
    print(f"\nExporting {len(card_dims)} ONNX files ...")
    for card_name in card_dims:
        safe_name = card_name.replace("[", "").replace("]", "").replace(":", "_")
        out_path = os.path.join(args.output_dir, f"{safe_name}.onnx")
        export_one_card(
            model, card_name, max_labels, ctx_type_dim,
            out_path, args.device, args.opset,
        )

    print(f"\nDone. {len(card_dims)} ONNX files in {args.output_dir}")


if __name__ == "__main__":
    main()

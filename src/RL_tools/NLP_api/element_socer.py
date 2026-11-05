from __future__ import annotations

import json
import os
from typing import Any, Dict, List
from urllib import error, request

# Step3 blocks 输入目录（由 tools2 pipeline 导出）
step3_blocks_dir = r"C:\songql\songql2\MY_test_lab\topic_clustering\rl\env_online_data\rl\tools2\temp\md_step3_blocks"
# 临时输出目录（用于保存拆分后的单块 payload，便于调试打分接口）
out_dir = r"C:\songql\songql2\MY_test_lab\topic_clustering\rl\env_online_data\rl\tools2\NLP_api\temp"


def split_blocks_from_json_file(json_path: str) -> List[Dict[str, Any]]:
    """
    读取一整个 step3 blocks JSON 文件，并拆分为“单块请求体”列表。

    输入格式示例:
    {
      "blocks": [
        [[{"type": "...", "raw_text": "..."}]],
        [[{"type": "...", "raw_text": "..."}]]
      ]
    }

    返回格式:
    [
      {"blocks": [ [[{...}]] ]},
      {"blocks": [ [[{...}]] ]},
      ...
    ]
    """
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    blocks = data.get("blocks", [])
    if not isinstance(blocks, list):
        raise ValueError(f"invalid blocks format in: {json_path}")

    payloads: List[Dict[str, Any]] = []
    for idx, block in enumerate(blocks):
        if not isinstance(block, list):
            print(f"[WARN] skip invalid block index={idx} in {json_path}")
            continue
        payloads.append({"blocks": [block]})
    return payloads


def score_blocks_by_api(
    payloads: List[Dict[str, Any]],
    url: str = "http://36.138.56.246:8001/score/blocks",
) -> List[Dict[str, Any]]:
    """
    依次对每个块调用打分接口，并返回结构化结果。
    """
    results: List[Dict[str, Any]] = []
    for idx, payload in enumerate(payloads):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = request.Request(
            url=url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=30) as resp:
                resp_body = resp.read().decode("utf-8")
            resp_json = json.loads(resp_body)
            results.append(
                {
                    "index": idx,
                    "payload": payload,
                    "success": True,
                    "response": resp_json,
                    "error": "",
                }
            )
        except (error.URLError, TimeoutError, json.JSONDecodeError, OSError) as ex:
            results.append(
                {
                    "index": idx,
                    "payload": payload,
                    "success": False,
                    "response": {},
                    "error": str(ex),
                }
            )
    return results


def main() -> None:
    # 单文件测试模式：先固定一个 JSON 做拆分验证。
    os.makedirs(out_dir, exist_ok=True)

    test_file = r"股票分析报告_苹果华为联想.json"
    json_path = os.path.join(step3_blocks_dir, test_file)
    if not os.path.isfile(json_path):
        raise FileNotFoundError(f"test file not found: {json_path}")

    payloads = split_blocks_from_json_file(json_path)
    print(f"[TEST OK] {test_file} -> split payload count: {len(payloads)}")
    score_results = score_blocks_by_api(payloads)
    success_count = sum(1 for item in score_results if item.get("success"))
    print(f"[SCORE] success={success_count}/{len(score_results)}")
    failed_items = [item for item in score_results if not item.get("success")]
    summary = {
        "file": test_file,
        "total_blocks": len(payloads),
        "success_count": success_count,
        "failed_count": len(failed_items),
        "failed_indices": [item.get("index") for item in failed_items],
    }
    print("[SUMMARY]")
    print(json.dumps(summary, ensure_ascii=False, indent=2))

    # 结构化落盘：既保留拆分后的 payload，也保留完整打分结果，便于复现与排查。
    split_out_path = os.path.join(out_dir, f"{os.path.splitext(test_file)[0]}_split_blocks.json")
    with open(split_out_path, "w", encoding="utf-8") as f:
        json.dump(payloads, f, ensure_ascii=False, indent=2)
    print(f"split_output: {split_out_path}")

    score_out_path = os.path.join(out_dir, f"{os.path.splitext(test_file)[0]}_score_results.json")
    with open(score_out_path, "w", encoding="utf-8") as f:
        json.dump(score_results, f, ensure_ascii=False, indent=2)
    print(f"score_output: {score_out_path}")

    summary_out_path = os.path.join(out_dir, f"{os.path.splitext(test_file)[0]}_summary.json")
    with open(summary_out_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print(f"summary_output: {summary_out_path}")


if __name__ == "__main__":
    main()

from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List
from urllib import error, request

# Step3 Markdown 输入目录（包含 <group>/<card:xxx> 标签）
md_dir = r"C:\songql\songql2\MY_test_lab\topic_clustering\rl\env_online_data\rl\tools2\temp\md_step3"
# 仅保留块内容后的 JSON 输出目录
out_dir = r"C:\songql\songql2\MY_test_lab\topic_clustering\rl\env_online_data\rl\tools2\temp\md_step3_plain_blocks"


def md_to_block(content: str) -> List[str]:
    """
    按 Step3 标签块拆分 Markdown，仅保留标签内部文本内容。
    例如:
    <card:xxx>\n...\n</card:xxx> 或 <group>\n...\n</group>
    返回 ["块内容1", "块内容2", ...]
    """
    blocks: List[str] = []
    current_lines: List[str] = []
    # in_block=True 表示当前位于任意标签块内部
    in_block = False

    # 匹配单行开始/结束标签，例如:
    # <group>、<card:overview>、</group>、</card:overview>
    open_tag_re = re.compile(r"^\s*<([A-Za-z0-9:_\-\.]+)>\s*$")
    close_tag_re = re.compile(r"^\s*</([A-Za-z0-9:_\-\.]+)>\s*$")

    for line in content.splitlines():
        line_stripped = line.strip()
        if not line_stripped:
            if in_block:
                current_lines.append("")
            continue

        open_match = open_tag_re.match(line_stripped)
        close_match = close_tag_re.match(line_stripped)

        if open_match:
            # 遇到新开标签前，先把上一块（若存在）落盘。
            if in_block and current_lines:
                chunk = "\n".join(current_lines).strip()
                if chunk:
                    blocks.append(chunk)
            in_block = True
            current_lines = []
            continue

        if close_match and in_block:
            # 收到闭标签，完成当前块收集并清空缓存。
            chunk = "\n".join(current_lines).strip()
            if chunk:
                blocks.append(chunk)
            in_block = False
            current_lines = []
            continue

        if in_block:
            current_lines.append(line)

    if in_block and current_lines:
        chunk = "\n".join(current_lines).strip()
        if chunk:
            blocks.append(chunk)

    return blocks

def analysis_keyword(blocks,url="http://36.138.56.246:8000/keywords",top_k=3):
    """
    对每个 block 调用关键词接口，返回包含关键词的新 blocks。
    输出结构:
    [
      {"raw_text": "...", "keywords": ["k1", "k2"]},
      ...
    ]
    """
    if not isinstance(blocks, list):
        raise TypeError("blocks must be a list")
    

    results: List[Dict[str, Any]] = []
    for block in blocks:
        text = str(block or "").strip()
        if not text:
            results.append({"raw_text": "", "keywords": []})
            continue

        payload = {"text": text, "topk": int(top_k)}
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = request.Request(
            url=url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        keywords: List[str] = []
        try:
            with request.urlopen(req, timeout=20) as resp:
                resp_body = resp.read().decode("utf-8")
            resp_json = json.loads(resp_body)
            kws = resp_json.get("keywords", [])
            if isinstance(kws, list):
                keywords = [str(k).strip() for k in kws if str(k).strip()]
        except (error.URLError, TimeoutError, json.JSONDecodeError, OSError) as ex:
            # 接口异常时保留原文，并返回空关键词，避免中断整批处理。
            print(f"[WARN] keyword api failed: {ex}")

        results.append({"raw_text": text, "keywords": keywords})
    return results


def main() -> None:
    # 单文件测试模式：先固定一个 md 文件验证接口流程。
    os.makedirs(out_dir, exist_ok=True)
    test_file = r"城市夜跑安全手册_精简版.md"
    md_path = os.path.join(md_dir, test_file)
    if not os.path.isfile(md_path):
        raise FileNotFoundError(f"test file not found: {md_path}")

    with open(md_path, "r", encoding="utf-8") as f:
        content = f.read()
    blocks = md_to_block(content)
    blocks_with_keywords = analysis_keyword(blocks)

    out_name = f"{os.path.splitext(test_file)[0]}.json"
    out_path = os.path.join(r"C:\songql\songql2\MY_test_lab\topic_clustering\rl\env_online_data\rl\tools2\NLP_api\temp", out_name)
    with open(out_path, "w", encoding="utf-8") as f:
        # 输出格式: {"blocks": [{"raw_text": "...", "keywords": [...]}, ...]}
        json.dump({"blocks": blocks_with_keywords}, f, ensure_ascii=False, indent=2)

    print(f"[TEST OK] {test_file} -> {len(blocks)} blocks")
    print(f"output: {out_path}")

    # 批量处理模式（暂时注释，后续可恢复）
    # if not os.path.isdir(md_dir):
    #     raise FileNotFoundError(f"md_dir not found: {md_dir}")
    #
    # total_files = 0
    # total_blocks = 0
    # for filename in sorted(os.listdir(md_dir)):
    #     if not filename.lower().endswith(".md"):
    #         continue
    #     total_files += 1
    #     md_path = os.path.join(md_dir, filename)
    #     with open(md_path, "r", encoding="utf-8") as f:
    #         content = f.read()
    #     blocks = md_to_block(content)
    #     blocks_with_keywords = analysis_keyword(blocks)
    #     total_blocks += len(blocks)
    #
    #     out_name = f"{os.path.splitext(filename)[0]}.json"
    #     out_path = os.path.join(out_dir, out_name)
    #     with open(out_path, "w", encoding="utf-8") as f:
    #         # 输出格式: {"blocks": [{"raw_text": "...", "keywords": [...]}, ...]}
    #         json.dump({"blocks": blocks_with_keywords}, f, ensure_ascii=False, indent=2)
    #
    #     print(f"[OK] {filename} -> {len(blocks)} blocks")
    #
    # print(f"Done. files={total_files}, blocks={total_blocks}, out_dir={out_dir}")


if __name__ == "__main__":
    main()
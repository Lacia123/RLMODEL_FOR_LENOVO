"""
截取 slab.md 中每种组件每个示例的截图。
解析 slab.md -> 提取示例 markdown -> 调用 API -> 保存 base64 为 PNG
"""
import re
import os
import sys
import time
import base64
import json
from pathlib import Path
from urllib.request import Request, urlopen, ProxyHandler, build_opener, install_opener
from urllib.error import URLError

# 中文字体注入 CSS（渲染服务端可能缺少中文字体，注入 fallback 链路）
CHINESE_FONT_CSS = """<style>
*, body, div, p, span, h1, h2, h3, h4, h5, h6, li, td, th, a, button, label, input, textarea {
  font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", "Noto Sans SC", "Source Han Sans SC", "WenQuanYi Micro Hei", "WenQuanYi Zen Hei", "ST Heiti", "SimHei", "Hiragino Sans GB", sans-serif !important;
}
</style>
"""

# ---------- 配置 ----------
SLAB_MD_PATH = Path(__file__).resolve().parent.parent / "src" / "slab_card" / "slab.md"
OUTPUT_DIR = Path(__file__).resolve().parent.parent / "output" / "screenshots"
API_URL = "http://localhost:3001/api/markdown-evaluate"
REQUEST_DELAY = 2  # 请求间隔（秒），避免 API 压力过大


def read_slab_md(path: Path) -> str:
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def parse_components(content: str) -> list[dict]:
    """
    解析 slab.md，返回组件列表。
    每个组件: { "name": str, "examples": [ { "index": int, "desc": str, "markdown": str } ] }
    """
    # 按 ## 分割（跳过文件顶部和 ## 之前的内容）
    sections = re.split(r"\n## ", content)
    # sections[0] 是 # Slab 组件展示 之前的内容，忽略

    components = []
    for sec in sections[1:]:  # 跳过第一个（文件标题）
        lines = sec.split("\n", 1)
        name = lines[0].strip()
        body = lines[1] if len(lines) > 1 else ""

        # 按 <!-- 示例 分割
        example_blocks = re.split(r"<!-- 示例\d+[^\n]*-->\s*", body)
        # example_blocks[0] 可能是空或该 section 开头的空白/说明文字
        # 过滤掉空块
        example_blocks = [b.strip() for b in example_blocks if b.strip()]

        if not example_blocks:
            continue

        # 也提取注释中的描述文字
        desc_matches = re.findall(r"<!-- 示例\d+[^\n]*-->", body)

        examples = []
        for idx, block in enumerate(example_blocks):
            desc = ""
            if idx < len(desc_matches):
                desc = desc_matches[idx].replace("<!--", "").replace("-->", "").strip()
            else:
                desc = f"示例{idx + 1}"

            examples.append({
                "index": idx + 1,
                "desc": desc,
                "markdown": block,
            })

        components.append({
            "name": name,
            "examples": examples,
        })

    return components


def has_chinese(text: str) -> bool:
    """检测文本是否包含中文字符"""
    return bool(re.search(r"[\u4e00-\u9fff]", text))


def inject_font_css(markdown: str) -> str:
    """对含中文的 markdown 注入中文字体 CSS"""
    if has_chinese(markdown):
        return CHINESE_FONT_CSS + "\n" + markdown
    return markdown


def configure_proxy():
    """根据命令行参数和 API URL 配置代理"""
    args = sys.argv[1:]
    use_proxy = True
    proxy_url = None

    # 自动检测：localhost 直连
    if "localhost" in API_URL or "127.0.0.1" in API_URL:
        use_proxy = False
        print(f"检测到 localhost ({API_URL})，自动跳过代理")

    for i, arg in enumerate(args):
        if arg == "--no-proxy":
            use_proxy = False
        elif arg.startswith("--proxy="):
            proxy_url = arg.split("=", 1)[1]
            use_proxy = True
        elif arg == "--proxy" and i + 1 < len(args):
            proxy_url = args[i + 1]
            use_proxy = True

    if not use_proxy:
        # 直连，不走代理
        opener = build_opener(ProxyHandler({}))
        install_opener(opener)
        print(f"代理模式: 直连")
    elif proxy_url:
        opener = build_opener(ProxyHandler({"http": proxy_url, "https": proxy_url}))
        install_opener(opener)
        print(f"代理模式: {proxy_url}")
    else:
        print(f"代理模式: 系统默认")


def call_api(markdown: str) -> dict | None:
    """调用截图 API，返回 JSON 响应或 None（失败时）"""
    payload = json.dumps({
        "markdown": markdown,
        "takeScreenshot": True,
    }, ensure_ascii=False).encode("utf-8")

    req = Request(
        API_URL,
        data=payload,
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "Accept": "application/json",
        },
        method="POST",
    )

    try:
        with urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except URLError as e:
        print(f"  [ERROR] API 请求失败: {e}")
        return None
    except json.JSONDecodeError as e:
        print(f"  [ERROR] 响应 JSON 解析失败: {e}")
        return None


def save_base64_image(base64_str: str, filepath: Path):
    """将 base64 字符串解码并保存为 PNG"""
    filepath.parent.mkdir(parents=True, exist_ok=True)
    # 处理可能的 data:image/png;base64, 前缀
    if base64_str.startswith("data:"):
        base64_str = base64_str.split(",", 1)[1]
    with open(filepath, "wb") as f:
        f.write(base64.b64decode(base64_str))


def sanitize_filename(name: str) -> str:
    """将组件名转为安全的文件名"""
    # 处理含 / 的名称（如 textCard / textCenterCard）
    name = name.replace(" / ", "_")
    name = name.replace(" + ", "_")
    # 只保留字母数字中文和 -_
    name = re.sub(r"[^\w\u4e00-\u9fff\-]", "_", name)
    return name


def main():
    dry_run = "--dry-run" in sys.argv

    # 配置代理（必须在任何网络请求之前）
    configure_proxy()

    print(f"读取 slab.md: {SLAB_MD_PATH}")
    content = read_slab_md(SLAB_MD_PATH)

    print("解析组件和示例...")
    components = parse_components(content)

    total_examples = sum(len(c["examples"]) for c in components)
    print(f"共 {len(components)} 个组件, {total_examples} 个示例\n")

    if dry_run:
        print("=== DRY RUN 模式（不调用 API）===\n")
        for comp in components:
            comp_slug = sanitize_filename(comp["name"])
            for ex in comp["examples"]:
                filename = f"{comp_slug}_example{ex['index']}.png"
                preview = ex["markdown"][:100].replace("\n", "\\n")
                print(f"  [{comp['name']}] {ex['desc']}")
                print(f"    -> output/screenshots/{comp_slug}/{filename}")
                print(f"    markdown: {preview}...")
                print()
        print(f"Dry run 完成。实际运行请执行: python {Path(__file__).name}")
        return

    done = 0
    for comp in components:
        comp_slug = sanitize_filename(comp["name"])
        print(f"[{comp['name']}] ({len(comp['examples'])} 个示例)")

        for ex in comp["examples"]:
            done += 1
            filename = f"{comp_slug}_example{ex['index']}.png"
            filepath = OUTPUT_DIR / comp_slug / filename

            print(f"  [{done}/{total_examples}] {ex['desc']} -> {filename} ...", end=" ", flush=True)

            markdown_with_fonts = inject_font_css(ex["markdown"])
            result = call_api(markdown_with_fonts)
            if result and result.get("success") and result.get("base64Image"):
                save_base64_image(result["base64Image"], filepath)
                print("OK")
            else:
                error_msg = "unknown error"
                if result:
                    error_msg = f"success={result.get('success')}, hasImage={bool(result.get('base64Image'))}"
                print(f"FAILED ({error_msg})")
                # 打印发送的 markdown 前 100 字符方便排查
                print(f"    markdown preview: {ex['markdown'][:100]}...")

            # 请求间隔
            if done < total_examples:
                time.sleep(REQUEST_DELAY)

    print(f"\n完成！截图保存至: {OUTPUT_DIR.resolve()}")


if __name__ == "__main__":
    main()

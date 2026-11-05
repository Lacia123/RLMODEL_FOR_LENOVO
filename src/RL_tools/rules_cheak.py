"""RL 渲染后 Markdown 的规则检查与还原。

流程（由 ``rl_render_service`` 调用）::
    rl_labeled_markdown
        -> rule_cheak_list()          # 解析块、对命中规则的类型做字段修正
        -> restore_parsed_result_to_markdown()  # 按块重拼为 Markdown

设计意图（目标行为）::
    仅对需要规则约束的块（如 ``card:minimalistChartCard`` 内 h2）做修改；
    其余块与块间文本应原样保留。

当前实现注意::
    规则检查只会解析 ``heroCard`` / ``card:*`` 这两类可识别块，
    但 ``rule_cheak_list`` / ``restore`` 会按全文顺序保留未识别片段（如
    ``eventCard``、``tableCard``、``layout:row`` 等），避免规则链路吞掉内容。
"""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from typing import Any, Dict, List

try:
    from .parser import parse_markdown_text_with_types
except ImportError:
    _ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    if _ROOT not in sys.path:
        sys.path.append(_ROOT)
    from src.utils.RL_tools.parser import parse_markdown_text_with_types


# 仅解析 heroCard 与 card: 前缀块；其它标签作为原文片段透传
BLOCK_RE = re.compile(
    r"(?P<full>(?P<opening_tag><(?P<tag>heroCard|card:[^>\s/]+)(?:\s+[^>]*)?>)(?P<body>.*?)(?P<closing_tag></(?P=tag)>))",
    re.DOTALL,
)
# heroCard 体内已是 <title> 等 XML 标签时使用
INLINE_XML_RE = re.compile(r"<(?P<name>[A-Za-z0-9:_-]+)>(?P<value>.*?)</(?P=name)>", re.DOTALL)


def _parse_inline_xml_elements(text: str) -> List[Dict[str, str]]:
    """将 heroCard 等块内的内联 XML 子标签解析为 {type, text} 列表。"""
    elements: List[Dict[str, str]] = []
    for m in INLINE_XML_RE.finditer(text):
        value = re.sub(r"\s+", " ", m.group("value")).strip()
        elements.append({"type": m.group("name"), "text": value})
    return elements


def _parse_card_block_elements(block_tag: str, block_body: str) -> Dict[str, Any]:
    """按块类型解析块正文为元素序列。

    - heroCard：走内联 XML 解析（RL 输出多为 <title>/<metrics> 等）
    - card:*：走 Markdown 解析器（标题、表格、chart 等）
    """
    if block_tag == "heroCard":
        xml_elements = _parse_inline_xml_elements(block_body)
        return {"element_types": [e["type"] for e in xml_elements], "elements": xml_elements}

    md_type_seq, md_elements = parse_markdown_text_with_types(block_body.strip())
    return {"element_types": md_type_seq, "elements": md_elements}


def parse_output_segments(output_text: str) -> List[Dict[str, Any]]:
    """将全文拆成按顺序排列的 raw 片段和可规则化块。"""
    segments: List[Dict[str, Any]] = []
    last_end = 0
    block_index = 0
    for m in BLOCK_RE.finditer(output_text):
        if m.start() > last_end:
            segments.append({"kind": "raw_text", "text": output_text[last_end : m.start()]})

        block_index += 1
        tag = m.group("tag")
        body = m.group("body")
        parsed = _parse_card_block_elements(tag, body.strip())
        segments.append(
            {
                "kind": "parsed_block",
                "block_index": block_index,
                "block_tag": tag,
                "opening_tag": m.group("opening_tag"),
                "closing_tag": m.group("closing_tag"),
                "elements": parsed["elements"],
            }
        )
        last_end = m.end()

    if last_end < len(output_text):
        segments.append({"kind": "raw_text", "text": output_text[last_end:]})
    return segments


def parse_output_blocks(output_text: str) -> List[Dict[str, Any]]:
    """从 RL 输出的整段 Markdown 中抽出 BLOCK_RE 命中的块。

    返回列表每项含 block_index、block_tag、elements（已 parse，可供规则修改）。
    未命中正则的片段会由 ``parse_output_segments`` 保留，但不进入此返回值。
    """
    return [segment for segment in parse_output_segments(output_text) if segment.get("kind") == "parsed_block"]


def _compress_h2_text_for_check(raw_text: str) -> str:
    """压缩 minimalistChartCard 章节号 h2 文本，满足版式校验（如「01」->「0」）。

    规则：优先取首个非数字非空白字符；若无则取最多 2 位数字前缀。
    """
    text = (raw_text or "").strip()
    if not text:
        return ""
    for ch in text:
        if ch.isdigit() or ch.isspace():
            continue
        return ch
    digit_part = "".join(ch for ch in text if ch.isdigit())
    if digit_part:
        return digit_part[:2]
    return text[:1]


def rule_cheak_list(context: str) -> Dict[str, Any]:
    """对 RL 标注后的 Markdown 做规则检查，返回可序列化的解析结果。

    当前仅修改 ``card:minimalistChartCard`` 内 ``h2`` 元素的文案（章节编号压缩）。
    其它块类型在此阶段不做字段级改写。

    Returns:
        dict: blocks、segments、block_count、wrap_document_in_layout_column（供 restore 包一层 column）
    """
    parsed_segments = parse_output_segments(context)
    parsed_blocks = [segment for segment in parsed_segments if segment.get("kind") == "parsed_block"]
    for block in parsed_blocks:
        if block.get("block_tag") != "card:minimalistChartCard":
            continue
        elements = block.get("elements") or []
        if not isinstance(elements, list):
            continue
        for el in elements:
            if not isinstance(el, dict) or el.get("type") != "h2":
                continue
            source_text = str(el.get("content") or el.get("text") or "")
            compressed = _compress_h2_text_for_check(source_text)
            if "content" in el:
                el["content"] = compressed
            else:
                el["text"] = compressed

    return {
        "block_count": len(parsed_blocks),
        "blocks": parsed_blocks,
        "segments": parsed_segments,
        "wrap_document_in_layout_column": True,
    }


def _element_to_markdown(el: Dict[str, Any]) -> str:
    """将 parser 产出的单个元素还原为 Markdown 行文本。

    用于 restore 时重拼 card:* 块正文。未单独处理的类型（如 chart）可能还原为空行。
    """
    def _render_table(headers: Any, rows: Any) -> str:
        if not isinstance(headers, list) or not headers:
            return ""
        safe_rows = rows if isinstance(rows, list) else []
        header_line = "| " + " | ".join(str(x) for x in headers) + " |"
        divider_line = "|" + "|".join("-" * max(len(str(x).strip()), 3) for x in headers) + "|"
        row_lines = ["| " + " | ".join(str(cell) for cell in row) + " |" for row in safe_rows if isinstance(row, list)]
        return "\n".join([header_line, divider_line, *row_lines]).strip()

    t = el.get("type", "")
    if t in {"h1", "h2", "h3", "h4", "h5", "h6"}:
        level = int(t[1])
        text = el.get("content") or el.get("text") or ""
        return f"{'#' * level} {text}".rstrip()
    if t == "paragraph":
        return str(el.get("content") or el.get("text") or "").strip()
    if t in {"ul", "ol"}:
        items = el.get("items") or []
        if not isinstance(items, list):
            items = []
        lines: List[str] = []
        for idx, item in enumerate(items, start=1):
            prefix = "- " if t == "ul" else f"{idx}. "
            lines.append(prefix + str(item))
        if lines:
            return "\n".join(lines)
        content = str(el.get("content", "")).strip()
        if not content:
            return ""
        split_lines = [x for x in content.splitlines() if x.strip()]
        return "\n".join((("- " if t == "ul" else f"{i}. ") + x.strip()) for i, x in enumerate(split_lines, start=1))
    if t == "quote":
        text = str(el.get("content") or el.get("text") or "").strip()
        return "\n".join(f"> {line}" for line in text.splitlines()) if text else ""
    if t == "code":
        lang = str(el.get("language", "")).strip()
        content = str(el.get("content", "")).rstrip()
        return f"```{lang}\n{content}\n```".strip()
    if t == "hr":
        return "---"
    if t == "link":
        label = str(el.get("label") or el.get("text") or "").strip()
        href = str(el.get("href") or el.get("url") or "").strip()
        return f"[{label}]({href})" if label and href else (href or label)
    if t == "table":
        content = str(el.get("content") or "").strip()
        return content or _render_table(el.get("headers"), el.get("rows"))
    if t == "chart":
        chart_type = str(el.get("chart_type") or "").strip()
        title = str(el.get("title") or "").strip()
        table_md = str(el.get("content") or "").strip() or _render_table(el.get("headers"), el.get("rows"))
        marker = ""
        if chart_type and title:
            marker = f"[chart:{chart_type}|{title}]"
        elif chart_type:
            marker = f"[chart:{chart_type}]"
        elif title:
            marker = f"[chart|{title}]"
        return "\n".join(part for part in [marker, table_md] if part).strip()
    return str(el.get("content") or el.get("text") or "").strip()


def restore_parsed_result_to_markdown(parsed_result: Dict[str, Any]) -> str:
    """将 ``rule_cheak_list`` 的返回结构重拼为 Markdown 字符串。

    - heroCard：按 elements 写回 <title>/<metrics> 等子标签
    - card:*：按 elements 经 _element_to_markdown 写回块内 Markdown
    - wrap_document_in_layout_column 为 True 时，全文外包一层 <layout:column>

    输入中的 ``segments`` 若存在，将优先按全文顺序恢复，未识别片段原样透传。
    """
    def _render_parsed_block(block: Dict[str, Any]) -> str:
        tag = str(block.get("block_tag", "")).strip()
        elements = block.get("elements") or []
        opening_tag = str(block.get("opening_tag") or f"<{tag}>").strip()
        closing_tag = str(block.get("closing_tag") or f"</{tag}>").strip()

        if tag == "heroCard":
            if isinstance(elements, list) and elements:
                body_lines = []
                for el in elements:
                    name = str(el.get("type", "")).strip()
                    text = str(el.get("text") or el.get("content") or "").strip()
                    if name:
                        body_lines.append(f"  <{name}>{text}</{name}>")
                body = "\n".join(body_lines).strip()
            else:
                body = ""
            return f"{opening_tag}\n{body}\n{closing_tag}"

        rendered_lines: List[str] = []
        if isinstance(elements, list) and elements:
            for el in elements:
                md = _element_to_markdown(el).strip()
                if md:
                    rendered_lines.append(md)
        body = "\n".join(rendered_lines).strip()
        if tag.startswith("card:"):
            return f"{opening_tag}\n{body}\n{closing_tag}"
        return body

    segments = parsed_result.get("segments", []) if isinstance(parsed_result, dict) else []
    if isinstance(segments, list) and segments:
        out_parts: List[str] = []
        for segment in segments:
            if not isinstance(segment, dict):
                continue
            kind = segment.get("kind")
            if kind == "raw_text":
                out_parts.append(str(segment.get("text") or ""))
            elif kind == "parsed_block":
                out_parts.append(_render_parsed_block(segment))
        inner = "".join(out_parts).strip()
    else:
        blocks = parsed_result.get("blocks", []) if isinstance(parsed_result, dict) else []
        out_blocks = [_render_parsed_block(block) for block in blocks if isinstance(block, dict)]
        inner = "\n\n".join(x for x in out_blocks if x.strip())

    if isinstance(parsed_result, dict) and parsed_result.get("wrap_document_in_layout_column"):
        body = inner.strip()
        if body:
            return f'<layout:column alignItems="stretch">\n{body}\n</layout:column>'
        return "<layout:column alignItems=\"stretch\">\n</layout:column>"
    return inner


if __name__ == "__main__":
    # 本地调试：用样例 Markdown 跑 rule_cheak + restore，结果写入 temp/rules_cheak_result.json
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    context = """
   <eventCard>
  <image src="https://images.unsplash.com/photo-1677442136019-21780ecad995?q=80&amp;w=1600&amp;auto=format&amp;fit=crop"></image>
</eventCard>

<card:bannerPanel>
## 今日股市信息
🏷️ 数据更新时间：2025年4月5日 15:00（收盘后）
</card:bannerPanel>

<actionCard>
  <title>全市场核心动向速览</title>
  <description>涵盖大盘走势、板块轮动、资金流向、热点事件与技术信号五大维度，聚焦A股主要指数及关键标的。</description>
</actionCard>

<card:minimalistChartCard>
## 01
### 📊 大盘概览
实时行情与关键指标快照
</card:minimalistChartCard>

<tableCard>
  <table>
| 指标 | 数值 | 日涨跌幅 | 5日趋势 |
|------|------|-----------|------------|
| 上证综指 | 3,042.68 | +0.82% | ↑↑↑ |
| 深证成指 | 9,375.14 | +1.35% | ↑↑↑ |
| 创业板指 | 1,826.93 | +1.97% | ↑↑↑ |
| 北证50 | 984.32 | +2.41% | ↑↑↑ |
| 两市成交额 | ¥1.28万亿 | +12.3% | 连续3日放量 |
| 涨跌家数比 | 3,421 : 789 | — | 市场情绪显著回暖 |
  </table>
</tableCard>

<card:minimalistChartCard>
## 02
### 🔥 板块热度TOP5
资金驱动下的结构性机会
</card:minimalistChartCard>

<card:minimalistChartCard>
[chart:barh|主力资金净流入TOP5]
| 板块 | 净流入（亿元） | 领涨个股 | 涨幅均值 |
|------|----------------|------------|------------|
| 半导体设备 | +42.6 | 中微公司 | +5.2% |
| AI服务器 | +38.1 | 寒武纪 | +6.8% |
| 创新药 | +29.3 | 恒瑞医药 | +4.1% |
| 汽车智能化 | +25.7 | 德赛西威 | +5.9% |
| 低空经济 | +21.4 | 万丰奥威 | +7.3% |
📌 **解读**：科技主线全面激活，半导体与AI硬件领涨；低空经济延续政策催化行情，单周涨幅居首。
</card:minimalistChartCard>

<card:minimalistChartCard>
## 03
### 📰 政策与要闻速递
影响市场的三则关键动态
</card:minimalistChartCard>

<heroCard>
  <title>🟢 国务院印发《人工智能赋能新型工业化专项行动方案》，明确2025年AI芯片国产化率目标达60%（今日发布）</title>
  <metrics>🟢 工信部联合五部门启动智能网联汽车“车路云一体化”应用试点扩围，新增12城（昨日落地）</metrics>
  <metrics>🟢 北交所优化新股申购机制，打新门槛下调至50万元，中签率预计提升30%（本周生效）</metrics>
  <metrics>标签：政策驱动｜科技主线｜制度优化</metrics>
  <metrics>⭐ **重要性**：高｜高｜中</metrics>
  <metrics>✅ 查看详情</metrics>
</heroCard>

<card:minimalistChartCard>
## 04
### 📈 关键技术信号
基于MACD/RSI/BOLL的多周期共振判断
</card:minimalistChartCard>

<card:headerCard>
### 上证综指（日线）
[chart:line|MACD & RSI双指标]
| 日期 | MACD值 | 信号线 | RSI(14) | BOLL中轨 |
|------|---------|----------|----------|-------------|
| 4/1 | 0.21 | 0.18 | 48.6 | 3,012.4 |
| 4/2 | 0.25 | 0.20 | 51.2 | 3,021.7 |
| 4/3 | 0.29 | 0.23 | 54.7 | 3,028.9 |
| 4/4 | 0.33 | 0.26 | 58.3 | 3,035.2 |
| 4/5 | 0.37 | 0.29 | 61.5 | 3,042.7 |
- **MACD**：红柱持续放大，DIF上穿DEA形成金叉（第3日）
- **RSI**：突破50中轴并站稳60，未达超买区（70）
- **BOLL**：股价沿中轨稳步上行，布林带开口初现扩张迹象
📌 **结论**：短期技术面呈现「温和放量+动能增强+通道打开」三重确认，处于可操作窗口。
</card:headerCard>

<card:minimalistChartCard>
## 05
### ⚖️ 市场温度计
估值、情绪与流动性综合评估
</card:minimalistChartCard>

<tableCard>
  <table>
| 维度 | 当前值 | 历史分位 | 信号 |
|------|--------|------------|------|
| 沪深300 PE(TTM) | 11.8x | 38% | 中性偏低 |
| 全A股破净率 | 6.2% | 12% | 破净股减少，资产重估启动 |
| 融资余额 | ¥1.52万亿 | 57% | 杠杆资金温和回升 |
| 沪深300波动率（IV） | 16.3% | 41% | 风险偏好稳定抬升 |
| 新发基金规模（周） | ¥286亿 | 63% | 增量资金回流提速 |
  </table>
</tableCard>

<card:bannerPanel>
📈 **综合判断**：市场处于「估值安全、情绪修复、资金回补」三重改善阶段，但尚未进入过热区间。
</card:bannerPanel>

<card:minimalistChartCard>
## 06
### 🧠 决策信号汇总
模型输出与操作建议
</card:minimalistChartCard>

<layout:row>
<heroCard>
  <title>当前模型信号：</title>
  <metrics>**偏多（轻仓加码 / 关注科技主线）**</metrics>
  <metrics>半导体设备板块连续5日资金净流入，且RSI突破60阈值</metrics>
  <metrics>AI服务器概念成交额占全市场比重升至4.7%，创年内新高</metrics>
  <metrics>北证50突破年线压制，小盘风格或迎来阶段性修复</metrics>
  <metrics>📌 建议：</metrics>
</heroCard>

<heroCard>
  <title>**仓位管理**：权益类仓位可由60%适度提升至65%-70%；</title>
  <metrics>**方向聚焦**：优先配置具备订单验证的半导体设备、AI服务器链；</metrics>
  <metrics>**风险提示**：若上证综指单日放量跌破3,020点，需警惕短线获利回吐压力。</metrics>
  <metrics>✅ 建议执行节点：下周一早盘前完成调仓确认</metrics>
</heroCard>
</layout:row>

    """

    result = rule_cheak_list(context)
    temp_result_path = os.path.join(r"C:\songql\songql2\aigui3\src\utils\RL_tools\temp", "rules_cheak_result.json")
    with open(temp_result_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"result 已保存到临时文件: {temp_result_path}")

    try:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except UnicodeEncodeError:
        print(json.dumps(result, ensure_ascii=True, indent=2))

    restored_markdown = restore_parsed_result_to_markdown(result)
    print("\n" + "=" * 40 + "\nRESTORED MARKDOWN:\n" + "=" * 40)
    try:
        print(restored_markdown)
    except UnicodeEncodeError:
        print(restored_markdown.encode("utf-8", errors="ignore").decode("utf-8"))

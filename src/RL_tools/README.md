# tools2 README

## 1. 目录定位

`tools2` 是对原 `test2` 核心能力的一次重整版本，目标是把原来分散在多个脚本中的 step1 / step2 / step3 处理流程、公共解析函数、规则分配和模型分配统一收敛到一套**独立可运行**的结构中。

当前 `tools2` 具备以下特点：

- 不再运行时依赖旧的 `test2/test.py`
- 不再运行时依赖旧的 `test2/Model/train_linear_model.py`
- 不再运行时依赖旧的 `tools/markdownP.py`
- 保留与旧流程相同或相近的输入输出习惯
- 可直接作为外部项目调用的业务接口使用

你可以把它理解为：

- 旧 `test2`：历史实现、实验累积、参考与回退来源
- 新 `tools2`：面向后续维护和复用的正式核心 pipeline


## 2. 目录结构

当前 `tools2` 目录主要由以下部分组成：

```text
tools2/
├─ __init__.py
├─ README.md
├─ runtime.py
├─ markdown_parser.py
├─ parser.py
├─ grouping.py
├─ rendering.py
├─ card_xml.py
├─ assignment_rule.py
├─ assignment_model.py
├─ pipeline.py
├─ run_rule.py
├─ run_model.py
├─ export_steps.py
├─ model_config.json
├─ models/
│  ├─ README.md
│  └─ linear_model.json
└─ temp/
   ├─ group_lib.json
   ├─ md_step1/
   ├─ md_step2/
   ├─ md_step3/
   ├─ md_step3_rule/
   └─ md_step3_model/
```


## 3. 处理流程概览

`tools2` 的核心处理流程可以概括为：

1. 读取 Markdown
2. 解析 Markdown 为业务元素序列
3. 对元素序列做 step1 / step2 分组
4. 根据规则或模型执行 step3 标签分配
5. 将标签结果回写成带 card 标记的 Markdown

简单流程图如下：

```text
Markdown 文本 / 文件
    ↓
markdown_parser.py
    ↓
parser.py
    ↓
grouping.py
    ↓
step1_seq / step2_seq
    ↓
├─ assignment_rule.py   -> 规则分配
└─ assignment_model.py  -> 模型分配
    ↓
rendering.py
    ↓
输出 Markdown / 中间文件
```


## 4. 模块说明

### 4.1 `markdown_parser.py`

这是最底层的 Markdown 语法解析器。

职责：

- 将原始 Markdown 解析为结构化元素
- 提供 HTML 转换能力

主要函数：

- `markdown_to_elements(md_text)`
- `markdown_to_html(md_text)`

它负责“语法级解析”，但**不直接承担业务元素标准化**。


### 4.2 `grouping.py`

这是 step1 / step2 核心算法所在模块。

职责：

- 将原始解析元素标准化为业务元素
- 识别固定结构卡片
- 重复结构检测
- 主题分组

主要函数：

- `to_json_element(el)`
- `Guding_type(type_seq, element_seq)`
- `chongfujiance(type_seq, len_seq=None, len_tol=...)`
- `zhuiti_fenzu(split_seq)`
- `run_grouping_pipeline(type_seq, element_seq, len_tol=...)`

其中最关键的是 `to_json_element()`，因为它把原始元素转换成你实际业务中关心的“标准元素”。

例如它会做这类业务转换：

- `paragraph -> focus_paragraph`
- `paragraph -> long_p`
- 纯 URL 段落 -> `link`
- `image/link/button/table/chart` 按统一格式写入 `content`


### 4.3 `parser.py`

这是你应该优先暴露给其它项目使用的**元素处理入口层**。

职责：

- 直接接收原始 Markdown 文本或文件
- 过滤无效元素
- 输出标准元素序列

推荐使用的接口：

- `parse_markdown_text(markdown_text)`
- `parse_markdown_file(file_path)`
- `parse_markdown_text_with_types(markdown_text)`
- `parse_markdown_file_with_types(file_path)`

其中：

- `parse_markdown_text()` / `parse_markdown_file()`  
  直接返回标准元素序列 `element_seq`

- `parse_markdown_text_with_types()` / `parse_markdown_file_with_types()`  
  返回 `(type_seq, element_seq)`

这是当前 `tools2` 对外最推荐的元素处理接口。


### 4.4 `rendering.py`

职责：

- 根据原始 Markdown 构造可回写的渲染序列
- 将 step1/step2 的分组结构重新映射回 Markdown
- 在 step3 后将预测出的 tag 回填到 Markdown 中

主要函数：

- `build_render_seq(file_path)`
- `render_grouped_text(seq, grouped_result)`
- `render_with_assignments(seq, grouped_result, assigned_tags)`
- `item_to_pattern(item)`
- `find_match_start(seq, start, pattern)`


### 4.5 `card_xml.py`

职责：

- 处理 `card_xml` 中的 card 片段解析
- 去除 `layout:*` 包裹
- 抽取实际 card 片段

主要函数：

- `parse_cards(xml_text)`
- `load_xml_cards(xml_dir)`
- `strip_layout_lines(lines)`
- `strip_card_tag_lines(lines)`
- `normalize_text(text)`


### 4.6 `assignment_rule.py`

职责：

- 提供规则版 step3 分配
- 构造 group 文本块 / group 元素块
- 支持 text 模式和 weighted 模式
- 支持导出 `group_lib.json`

主要函数：

- `build_group_chunks(...)`
- `build_group_elements(...)`
- `assign_cards_to_groups(...)`
- `assign_cards_to_groups_weighted_by_lib(...)`
- `get_group_lib(...)`
- `dump_group_lib(...)`

规则版主要有两条路径：

- `text`：基于 group 文本和 XML 文本相似度匹配
- `weighted`：基于 group 类型序列和 group_lib 候选库进行结构匹配


### 4.7 `assignment_model.py`

职责：

- 提供模型训练、模型加载、group 标签预测
- 基于 hand-crafted 特征做轻量分类

当前实现特点：

- 默认使用 `softmax` 线性分类模型
- 使用 `model_config.json` 提供配置
- 使用 `models/linear_model.json` 保存模型

主要函数：

- `default_config()`
- `load_config()`
- `feature_names()`
- `build_feature_vector(elements)`
- `train_softmax_model(...)`
- `load_or_train_model(...)`
- `predict_tags_by_model(group_elements, model)`


### 4.8 `pipeline.py`

这是 `tools2` 的总编排中心，也是内部最核心的调用入口。

主要函数：

- `run_grouping_pipeline(file_path, len_tol=100)`
- `run_rule_pipeline(...)`
- `run_model_pipeline(...)`
- `export_step_outputs(...)`

它把 parser / grouping / rendering / assignment 统一编排起来，让上层调用不需要分别关心底层细节。


## 5. 元素解析接口说明

如果你在 `tools2` 以外的项目中只关心“把 Markdown 变成业务元素序列”，那你应该使用：

### 5.1 直接解析文本

```python
from topic_clustering.rl.env_online_data.rl.tools.test2.tools2 import parse_markdown_text

md_text = """
# 标题

**重点段落**

https://example.com

![a](b.png)
"""

elements = parse_markdown_text(md_text)
print(elements)
```

典型输出：

```python
[
    {"type": "h1", "content": "标题"},
    {"type": "focus_paragraph", "content": "**重点段落**"},
    {"type": "link", "content": "label:https://example.com, href:https://example.com"},
    {"type": "image", "content": "alt:a, src:b.png"}
]
```


### 5.2 直接解析文件

```python
from topic_clustering.rl.env_online_data.rl.tools.test2.tools2 import parse_markdown_file

elements = parse_markdown_file(r"c:\path\to\demo.md")
```


### 5.3 同时获取 `type_seq`

```python
from topic_clustering.rl.env_online_data.rl.tools.test2.tools2 import parse_markdown_text_with_types

type_seq, element_seq = parse_markdown_text_with_types(md_text)
```

或者：

```python
from topic_clustering.rl.env_online_data.rl.tools.test2.tools2 import parse_markdown_file_with_types

type_seq, element_seq = parse_markdown_file_with_types(r"c:\path\to\demo.md")
```


## 6. Step1 / Step2 说明

### Step1

Step1 的核心是：

- 固定卡片结构识别
- 重复结构检测

对应逻辑：

- `Guding_type()`
- `chongfujiance()`

作用：

- 识别一些固定结构的 card 组合
- 将重复模式打包成 group 单元


### Step2

Step2 的核心是：

- 在 step1 基础上继续做主题分组

对应逻辑：

- `zhuiti_fenzu()`

作用：

- 对未被 step1 打包的片段继续按 header / table / list / chart 等规则聚合


### 统一入口

如果你只是想要 step1 / step2 的完整输出，使用：

```python
from topic_clustering.rl.env_online_data.rl.tools.test2.tools2.pipeline import run_grouping_pipeline

result = run_grouping_pipeline(r"c:\path\to\demo.md", len_tol=100)
```

返回结构包含：

- `type_seq`
- `element_seq`
- `fixed_seq`
- `fixed_len_seq`
- `step1_seq`
- `step2_seq`
- `render_seq`


## 7. Step3 说明

Step3 是在 step2 group 的基础上，为未确定的 group 分配 card 标签。

### 7.1 规则版

入口：

- `run_rule_pipeline(...)`
- 命令行：`run_rule.py`

支持模式：

- `weighted`
- `text`

常见用法：

```bash
python run_rule.py --mode weighted
```

只导出 group 库：

```bash
python run_rule.py --dump_group_lib_only
```


### 7.2 模型版

入口：

- `run_model_pipeline(...)`
- 命令行：`run_model.py`

常见用法：

```bash
python run_model.py
```


### 7.3 导出 step1/2/3

入口：

- `export_step_outputs(...)`
- 命令行：`export_steps.py`

常见用法：

```bash
python export_steps.py
```


## 8. 命令行入口

### `run_rule.py`

用途：

- 运行规则版 step3

参数：

- `--input_dir`
- `--xml_dir`
- `--out_dir`
- `--len_tol`
- `--mode`
- `--window`
- `--threshold`
- `--dump_group_lib_only`


### `run_model.py`

用途：

- 运行模型版 step3

参数：

- `--input_dir`
- `--xml_dir`
- `--model_path`
- `--out_dir`
- `--len_tol`


### `export_steps.py`

用途：

- 导出 step1 / step2 / step3 三个阶段的结果

参数：

- `--input_dir`
- `--xml_dir`
- `--model_path`
- `--step1_dir`
- `--step2_dir`
- `--step3_dir`
- `--len_tol`


## 9. 配置文件

配置文件：

- `tools2/model_config.json`

当前字段：

- `xml_dir`
- `model_path`
- `model_type`
- `learning_rate`
- `epochs`
- `l2`
- `seed`

当前默认内容示例：

```json
{
  "xml_dir": "C:\\songql\\songql2\\MY_test_lab\\topic_clustering\\rl\\env_online_data\\real_data\\new_card\\card_xml",
  "model_path": "C:\\songql\\songql2\\MY_test_lab\\topic_clustering\\rl\\env_online_data\\rl\\tools\\test2\\tools2\\models\\linear_model.json",
  "model_type": "softmax",
  "learning_rate": 0.1,
  "epochs": 40,
  "l2": 0.0001,
  "seed": 0
}
```

建议：

- 改模型路径时，优先改 `model_config.json`
- 不要在代码里临时硬编码路径


## 10. 模型目录

目录：

- `tools2/models/`

当前约定：

- `linear_model.json`
  - 默认模型文件
  - 由 `assignment_model.py` 训练或加载

配套说明：

- `tools2/models/README.md`

建议：

- `tools2/models/` 只放 `tools2` 自己的模型
- 不与旧 `test2/Model/models/` 混用


## 11. 输出目录说明

当前默认输出都在：

- `tools2/temp/`

主要包括：

- `group_lib.json`
- `md_step1/`
- `md_step2/`
- `md_step3/`
- `md_step3_rule/`
- `md_step3_model/`

含义：

- `md_step1/`：step1 渲染结果
- `md_step2/`：step2 渲染结果
- `md_step3/`：导出脚本生成的模型版 step3
- `md_step3_rule/`：规则版 step3
- `md_step3_model/`：模型版 step3
- `group_lib.json`：规则库结构导出

说明：

- `temp/` 下内容属于可再生成产物
- 这些文件适合调试和核对，不建议手工修改后再作为稳定输入


## 12. 外部项目如何调用

如果你在 `tools2` 以外的项目里使用，推荐有两种方式。

### 方式 A：按包路径导入

如果你的项目能访问当前 workspace 根目录：

```python
from topic_clustering.rl.env_online_data.rl.tools.test2.tools2 import parse_markdown_text
```


### 方式 B：把项目根目录加入 `sys.path`

```python
import sys
sys.path.append(r"c:\songql\songql2\MY_test_lab")

from topic_clustering.rl.env_online_data.rl.tools.test2.tools2 import parse_markdown_text
```


### 推荐原则

如果你只是想要“元素解析”，请只调用：

- `parse_markdown_text()`
- `parse_markdown_file()`

如果你想要“分组结果”，调用：

- `run_grouping_pipeline()`

如果你想直接跑 step3：

- `run_rule_pipeline()`
- `run_model_pipeline()`


## 13. 典型调用场景

### 场景 1：外部项目只做元素抽取

```python
from topic_clustering.rl.env_online_data.rl.tools.test2.tools2 import parse_markdown_text

elements = parse_markdown_text(md_text)
```


### 场景 2：先分组，再拿 step2

```python
from topic_clustering.rl.env_online_data.rl.tools.test2.tools2.pipeline import run_grouping_pipeline

result = run_grouping_pipeline(file_path)
step2_seq = result["step2_seq"]
```


### 场景 3：批量跑规则版 step3

```python
from topic_clustering.rl.env_online_data.rl.tools.test2.tools2.pipeline import run_rule_pipeline

outputs = run_rule_pipeline(mode="weighted")
```


### 场景 4：批量跑模型版 step3

```python
from topic_clustering.rl.env_online_data.rl.tools.test2.tools2.pipeline import run_model_pipeline

outputs = run_model_pipeline()
```


## 14. 当前设计边界

`tools2` 现在已经覆盖：

- Markdown 元素解析
- 标准元素序列生成
- step1 / step2 分组
- Step3 规则匹配
- Step3 模型匹配
- 导出与回写

当前**没有继续迁入**的旧侧内容包括：

- `compare_rule_model.py`
- `semantic_probe.py`
- `weighted_levenshtein_match.py`
- `md_cut.py`
- `Graph-based_Text.py`

这些文件仍然属于旧 `test2` 的分析/实验工具，不影响 `tools2` 核心 pipeline 的独立运行。


## 15. 推荐使用顺序

如果你是第一次接入 `tools2`，推荐按下面顺序理解：

1. 先看 `parser.py`
2. 再看 `grouping.py`
3. 再看 `pipeline.py`
4. 如果需要 step3，再看：
   - `assignment_rule.py`
   - `assignment_model.py`
5. 如果需要输出对齐，再看 `rendering.py`


## 16. 维护建议

- 外部项目尽量只调用公开接口，不直接依赖内部私有函数
- 配置改动优先放在 `model_config.json`
- 模型文件只放 `tools2/models/`
- 中间产物只放 `tools2/temp/`
- 如果新增元素类型，优先改：
  - `markdown_parser.py`
  - `grouping.py::to_json_element()`
  - 相关特征逻辑（如 `assignment_model.py`）


## 17. 当前最推荐的公开接口

面向外部使用，最建议只记住下面这些函数：

### 元素解析

- `parse_markdown_text(markdown_text)`
- `parse_markdown_file(file_path)`
- `parse_markdown_text_with_types(markdown_text)`
- `parse_markdown_file_with_types(file_path)`

### 分组

- `run_grouping_pipeline(file_path, len_tol=100)`

### Step3

- `run_rule_pipeline(...)`
- `run_model_pipeline(...)`
- `export_step_outputs(...)`


## 18. 总结

`tools2` 现在已经是：

- 独立的
- 可运行的
- 模块边界清晰的
- 面向复用的
- 对外可直接调用的

如果你后面只想把它当成一个“业务元素和 group 处理工具包”，完全可以只使用：

- `parse_markdown_text`
- `parse_markdown_file`
- `run_grouping_pipeline`

而不必关心底层具体如何分成 parser / grouping / rendering / assignment。

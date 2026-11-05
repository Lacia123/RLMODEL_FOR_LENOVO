# NLP API 接口文档（测试与部署）

本文档用于本目录下的接口联调、冒烟测试与部署核对，当前包含两个服务：

- 关键词提取服务：`/keywords`
- Block 权重打分服务：`/score/blocks`

---

## 1. 关键词提取接口

### 1.1 基本信息

- **接口地址**：`http://36.138.56.246:8000/keywords`
- **请求方式**：`POST`
- **Content-Type**：`application/json`

### 1.2 请求参数

| 参数 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `text` | `string` | 是 | 待提取关键词的文本内容 |
| `topk` | `integer` | 否 | 返回关键词数量，默认 `3`，建议范围 `1~10` |

### 1.3 请求示例

```json
{
  "text": "人工智能正在推动金融、医疗和制造业的效率提升。",
  "topk": 3
}
```

### 1.4 响应示例

```json
{
  "keywords": [
    "人工智能",
    "金融",
    "制造业"
  ]
}
```

### 1.5 错误示例

`400 Bad Request`

```json
{
  "detail": "text不能为空"
}
```

`500 Internal Server Error`

```json
{
  "detail": "关键词提取失败: xxx"
}
```

### 1.6 curl 测试示例

```bash
curl -X POST "http://36.138.56.246:8000/keywords" \
  -H "Content-Type: application/json" \
  -d "{\"text\":\"人工智能正在推动金融、医疗和制造业的效率提升。\",\"topk\":3}"
```

---

## 2. Block 权重打分接口

### 2.1 基本信息

- **接口地址**：`http://36.138.56.246:8001/score/blocks`
- **请求方式**：`POST`
- **Content-Type**：`application/json`

### 2.2 请求参数

| 参数 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `blocks` | `array` | 是 | block 列表，每个 block 为三层嵌套结构 `[[[...]]]` |

### 2.3 请求示例

```json
{
  "blocks": [
    [[
      {"type": "h1", "raw_text": "人工智能行业趋势分析"},
      {"type": "paragraph", "raw_text": "人工智能正在改变医疗和金融行业"}
    ]],
    [[
      {"type": "h2", "raw_text": "市场规模"},
      {"type": "table", "raw_text": "2023年市场规模增长明显"}
    ]]
  ]
}
```

### 2.4 响应示例

```json
{
  "weights_only": [
    [5, 1],
    [5, 1]
  ],
  "detailed_results": [
    [
      {
        "type": "h1",
        "raw_text": "人工智能行业趋势分析",
        "semantic_text": "人工智能行业趋势分析",
        "semantic_similarity": 0.865421,
        "semantic_score": 1.0,
        "type_score": 1.0,
        "final_score_raw": 1.0,
        "weight": 5,
        "reason": "..."
      }
    ]
  ]
}
```

### 2.5 curl 测试示例

```bash
curl -X POST "http://36.138.56.246:8001/score/blocks" \
  -H "Content-Type: application/json" \
  -d "{\"blocks\":[[[{\"type\":\"h1\",\"raw_text\":\"人工智能行业趋势分析\"},{\"type\":\"paragraph\",\"raw_text\":\"人工智能正在改变医疗和金融行业\"}]],[[{\"type\":\"h2\",\"raw_text\":\"市场规模\"},{\"type\":\"table\",\"raw_text\":\"2023年市场规模增长明显\"}]]]}"
```

---

## 3. 与 tools2 Step3 的联调用法

如果你在 `tools2` 中已启用 `step3_blocks` 导出，可直接把生成的 JSON 作为 `/score/blocks` 的入参体。

- 典型目录：`temp/md_step3_blocks/*.json`
- 文件结构：顶层包含 `blocks` 字段，可直接 POST

---

## 4. 部署前检查清单

- 两个端口可访问：`8000`、`8001`
- 服务进程已启动且无报错日志
- `Content-Type` 为 `application/json`
- `/keywords` 与 `/score/blocks` 均完成一次成功请求
- 业务样例（真实文本与真实 blocks）测试通过

---

## 5. 常见问题

- **返回 400**：优先检查必填字段是否为空、字段名是否拼写正确。
- **返回 500**：查看服务日志，重点检查模型加载、依赖包与输入格式。
- **打分结果异常**：确认 `blocks` 是否是三层嵌套结构，且每个元素包含 `type` 与 `raw_text`。
# models

该目录用于存放 `tools2` 独立流程生成和使用的模型文件。

当前约定：

- `linear_model.json`
  - `tools2/assignment_model.py` 训练或加载的默认模型文件
  - 路径由 `tools2/model_config.json` 的 `model_path` 控制

说明：

- 该目录只放 `tools2` 自己的模型产物，不再和旧 `test2/Model/models` 共用。
- 如果需要切换模型版本，优先通过 `tools2/model_config.json` 修改路径，而不是在代码中硬编码。

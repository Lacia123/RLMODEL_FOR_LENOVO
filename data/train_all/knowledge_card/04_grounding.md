# 事实锚定（Grounding）

把 grounding 想成迫使助手「出示小票」：回答应能指回已挂载的笔记/制度，而不是凭空编造缺失事实。

[高亮](https://example.com/action/highlight)

[重新生成](https://example.com/action/regenerate)

[删除](https://example.com/action/delete)

---

## 核心定义

一种生成策略：模型输出受到检索到的源文档约束，或需要与之核对。

[检索](https://example.com/glossary/retrieval)

与「带引用作答」密切相关。

---

## 直观理解：锚定 vs 瞎猜

[![带引用的锚定回答](https://placehold.co/800x600.png?text=training-image)](https://example.com/learn/grounding)

**允许的行为：**

只引用或转述笔记本/制度文件支持的内容。

---

## 为何重要

没有锚定时，流畅回答仍可能是错的。在入职流程里，未锚定步骤会造出虚假按钮、虚假路径和不可执行的手册。

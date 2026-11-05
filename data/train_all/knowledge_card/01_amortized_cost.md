# 摊销代价（Amortized Cost）

可以把它想成「月结账单」：大多数日子只买便宜咖啡，偶尔一顿大餐，把贵操作摊到很多次便宜操作上，看长期平均。

[高亮](https://example.com/action/highlight)

[重新生成](https://example.com/action/regenerate)

[删除](https://example.com/action/delete)

---

## 核心定义

在最坏情况下的一长串操作中，**单次操作的平均耗时**，而不是某一次调用的耗时。

[操作序列](https://example.com/glossary/operation-sequence)

也称为「长期平均代价」。

---

## 直观理解：动态数组扩容

[![动态数组扩容代价曲线](https://placehold.co/800x600.png?text=training-image)](https://example.com/learn/amortized-resize)

**要点：**

绝大多数 `append` 是 O(1)；偶尔扩容看起来很贵，但平均仍是 O(1)。

---

## 易错提醒

摊销 O(1) 不等于「每一次都是 O(1)」。单次扩容仍可能是 O(n)。

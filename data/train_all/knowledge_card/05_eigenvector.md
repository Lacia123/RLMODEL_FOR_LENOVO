# 特征向量（Eigenvector）

把线性变换想象成一台「拉伸箭头」的机器：多数箭头会被旋转并改长度，但特征向量只变长或变短——方向仍落在同一条直线上。

[高亮](https://example.com/action/highlight)

[重新生成](https://example.com/action/regenerate)

[收藏](https://example.com/action/save)

---

## 核心定义

非零向量 v 满足 Av = λv，其中标量 λ 称为特征值。

[特征值](https://example.com/glossary/eigenvalue)

也可描述为线性映射 A 的「不变方向」。

---

## 直观理解：Av = λv

[![特征向量沿直线被拉伸](https://placehold.co/800x600.png?text=training-image)](https://example.com/learn/eigenvector)

**步骤清单：**

1. 解 det(A − λI) = 0  
2. 对每个 λ，解 (A − λI)v = 0  
3. 排除零向量

---

## 易错提醒

求出 λ 还不够。你仍需找到真正落在特征线上的零空间向量。

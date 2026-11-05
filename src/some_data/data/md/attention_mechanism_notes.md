# 注意力机制的计算路线图

注意力机制根据输入内容动态分配权重，使模型能够从大量信息中选择当前最相关的部分。

## 从三个矩阵开始

输入向量经过不同的线性变换，得到查询、键和值：

- Query：当前正在寻找什么
- Key：每个位置可以用什么特征参与匹配
- Value：匹配成功后实际汇总的信息

它们通常记为 \(Q\)、\(K\) 和 \(V\)。

## 缩放点积注意力

第一步计算查询和键的相似度：

$$
S=QK^T
$$

随后除以维度缩放项，再经过 Softmax：

$$
A=\operatorname{softmax}\left(\frac{QK^T}{\sqrt{d_k}}\right)
$$

最终使用权重矩阵汇总值向量：

$$
\operatorname{Attention}(Q,K,V)=AV
$$

> 除以 \(\sqrt{d_k}\) 是为了避免点积随维度增大而过大，导致 Softmax 梯度变小。

## 一个简化的实现

```python
import torch

def attention(query, key, value):
    scale = query.size(-1) ** 0.5
    scores = query @ key.transpose(-2, -1) / scale
    weights = torch.softmax(scores, dim=-1)
    return weights @ value
```

这段代码省略了掩码、多头拆分和 Dropout，但保留了核心计算顺序。

## 多头注意力为何有效

不同注意力头可以学习不同类型的关系。

| 注意力头可能关注的内容 | 示例 |
| --- | --- |
| 局部搭配 | 形容词与名词 |
| 长距离依赖 | 代词与前文实体 |
| 位置模式 | 句首、句尾或分隔符 |

多个头的结果拼接后再做一次线性映射，从而融合不同视角。

## 掩码的两种用途

### Padding Mask

阻止模型关注补齐长度时加入的无效位置。

### Causal Mask

阻止当前位置看到未来 token，保证自回归生成过程不泄露答案。

**两种掩码解决的问题不同，不能相互替代。**

## 容易混淆的地方

- 注意力权重高不等于该 token 对最终预测具有绝对因果作用
- 多头数量增加不一定提升效果，还会增加显存开销
- 位置编码解决顺序信息，注意力本身并不知道先后关系
- Cross-Attention 的 Query 与 Key、Value 来自不同序列

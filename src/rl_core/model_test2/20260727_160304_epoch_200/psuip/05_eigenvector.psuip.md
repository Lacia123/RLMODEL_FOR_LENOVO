<layout:root>
  <layout:column alignItems="stretch">

    <multiActionCard>
      <actionLabel>特征向量（Eigenvector）</actionLabel>
      <description>把线性变换想象成一台「拉伸箭头」的机器：多数箭头会被旋转并改长度，但特征向量只变长或变短——方向仍落在同一条直线上。</description>
      <primaryAction href="https://example.com/action/highlight">高亮</primaryAction>
      <secondaryAction href="https://example.com/action/regenerate">重新生成</secondaryAction>
      <secondaryAction href="https://example.com/action/save">收藏</secondaryAction>
    </multiActionCard>

    <confirmableCard>
      <title>核心定义</title>
      <body>非零向量 v 满足 Av = λv，其中标量 λ 称为特征值。</body>
      <primaryAction href="https://example.com/glossary/eigenvalue">特征值</primaryAction>
      <tag>也可描述为线性映射 A 的「不变方向」。</tag>
    </confirmableCard>

    <summaryCard>
      <title>直观理解：Av = λv</title>
      <topImage src="https://placehold.co/800x600.png?text=training-image" href="https://example.com/learn/eigenvector"></topImage>
      <text>**步骤清单：**</text>
      <topImage>
    解 det(A − λI) = 0
    对每个 λ，解 (A − λI)v = 0
    排除零向量
      </topImage>
    </summaryCard>

    <textCard>
      <text_title>易错提醒</text_title>
      <text_text>求出 λ 还不够。你仍需找到真正落在特征线上的零空间向量。</text_text>
    </textCard>

  </layout:column>
</layout:root>

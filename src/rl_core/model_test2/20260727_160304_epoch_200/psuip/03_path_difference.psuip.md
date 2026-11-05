<layout:root>
  <layout:column alignItems="stretch">

    <multiActionCard>
      <actionLabel>光程差（Path Difference）</actionLabel>
      <description>想象两名选手从不同闸门出发，在屏幕上会合：其中一人多跑的那段距离，就是光程差。</description>
      <primaryAction href="https://example.com/action/highlight">高亮</primaryAction>
      <secondaryAction href="https://example.com/action/regenerate">重新生成</secondaryAction>
      <secondaryAction href="https://example.com/action/ask">追问</secondaryAction>
    </multiActionCard>

    <confirmableCard>
      <title>核心定义</title>
      <body>Δ 表示两个相干光源到同一观察点的光程长度之差。</body>
      <primaryAction href="https://example.com/glossary/coherent-sources">相干光源</primaryAction>
      <tag>部分教材也写作 δ。</tag>
    </confirmableCard>

    <summaryCard>
      <title>直观理解：双缝干涉</title>
      <topImage src="https://placehold.co/800x600.png?text=training-image" href="https://example.com/learn/path-difference"></topImage>
      <text>**亮纹近似条件：**</text>
      <topImage>Δ ≈ mλ（m = 0, ±1, ±2, …）</topImage>
    </summaryCard>

    <textCard>
      <text_title>边界检查</text_title>
      <text_text>若 Δ 约为 λ 的半整数倍，两列波反相到达并抵消——出现暗纹。</text_text>
    </textCard>

  </layout:column>
</layout:root>

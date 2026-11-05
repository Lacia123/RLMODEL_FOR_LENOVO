<layout:root>
  <layout:column alignItems="stretch">

    <multiActionCard>
      <label>摊销代价（Amortized Cost）</label>
      <description>可以把它想成「月结账单」：大多数日子只买便宜咖啡，偶尔一顿大餐，把贵操作摊到很多次便宜操作上，看长期平均。</description>
      <primaryAction href="https://example.com/action/highlight">高亮</primaryAction>
      <secondaryAction href="https://example.com/action/regenerate">重新生成</secondaryAction>
      <secondaryAction href="https://example.com/action/delete">删除</secondaryAction>
    </multiActionCard>

    <confirmableCard>
      <title>核心定义</title>
      <body>在最坏情况下的一长串操作中，**单次操作的平均耗时**，而不是某一次调用的耗时。</body>
      <cornerIconAction href="https://example.com/glossary/operation-sequence">操作序列</cornerIconAction>
      <tag>也称为「长期平均代价」。</tag>
    </confirmableCard>

    <contentDisplayCard>
      <price>直观理解：动态数组扩容</price>
      <image src="https://placehold.co/800x600.png?text=training-image" href="https://example.com/learn/amortized-resize"></image>
      <location>**要点：**</location>
      <title>绝大多数 `append` 是 O(1)；偶尔扩容看起来很贵，但平均仍是 O(1)。</title>
    </contentDisplayCard>

    <textCard>
      <text_title>易错提醒</text_title>
      <text_subtitle>摊销 O(1) 不等于「每一次都是 O(1)」。单次扩容仍可能是 O(n)。</text_subtitle>
    </textCard>

  </layout:column>
</layout:root>

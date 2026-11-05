<layout:root>
  <layout:column alignItems="stretch">

    <multiActionCard>
      <actionLabel>事实锚定（Grounding）</actionLabel>
      <description>把 grounding 想成迫使助手「出示小票」：回答应能指回已挂载的笔记/制度，而不是凭空编造缺失事实。</description>
      <primaryAction href="https://example.com/action/highlight">高亮</primaryAction>
      <secondaryAction href="https://example.com/action/regenerate">重新生成</secondaryAction>
      <secondaryAction href="https://example.com/action/delete">删除</secondaryAction>
    </multiActionCard>

    <confirmableCard>
      <title>核心定义</title>
      <body>一种生成策略：模型输出受到检索到的源文档约束，或需要与之核对。</body>
      <primaryAction href="https://example.com/glossary/retrieval">检索</primaryAction>
      <tag>与「带引用作答」密切相关。</tag>
    </confirmableCard>

    <summaryCard>
      <title>直观理解：锚定 vs 瞎猜</title>
      <topImage src="https://placehold.co/800x600.png?text=training-image" href="https://example.com/learn/grounding"></topImage>
      <text>**允许的行为：**</text>
      <topImage>只引用或转述笔记本/制度文件支持的内容。</topImage>
    </summaryCard>

    <textCard>
      <text_title>为何重要</text_title>
      <text_text>没有锚定时，流畅回答仍可能是错的。在入职流程里，未锚定步骤会造出虚假按钮、虚假路径和不可执行的手册。</text_text>
    </textCard>

  </layout:column>
</layout:root>

<layout:root>
  <layout:column alignItems="stretch">

    <multiActionCard>
      <label>事实锚定（Grounding）</label>
      <description>把 grounding 想成迫使助手「出示小票」：回答应能指回已挂载的笔记/制度，而不是凭空编造缺失事实。</description>
      <primaryAction href="https://example.com/action/highlight">高亮</primaryAction>
      <secondaryAction href="https://example.com/action/regenerate">重新生成</secondaryAction>
      <secondaryAction href="https://example.com/action/delete">删除</secondaryAction>
    </multiActionCard>

    <confirmableCard>
      <title>核心定义</title>
      <body>一种生成策略：模型输出受到检索到的源文档约束，或需要与之核对。</body>
      <cornerIconAction href="https://example.com/glossary/retrieval">检索</cornerIconAction>
      <tag>与「带引用作答」密切相关。</tag>
    </confirmableCard>

    <contentDisplayCard>
      <price>直观理解：锚定 vs 瞎猜</price>
      <image src="https://placehold.co/800x600.png?text=training-image" href="https://example.com/learn/grounding"></image>
      <location>**允许的行为：**</location>
      <title>只引用或转述笔记本/制度文件支持的内容。</title>
    </contentDisplayCard>

    <textCard>
      <text_title>为何重要</text_title>
      <text_subtitle>没有锚定时，流畅回答仍可能是错的。在入职流程里，未锚定步骤会造出虚假按钮、虚假路径和不可执行的手册。</text_subtitle>
    </textCard>

  </layout:column>
</layout:root>

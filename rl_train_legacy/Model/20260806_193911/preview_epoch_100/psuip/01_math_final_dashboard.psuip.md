<layout:root>
  <layout:column alignItems="stretch">

    <textCard>
      <text_title>Prepare for Math Final Exams</text_title>
      <text_subtitle>Today's Review Focus: Operations of Higher-order Functions</text_subtitle>
      <text_text>&lt;button&gt;✦ View Full Schedule&lt;/button&gt;</text_text>
    </textCard>

    <showcaseCard>
      <subtitle>相关文件</subtitle>
      <commonListItem>
        <icon>🎤</icon>
        <layout:column>
          <title href="ding://navigate-internal?action=open_smart_doc&amp;url=file%3A%2F%2F%2Fstorage%2Fdoc%2Flecture_transcription.md&amp;title=Lecture%20transcription">Lecture transcription</title>
        </layout:column>
      </commonListItem>
      <imageTextItem>
        <text>Classroom audio · today</text>
      </imageTextItem>
      <commonListItem>
        <icon>📷</icon>
        <layout:column>
          <title href="ding://navigate-internal?action=open_smart_doc&amp;url=file%3A%2F%2F%2Fstorage%2Fdoc%2Fcamera_roll&amp;title=Smart%20camera%20roll">Smart camera roll</title>
        </layout:column>
      </commonListItem>
      <imageTextItem>
        <text>4 captures this week</text>
      </imageTextItem>
      <commonListItem>
        <icon>✏️</icon>
        <layout:column>
          <title href="ding://navigate-internal?action=open_smart_doc&amp;url=file%3A%2F%2F%2Fstorage%2Fdoc%2Fhandwriting&amp;title=Handwriting%20space">Handwriting space</title>
        </layout:column>
      </commonListItem>
      <imageTextItem>
        <text>Notes from July 18</text>
      </imageTextItem>
      <commonListItem>
        <icon>📁</icon>
      </commonListItem>
      <imageTextItem>
        <title href="ding://navigate-internal?action=open_smart_doc&amp;url=file%3A%2F%2F%2Fstorage%2Fdoc%2Fcourse_files&amp;title=Course%20files">Course files</title>
      </imageTextItem>
      <imageTextItem>
        <title>12MB Shared folder</title>
      </imageTextItem>
      <imageTextItem>
        <title>4 Related Files</title>
      </imageTextItem>
    </showcaseCard>

    <layout:row>
    <targetStatCard>
      <text>Past Exam Papers</text>
      <subtitle>PAPERS</subtitle>
      <title>3</title>
      <caption>Past papers</caption>
    </targetStatCard>

    <targetStatCard>
      <text>Error Collection</text>
      <subtitle>PRACTICE</subtitle>
      <title>23</title>
      <caption>Practice Questions</caption>
    </targetStatCard>
    </layout:row>

    <targetStatCard>
      <text>Mock Self-test</text>
      <subtitle>QUESTIONS</subtitle>
      <title>23</title>
      <caption>Questions</caption>
    </targetStatCard>

    [Topology|title=Knowledge Graph]
    @@@
    {
      "nodes": [
        {"id": "ux", "label": "User experience design"},
        {"id": "agent", "label": "Agent AI"},
        {"id": "pkb", "label": "PKB"},
        {"id": "tool", "label": "AI Tool"},
        {"id": "nexus", "label": "Nexus"},
        {"id": "entry", "label": "Unified Entry"}
      ],
      "edges": [
        {"from": "ux", "to": "agent"},
        {"from": "ux", "to": "pkb"},
        {"from": "ux", "to": "tool"},
        {"from": "ux", "to": "nexus"},
        {"from": "ux", "to": "entry"}
      ]
    }
    @@@

    <textCard>
      <text_subtitle>Today's Review Note</text_subtitle>
      <text_title>Introduction to LCCDEs</text_title>
      <text_text>A linear constant coefficient differential equation (LCCDE) has the form:</text_text>
      <text_subtitle>$$a_n y^{(n)} + a_{n-1} y^{(n-1)} + \cdots + a_1 y' + a_0 y = f(x)$$</text_subtitle>
      <text_subtitle>where each $a_i$ is constant and $f(x)$ is a known forcing function.</text_subtitle>
      <text_subtitle>Homogeneous Equations</text_subtitle>
      <text_subtitle>When $f(x) = 0$, the equation is homogeneous. The general solution $y_h(x)$ comes from the characteristic equation:</text_subtitle>
      <text_subtitle>$$a_n r^n + a_{n-1} r^{n-1} + \cdots + a_1 r + a_0 = 0$$</text_subtitle>
      <text_subtitle>**Distinct Real Roots:** $y_h(x) = C_1 e^{r_1 x} + \cdots + C_n e^{r_n x}$</text_subtitle>
      <text_subtitle>**Repeated Real Roots:** If $r$ has multiplicity $k$, include $e^{rx}$, $xe^{rx}$, up to $x^{k-1}e^{rx}$.</text_subtitle>
      <text_subtitle>**Complex Conjugate Roots:** Include $e^{\alpha x}\cos(\beta x)$ and $e^{\alpha x}\sin(\beta x)$.</text_subtitle>
    </textCard>

    <mistakesCard>
      <mistakesCardItem type="warning">
        <title>Weak Spots</title>
      </mistakesCardItem>
      <mistakesCardItem type="warning">
        <title>Multivariable Calculus</title>
      </mistakesCardItem>
      <mistakesCardItem type="normal">
        <caption>38% Mastery</caption>
      </mistakesCardItem>
      <mistakesCardItem type="normal">
        <caption>12 Mistakes</caption>
      </mistakesCardItem>
      <mistakesCardItem type="normal">
        <caption>Linear Algebra (Matrix)</caption>
      </mistakesCardItem>
      <mistakesCardItem type="normal">
        <caption>52% Mastery</caption>
      </mistakesCardItem>
      <mistakesCardItem type="normal">
        <caption>8 Mistakes</caption>
      </mistakesCardItem>
      <mistakesCardItem type="normal">
        <caption>Vector Spaces</caption>
      </mistakesCardItem>
      <mistakesCardItem type="normal">
        <caption>61% Mastery</caption>
      </mistakesCardItem>
      <mistakesCardItem type="normal">
        <caption>5 Mistakes</caption>
      </mistakesCardItem>
    </mistakesCard>

  </layout:column>
</layout:root>

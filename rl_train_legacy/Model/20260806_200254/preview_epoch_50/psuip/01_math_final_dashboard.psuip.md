<layout:root>
  <layout:column alignItems="stretch">

    <textCard>
      <text_title>Prepare for Math Final Exams</text_title>
      <text_text>Today's Review Focus: Operations of Higher-order Functions</text_text>
      <text_text>&lt;button&gt;✦ View Full Schedule&lt;/button&gt;</text_text>
    </textCard>

    <showcaseCard>
      <title>相关文件</title>
      <commonListItem>
        <icon>🎤</icon>
        <layout:column>
          <title href="ding://navigate-internal?action=open_smart_doc&amp;url=file%3A%2F%2F%2Fstorage%2Fdoc%2Flecture_transcription.md&amp;title=Lecture%20transcription">Lecture transcription</title>
          <text>Classroom audio · today</text>
        </layout:column>
      </commonListItem>
      <commonListItem>
        <icon>📷</icon>
        <layout:column>
          <title href="ding://navigate-internal?action=open_smart_doc&amp;url=file%3A%2F%2F%2Fstorage%2Fdoc%2Fcamera_roll&amp;title=Smart%20camera%20roll">Smart camera roll</title>
          <text>4 captures this week</text>
        </layout:column>
      </commonListItem>
      <commonListItem>
        <icon>✏️</icon>
        <layout:column>
          <title href="ding://navigate-internal?action=open_smart_doc&amp;url=file%3A%2F%2F%2Fstorage%2Fdoc%2Fhandwriting&amp;title=Handwriting%20space">Handwriting space</title>
          <text>Notes from July 18</text>
        </layout:column>
      </commonListItem>
      <commonListItem>
        <icon>📁</icon>
        <layout:column>
          <title href="ding://navigate-internal?action=open_smart_doc&amp;url=file%3A%2F%2F%2Fstorage%2Fdoc%2Fcourse_files&amp;title=Course%20files">Course files</title>
          <text>12MB Shared folder</text>
        </layout:column>
      </commonListItem>
      <commonListItem>
        <layout:column>
          <text>4 Related Files</text>
        </layout:column>
      </commonListItem>
    </showcaseCard>

    <layout:row>
    <targetStatCard>
      <subtitle>Past Exam Papers</subtitle>
      <caption>PAPERS</caption>
      <text>3</text>
      <title>Past papers</title>
    </targetStatCard>

    <targetStatCard>
      <subtitle>Error Collection</subtitle>
      <caption>PRACTICE</caption>
      <text>23</text>
      <title>Practice Questions</title>
    </targetStatCard>
    </layout:row>

    <targetStatCard>
      <subtitle>Mock Self-test</subtitle>
      <caption>QUESTIONS</caption>
      <text>23</text>
      <title>Questions</title>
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

    <layout:row>
    <textCard>
      <text_title>Today's Review Note</text_title>
      <text_text>Introduction to LCCDEs</text_text>
      <text_text>A linear constant coefficient differential equation (LCCDE) has the form:</text_text>
      <text_text>$$a_n y^{(n)} + a_{n-1} y^{(n-1)} + \cdots + a_1 y' + a_0 y = f(x)$$</text_text>
      <text_text>where each $a_i$ is constant and $f(x)$ is a known forcing function.</text_text>
    </textCard>

    <textCard>
      <text_title>Homogeneous Equations</text_title>
      <text_text>When $f(x) = 0$, the equation is homogeneous. The general solution $y_h(x)$ comes from the characteristic equation:</text_text>
      <text_text>$$a_n r^n + a_{n-1} r^{n-1} + \cdots + a_1 r + a_0 = 0$$</text_text>
      <text_text>**Distinct Real Roots:** $y_h(x) = C_1 e^{r_1 x} + \cdots + C_n e^{r_n x}$</text_text>
      <text_text>**Repeated Real Roots:** If $r$ has multiplicity $k$, include $e^{rx}$, $xe^{rx}$, up to $x^{k-1}e^{rx}$.</text_text>
      <text_text>**Complex Conjugate Roots:** Include $e^{\alpha x}\cos(\beta x)$ and $e^{\alpha x}\sin(\beta x)$.</text_text>
    </textCard>
    </layout:row>

    <mistakesCard>
      <mistakesCardItem type="error">
        <text>Weak Spots</text>
      </mistakesCardItem>
      <mistakesCardItem type="error">
        <text>Multivariable Calculus</text>
      </mistakesCardItem>
      <mistakesCardItem type="error">
        <text>38% Mastery</text>
      </mistakesCardItem>
      <mistakesCardItem type="error">
        <text>12 Mistakes</text>
      </mistakesCardItem>
      <mistakesCardItem type="error">
        <text>Linear Algebra (Matrix)</text>
      </mistakesCardItem>
      <mistakesCardItem type="error">
        <text>52% Mastery</text>
      </mistakesCardItem>
      <mistakesCardItem type="error">
        <text>8 Mistakes</text>
      </mistakesCardItem>
      <mistakesCardItem type="error">
        <text>Vector Spaces</text>
      </mistakesCardItem>
      <mistakesCardItem type="error">
        <text>61% Mastery</text>
      </mistakesCardItem>
      <mistakesCardItem type="error">
        <text>5 Mistakes</text>
      </mistakesCardItem>
    </mistakesCard>

  </layout:column>
</layout:root>

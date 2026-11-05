<layout:gallery>

<heroCard>
  <badge>#9123</badge>
  <title>如何用 Python 生成 PDF 文件</title>
  <subtitle>Python 提供了多种库来生成 PDF 文件，适用于从简单文本到复杂布局的各类需求。本文将介绍主流方法、核心库及其使用示例。</subtitle>
</heroCard>

<tableCard>
  <title>常用 PDF 生成库对比</title>
  <table>
| 库名 | 适用场景 | 学习曲线 | 支持中文 | 表格支持 | 图像支持 |
|------|---------|----------|----------|-----------|------------|
| `reportlab` | 高度定制化 PDF（报表、发票） | 中等 | 需配置字体 | ✅ | ✅ |
| `fpdf2` | 简单文档、轻量级生成 | 简单 | 需额外设置 | ✅ | ✅ |
| `weasyprint` | HTML/CSS 转 PDF | 简单 | ✅（基于浏览器渲染） | ✅ | ✅ |
| `pdfkit` + `wkhtmltopdf` | HTML 转 PDF（高级样式） | 中等 | 需配置 | ✅ | ✅ |
| `PyPDF2` / `pypdf` | PDF 编辑/合并，不用于生成内容 | 简单 | ❌（仅操作已有 PDF） | ⚠️有限 | ⚠️有限 |
  </table>
  <footer>✅ 推荐初学者从 `fpdf2` 或 `weasyprint` 入手；复杂报表推荐 `reportlab`。</footer>
</tableCard>

<contentDisplayCard>
  <title>方法一：使用 `fpdf2`（简单易用）</title>
  <subtitle>安装：```bash pip install fpdf2 ```</subtitle>
  <tags>示例：生成带标题和段落的 PDF</tags>
  <location>代码：```python from fpdf import FPDF # 创建 PDF 对象 pdf = FPDF() pdf.add_page() pdf.set_font("Arial", size=12) # 添加内容 pdf.cell(0, 10, "Hello, 这是一个PDF文件！", ln=True, align='C') pdf.ln(10) # 换行 pdf.multi_cell(0, 10, "这是多行文本内容，可以自动换行。适用于段落描述。") # 输出文件 pdf.output("example.pdf") ```</location>
  <tags>支持中文（需添加字体）：</tags>
  <price>代码：```python pdf = FPDF() pdf.add_page() # 将 SimHei.ttf 放在项目目录下 pdf.add_font("SimHei", "", "SimHei.ttf", uni=True) pdf.set_font("SimHei", size=12) pdf.cell(0, 10, "你好，世界！", ln=True, align='C') pdf.output("chinese.pdf") ```</price>
  <rating>💡 下载常见中文字体（如 SimHei.ttf）并确保路径正确。</rating>
  <cta href="https://pyfpdf.github.io/fpdf2/">立即查看 fpdf2 文档</cta>
</contentDisplayCard>

<contentDisplayCard>
  <title>方法二：使用 `ReportLab`（专业报表）</title>
  <subtitle>安装：```bash pip install reportlab ```</subtitle>
  <tags>示例：创建包含表格的 PDF 报表</tags>
  <location>代码：```python from reportlab.lib.pagesizes import A4 from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph from reportlab.lib.styles import getSampleStyleSheet from reportlab.lib.units import inch from reportlab.lib import colors # 创建文档 doc = SimpleDocTemplate("report.pdf", pagesize=A4) elements = [] # 数据 data = [ ["姓名", "年龄", "城市"], ["张三", "28", "北京"], ["李四", "32", "上海"], ["王五", "25", "深圳"] ] # 创建表格 table = Table(data, colWidths=[1.5*inch, 1*inch, 1.5*inch]) table.setStyle(TableStyle([ ('BACKGROUND', (0,0), (-1,0), colors.gray), ('TEXTCOLOR', (0,0), (-1,0), colors.whitesmoke), ('ALIGN', (0,0), (-1,-1), 'CENTER'), ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'), ('FONTSIZE', (0,0), (-1,-1), 12), ('BOTTOMPADDING', (0,0), (-1,0), 12), ('GRID', (0,0), (-1,-1), 1, colors.black) ])) elements.append(table) doc.build(elements) ```</location>
  <rating>⚠️ ReportLab 默认不支持中文，需注册字体：```python from reportlab.pdfbase import pdfmetrics from reportlab.pdfbase.ttfonts import TTFont pdfmetrics.registerFont(TTFont('SimSun', 'simsun.ttc')) ``` 然后在样式中使用 `'fontName': 'SimSun'`。</rating>
  <cta href="https://www.reportlab.com/docs/reportlab-userguide.pdf">立即查看 ReportLab 官方文档</cta>
</contentDisplayCard>

<contentDisplayCard>
  <title>方法三：HTML 转 PDF（推荐用于复杂排版）</title>
  <subtitle>使用 `weasyprint`</subtitle>
  <tags>安装：```bash pip install weasyprint ```</tags>
  <location>示例：```python from weasyprint import HTML html_content = """ <html> <head> <style> body { font-family: sans-serif; } h1 { color: navy; } table { border-collapse: collapse; width: 100%; } td, th { border: 1px solid #ddd; padding: 8px; } </style> </head> <body> <h1>用户报告</h1> <p>这是一个通过 HTML 和 CSS 渲染生成的 PDF。</p> <table> <tr><th>姓名</th><th>分数</th></tr> <tr><td>小明</td><td>95</td></tr> <tr><td>小红</td><td>98</td></tr> </table> </body> </html> """ HTML(string=html_content).write_pdf("report_from_html.pdf") ```</location>
  <rating>✅ 自动支持中文（若系统有中文字体），可嵌入 Web 字体提升兼容性。</rating>
  <cta href="https://weasyprint.org/">立即查看 WeasyPrint 文档</cta>
</contentDisplayCard>

<metricCard>
  <metric_label>图表示例</metric_label>
  <metric_value>各库适用场景分布</metric_value>
  <chart_mini chart="pie" title="PDF生成库适用场景">
| 库名       | 占比 |
|------------|------|
| fpdf2      | 25%  |
| reportlab  | 35%  |
| weasyprint | 30%  |
| 其他       | 10%  |
  </chart_mini>
</metricCard>

<feedListCard>
  <title>最佳实践建议</title>
  <items>
    <text><strong>简单文本输出</strong> → `fpdf2`</text>
  </items>
  <items>
    <text><strong>财务报表、发票</strong> → `reportlab`</text>
  </items>
  <items>
    <text><strong>已有网页内容转 PDF</strong> → `weasyprint` 或 `pdfkit`</text>
  </items>
  <items>
    <text><strong>需要页眉页脚、分栏、水印</strong> → `reportlab` 更灵活</text>
  </items>
  <items>
    <text><strong>动态数据可视化+PDF导出</strong> → 结合 Matplotlib 生成图像后插入 PDF</text>
  </items>
</feedListCard>

<contentDisplayCard>
  <title>插入图像示例（fpdf2）</title>
  <subtitle>```python pdf = FPDF() pdf.add_page() pdf.set_font("Arial", size=12) pdf.cell(0, 10, "图表展示", ln=True) pdf.image("plot.png", x=10, y=30, w=100) # 插入本地图片 pdf.output("with_image.pdf") ```</subtitle>
</contentDisplayCard>

<tableCard>
  <title>总结：选择指南</title>
  <table>
| 需求 | 推荐工具 |
|------|-----------|
| 快速生成简单文档 | `fpdf2` |
| 高精度坐标控制、报表打印 | `reportlab` |
| 利用现有 HTML/CSS 设计 | `weasyprint` |
| 批量抓取网页为 PDF | `pdfkit` |
| 合并/加密已有 PDF | `pypdf` |
  </table>
</tableCard>

<actionCard>
  <title>完整代码示例集合</title>
  <cta_primary href="https://github.com/example/python-pdf-examples">立即查看完整代码示例集合</cta_primary>
</actionCard>

</layout:gallery>
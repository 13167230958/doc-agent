"""AST → DOCX 直接转换器"""

import re
from pathlib import Path

import mistune
from docx import Document as DocxDocument
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn, nsdecls
from docx.oxml import parse_xml

from doc_agent.logger import get_logger

logger = get_logger("doc_agent.app")

_md_parser = mistune.create_markdown(renderer='ast', plugins=['table', 'strikethrough'])


def convert_md_to_docx(md_path: str | Path, docx_path: str | Path | None = None) -> Path:
    """将Markdown文件转换为DOCX文件"""
    md_path = Path(md_path)
    if docx_path is None:
        docx_path = md_path.with_suffix(".docx")
    else:
        docx_path = Path(docx_path)

    logger.info("开始转换: %s -> %s", md_path, docx_path)

    md_text = md_path.read_text(encoding="utf-8")
    md_text = _preprocess_markdown(md_text)
    ast_nodes = _md_parser(md_text)

    doc = DocxDocument()
    _setup_styles(doc)

    stats = {"headings": 0, "paragraphs": 0, "tables": 0}
    _render_ast_to_docx(ast_nodes, doc, stats)

    doc.save(str(docx_path))
    logger.info(
        "转换完成: %s, 含%d个标题, %d个段落, %d个表格",
        docx_path, stats["headings"], stats["paragraphs"], stats["tables"],
    )
    return docx_path


def _preprocess_markdown(md_text: str) -> str:
    """预处理Markdown文本，修复列表项中的冒号续行和碎片化文本。

    修复模式：
    - "- Label\\n\\n  ：Description" → "- Label：Description"
    - "1. Label\\n\\n  ：Description" → "1. Label：Description"
    - 合并冒号续行后面的碎片化文本（如单独成行的 60%、。等）
    """
    lines = md_text.split('\n')
    result = []
    i = 0
    while i < len(lines):
        line = lines[i]
        # 检测列表项（任意缩进级别）
        if re.match(r'^(\s*)([-*]|\d+\.)\s', line):
            result.append(line)
            i += 1
            # 向前查看：跳过空行，检查是否有冒号续行
            j = i
            while j < len(lines) and lines[j].strip() == '':
                j += 1
            if j < len(lines):
                colon_match = re.match(r'^\s+[：:](.*)', lines[j])
                if colon_match:
                    colon_text = colon_match.group(1).strip()
                    result[-1] += '：' + colon_text if colon_text else '：'
                    i = j + 1
                    # 继续合并后续的碎片化文本（如独立的百分比、标点等）
                    while i < len(lines):
                        k = i
                        while k < len(lines) and lines[k].strip() == '':
                            k += 1
                        if k >= len(lines):
                            break
                        next_line = lines[k]
                        # 遇到结构性元素则停止合并
                        if (re.match(r'^\s*([-*]|\d+\.)\s', next_line) or
                                re.match(r'^#{1,6}\s', next_line) or
                                re.match(r'^\s*\|', next_line) or
                                next_line.strip() in ('---', '***', '___')):
                            break
                        # 缩进的纯文本 → 合并为碎片
                        if next_line.startswith('  ') and next_line.strip():
                            result[-1] += next_line.strip()
                            i = k + 1
                        else:
                            break
                    continue
            # 没有找到冒号续行，正常处理
        else:
            result.append(line)
            i += 1
    return '\n'.join(result)


def _setup_styles(doc: DocxDocument) -> None:
    """设置文档默认样式"""
    style = doc.styles["Normal"]
    font = style.font
    font.name = "Calibri"
    font.size = Pt(11)
    # 设置中文字体（安全方式）
    _set_element_cn_font(style.element)

    # 设置所有标题样式为黑色
    for i in range(1, 10):
        style_name = f"Heading {i}"
        if style_name in doc.styles:
            heading_style = doc.styles[style_name]
            heading_style.font.color.rgb = RGBColor(0, 0, 0)

    # 设置页边距
    for section in doc.sections:
        section.left_margin = Inches(1)
        section.right_margin = Inches(1)
        section.top_margin = Inches(1)
        section.bottom_margin = Inches(1)


def _render_ast_to_docx(nodes: list, doc: DocxDocument, stats: dict) -> None:
    """遍历AST节点列表，渲染到DOCX文档"""
    is_first_h1 = True  # 追踪是否为首个h1（文档标题，使用#）
    for node in nodes:
        if not isinstance(node, dict):
            continue
        if node.get("type") == "blank_line":
            continue
        _render_node(node, doc, stats, is_first_h1=is_first_h1)
        # 首个h1（文档标题）只会出现一次
        if node.get("type") == "heading" and node.get("attrs", {}).get("level") == 1 and is_first_h1:
            is_first_h1 = False


def _render_node(node: dict, doc: DocxDocument, stats: dict, is_first_h1: bool = False) -> None:
    """渲染单个AST节点到DOCX"""
    node_type = node.get("type", "")

    if node_type == "heading":
        level = node.get("attrs", {}).get("level", 1)
        text = _extract_plain_text(node.get("children", []))

        if level == 1 and is_first_h1:
            # 文档标题（# 项目名称）：居中、加粗、大字号、不缩进
            para = doc.add_paragraph()
            para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = para.add_run(text)
            run.bold = True
            run.font.size = Pt(22)
            run.font.color.rgb = RGBColor(0, 0, 0)
            run.font.name = "微软雅黑"
            _set_cn_font(run)
            # 标题前后留些间距
            para.paragraph_format.space_before = Pt(24)
            para.paragraph_format.space_after = Pt(18)
        else:
            # 其他标题（##及以下）：级别下移1级，## → Heading 1, ### → Heading 2
            word_level = max(level - 1, 1)
            heading = doc.add_heading(text, level=min(word_level, 9))
            # 强制所有标题为黑色、加粗、不斜体
            for run in heading.runs:
                run.font.color.rgb = RGBColor(0, 0, 0)
                run.font.name = "微软雅黑"
                run.bold = True  # 标题加粗
                run.italic = False  # 清除斜体
                _set_cn_font(run)
        stats["headings"] += 1

    elif node_type == "paragraph":
        # 普通段落：首行缩进2字符（中文文档规范）
        para = doc.add_paragraph()
        _render_inline_to_para(node.get("children", []), para)
        para.paragraph_format.first_line_indent = Pt(22)  # 约2个字符（字体11pt）
        stats["paragraphs"] += 1

    elif node_type == "block_code":
        info = node.get("attrs", {}).get("info", "") or ""
        raw = node.get("raw", "")
        if not raw and node.get("children"):
            raw = _extract_plain_text(node["children"])
        # 代码块：使用灰色背景的段落
        para = doc.add_paragraph()
        para.style = doc.styles["Normal"]
        # 设置底纹
        shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="F0F0F0"/>')
        para.paragraph_format.element.get_or_add_pPr().append(shading)
        run = para.add_run(raw)
        run.font.name = "Consolas"
        run.font.size = Pt(9)
        stats["paragraphs"] += 1

    elif node_type == "list":
        _render_list(node, doc, stats)

    elif node_type == "table":
        _render_table(node, doc, stats)

    elif node_type == "thematic_break":
        # 忽略Markdown分隔符（---、***、___），不在Word中显示横线
        pass

    elif node_type == "block_quote":
        children = node.get("children", [])
        for child in children:
            if isinstance(child, dict) and child.get("type") == "paragraph":
                para = doc.add_paragraph()
                para.paragraph_format.left_indent = Inches(0.5)
                # 添加左边框效果
                _render_inline_to_para(child.get("children", []), para)
                for run in para.runs:
                    run.font.color.rgb = RGBColor(0x66, 0x66, 0x66)
                stats["paragraphs"] += 1

    elif node_type == "block_html":
        raw = node.get("raw", "").strip()
        if raw:
            para = doc.add_paragraph(raw)
            para.runs[0].font.size = Pt(9)
            para.runs[0].font.color.rgb = RGBColor(0x99, 0x99, 0x99)


def _render_inline_to_para(children: list, para) -> None:
    """将内联AST节点渲染为段落中的Runs"""
    for child in children:
        if not isinstance(child, dict):
            continue

        child_type = child.get("type", "")

        if child_type in ("text", "raw_text"):
            text = child.get("raw", child.get("text", ""))
            if text:
                run = para.add_run(text)
                _set_cn_font(run)

        elif child_type == "strong":
            _render_inline_formatted(child.get("children", []), para, bold=True)

        elif child_type == "emphasis":
            _render_inline_formatted(child.get("children", []), para, italic=True)

        elif child_type == "codespan":
            raw = child.get("raw", child.get("text", ""))
            run = para.add_run(raw)
            run.font.name = "Consolas"
            run.font.size = Pt(10)
            # 使用浅灰色背景色模拟inline code
            shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="F0F0F0"/>')
            run._element.get_or_add_rPr().append(shading)

        elif child_type == "link":
            text = _extract_plain_text(child.get("children", []))
            url = child.get("attrs", {}).get("url", "")
            _add_hyperlink(para, url, text)

        elif child_type == "linebreak":
            para.add_run().add_break()

        elif child_type == "softbreak":
            para.add_run("\n")

        elif child_type == "image":
            alt = child.get("attrs", {}).get("alt", "")
            run = para.add_run(f"[图片: {alt}]")
            run.font.color.rgb = RGBColor(0x99, 0x99, 0x99)

        else:
            # 未知类型，尝试提取文本
            raw = child.get("raw", child.get("text", ""))
            if raw:
                run = para.add_run(raw)
                _set_cn_font(run)
            elif child.get("children"):
                _render_inline_to_para(child["children"], para)


def _render_inline_formatted(children: list, para, bold: bool = False, italic: bool = False) -> None:
    """渲染带格式的内联元素"""
    for child in children:
        if not isinstance(child, dict):
            continue
        child_type = child.get("type", "")

        if child_type in ("text", "raw_text"):
            text = child.get("raw", child.get("text", ""))
            run = para.add_run(text)
            run.bold = bold
            run.italic = italic
            _set_cn_font(run)

        elif child_type == "strong":
            _render_inline_formatted(child.get("children", []), para, bold=True, italic=italic)

        elif child_type == "emphasis":
            _render_inline_formatted(child.get("children", []), para, bold=bold, italic=True)

        elif child_type == "codespan":
            raw = child.get("raw", child.get("text", ""))
            run = para.add_run(raw)
            run.font.name = "Consolas"
            run.bold = bold
            run.italic = italic

        elif child_type == "link":
            text = _extract_plain_text(child.get("children", []))
            url = child.get("attrs", {}).get("url", "")
            _add_hyperlink(para, url, text)

        else:
            raw = child.get("raw", child.get("text", ""))
            if raw:
                run = para.add_run(raw)
                run.bold = bold
                run.italic = italic
                _set_cn_font(run)
            elif child.get("children"):
                _render_inline_formatted(child["children"], para, bold=bold, italic=italic)


def _render_list(node: dict, doc: DocxDocument, stats: dict, indent_level: int = 0) -> None:
    """渲染列表节点"""
    attrs = node.get("attrs", {})
    ordered = attrs.get("ordered", False)
    items = node.get("children", [])

    ordered_counter = 0

    for i, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        children = item.get("children", [])

        # 将列表项的子节点分为：段落/文本类 和 嵌套列表
        text_children = []
        nested_lists = []
        for child in children:
            if not isinstance(child, dict):
                continue
            ct = child.get("type", "")
            if ct == "list":
                nested_lists.append(child)
            elif ct in ("paragraph", "block_text"):
                text_children.append(child)
            elif ct == "blank_line":
                continue
            else:
                text_children.append(child)

        # 合并所有文本子节点到一个列表段落（避免每个子段落生成独立bullet）
        if text_children:
            if ordered:
                # 有序列表：手动编号，避免Word跨列表续编号
                ordered_counter += 1
                para = doc.add_paragraph()
                base_indent = Inches(0.5 * indent_level)
                para.paragraph_format.left_indent = Inches(0.38) + base_indent
                para.paragraph_format.first_line_indent = Inches(-0.38)
                num_run = para.add_run(f"{ordered_counter}. ")
                _set_cn_font(num_run)
            else:
                para = doc.add_paragraph(style="List Bullet")
                if indent_level > 0:
                    para.paragraph_format.left_indent = Inches(0.5 * indent_level)

            for tc in text_children:
                tc_type = tc.get("type", "")
                if tc_type in ("paragraph", "block_text"):
                    inline_children = tc.get("children", [])
                    if inline_children:
                        _render_inline_to_para(inline_children, para)
                else:
                    rendered_text = _extract_plain_text([tc])
                    if rendered_text.strip():
                        run = para.add_run(rendered_text)
                        _set_cn_font(run)
            stats["paragraphs"] += 1

        # 渲染嵌套列表
        for nl in nested_lists:
            _render_list(nl, doc, stats, indent_level + 1)


def _render_table(node: dict, doc: DocxDocument, stats: dict) -> None:
    """渲染表格节点（适配mistune v3 AST结构）"""
    rows_data = []

    children = node.get("children", [])
    for child in children:
        if not isinstance(child, dict):
            continue
        child_type = child.get("type", "")

        if child_type == "table_head":
            # table_head直接包含table_cell（不经过table_row包裹）
            head_cells = []
            for cell_node in child.get("children", []):
                if isinstance(cell_node, dict) and cell_node.get("type") == "table_cell":
                    head_cells.append(_extract_plain_text(cell_node.get("children", [])))
            if head_cells:
                rows_data.append(head_cells)

        elif child_type == "table_body":
            # table_body > table_row > table_cell
            for row_node in child.get("children", []):
                if isinstance(row_node, dict) and row_node.get("type") == "table_row":
                    cells = []
                    for cell_node in row_node.get("children", []):
                        if isinstance(cell_node, dict) and cell_node.get("type") == "table_cell":
                            cells.append(_extract_plain_text(cell_node.get("children", [])))
                    if cells:
                        rows_data.append(cells)

    if not rows_data:
        return

    # 确定列数
    col_count = max(len(row) for row in rows_data)

    table = doc.add_table(rows=len(rows_data), cols=col_count)
    table.style = "Table Grid"

    for row_idx, row_cells in enumerate(rows_data):
        for col_idx, cell_text in enumerate(row_cells):
            if col_idx >= col_count:
                break
            cell = table.cell(row_idx, col_idx)
            cell.text = cell_text
            # 设置字体
            for para in cell.paragraphs:
                for run in para.runs:
                    run.font.size = Pt(10)
                    _set_cn_font(run)

        # 表头加粗（白色背景，不添加底纹）
        if row_idx == 0:
            for col_idx in range(min(len(row_cells), col_count)):
                cell = table.cell(0, col_idx)
                for para in cell.paragraphs:
                    for run in para.runs:
                        run.bold = True

    stats["tables"] += 1


def _extract_plain_text(children: list) -> str:
    """从AST子节点中提取纯文本"""
    texts = []
    for child in children:
        if isinstance(child, dict):
            if "raw" in child:
                texts.append(child["raw"])
            elif "text" in child:
                texts.append(child["text"])
            if "children" in child:
                texts.append(_extract_plain_text(child["children"]))
    return "".join(texts)


def _set_cn_font(run) -> None:
    """为Run设置中文字体"""
    run.font.name = "Calibri"
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = parse_xml(f'<w:rFonts {nsdecls("w")}/>')
        rPr.append(rFonts)
    rFonts.set(qn("w:eastAsia"), "微软雅黑")


def _set_element_cn_font(element) -> None:
    """为样式Element设置中文字体"""
    rPr = element.find(qn("w:rPr"))
    if rPr is None:
        rPr = parse_xml(f'<w:rPr {nsdecls("w")}/>')
        element.append(rPr)
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = parse_xml(f'<w:rFonts {nsdecls("w")}/>')
        rPr.append(rFonts)
    rFonts.set(qn("w:eastAsia"), "微软雅黑")


def _add_hyperlink(paragraph, url: str, text: str) -> None:
    """在段落中添加超链接"""
    part = paragraph.part
    r_id = part.relate_to(url, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", is_external=True)

    hyperlink = parse_xml(
        f'<w:hyperlink {nsdecls("w")} r:id="{r_id}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        f'  <w:r>'
        f'    <w:rPr>'
        f'      <w:rStyle w:val="Hyperlink"/>'
        f'      <w:color w:val="0563C1"/>'
        f'      <w:u w:val="single"/>'
        f'    </w:rPr>'
        f'    <w:t>{text}</w:t>'
        f'  </w:r>'
        f'</w:hyperlink>'
    )
    paragraph._element.append(hyperlink)

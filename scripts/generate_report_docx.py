from __future__ import annotations

import argparse
import re
import shutil
from zipfile import ZIP_DEFLATED, ZipFile
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
MD_PATH = ROOT / "docs" / "智票Agent人工智能应用项目实训报告.md"
DEFAULT_OUT_PATH = ROOT / "docs" / "智票Agent人工智能应用项目实训报告.docx"
ASSET_DIR = ROOT / "docs" / "assets" / "report"

MERMAID_IMAGES = [
    ASSET_DIR / "report_mermaid_01_flow.png",
    ASSET_DIR / "report_mermaid_02_architecture.png",
    ASSET_DIR / "report_mermaid_03_agent_loop.png",
    ASSET_DIR / "report_mermaid_04_data_model.png",
]

DOCX_IMAGE_OVERRIDES = {
    "assets/report/report_01_dashboard.png": ASSET_DIR / "report_docx_01_dashboard.png",
    "assets/report/report_02_agent_workspace_pending.png": ASSET_DIR / "report_docx_02_agent_workspace_top.png",
    "assets/report/report_03_expense_form.png": ASSET_DIR / "report_docx_03_expense_form.png",
    "assets/report/report_04_submission_trace.png": ASSET_DIR / "report_docx_04_submission_trace_log.png",
    "assets/report/report_05_playwright_submitted_form.png": ASSET_DIR / "report_docx_05_playwright_submitted_form.png",
    "assets/report/report_06_test_results.png": ASSET_DIR / "report_docx_06_test_results.png",
    "assets/report/report_07_scenario_coverage.png": ASSET_DIR / "report_docx_07_scenario_coverage.png",
}

BODY_FONT = "宋体"
HEADING_FONT = "黑体"
CODE_FONT = "Consolas"
BLACK = RGBColor(0, 0, 0)
GRAY = RGBColor(89, 89, 89)
LIGHT_GRAY = "F2F2F2"
BORDER_GRAY = "BFBFBF"
BLUE_THEME_TOKENS = {
    "4F81BD": "595959",
    "365F91": "BFBFBF",
    "D3DFEE": "E5E5E5",
    "A7BFDE": "D9D9D9",
    "D9EAF7": "F2F2F2",
    "5B9BD5": "808080",
    "0070C0": "595959",
}


def set_east_asia_font(run, font_name: str) -> None:
    run.font.name = font_name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), font_name)


def style_run(run, font_name: str = BODY_FONT, size: float = 12, bold: bool = False,
              italic: bool = False, color: RGBColor = BLACK) -> None:
    set_east_asia_font(run, font_name)
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color


def set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)
    shd.set(qn("w:val"), "clear")


def set_cell_borders(cell, color: str = BORDER_GRAY) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.first_child_found_in("w:tcBorders")
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        tag = f"w:{edge}"
        element = borders.find(qn(tag))
        if element is None:
            element = OxmlElement(tag)
            borders.append(element)
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), "4")
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), color)


def set_paragraph_body(paragraph, first_line: bool = True) -> None:
    fmt = paragraph.paragraph_format
    fmt.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    fmt.space_before = Pt(0)
    fmt.space_after = Pt(6)
    if first_line:
        fmt.first_line_indent = Pt(24)


def add_page_number(paragraph) -> None:
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run("第 ")
    style_run(run, BODY_FONT, 9, color=GRAY)

    begin_run = paragraph.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    begin_run._r.append(fld_begin)

    instr_run = paragraph.add_run()
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = "PAGE"
    instr_run._r.append(instr)

    end_run = paragraph.add_run()
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    end_run._r.append(fld_end)

    run = paragraph.add_run(" 页")
    style_run(run, BODY_FONT, 9, color=GRAY)


def add_visual_title(doc: Document, text: str, size: float = 16, page_break_before: bool = False) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.page_break_before = page_break_before
    p.paragraph_format.space_before = Pt(12)
    p.paragraph_format.space_after = Pt(16)
    p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
    run = p.add_run(text)
    style_run(run, HEADING_FONT, size, bold=True)


def add_auto_toc(doc: Document) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.first_line_indent = Pt(0)
    p.paragraph_format.space_after = Pt(12)
    p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE

    begin_run = p.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    begin.set(qn("w:dirty"), "true")
    begin_run._r.append(begin)

    instr_run = p.add_run()
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = 'TOC \\o "1-3" \\h \\z \\u'
    instr_run._r.append(instr)

    sep_run = p.add_run()
    sep = OxmlElement("w:fldChar")
    sep.set(qn("w:fldCharType"), "separate")
    sep_run._r.append(sep)

    placeholder = p.add_run("目录将在打开文档时自动生成；如未显示，请在 Word 中右键选择“更新域”。")
    style_run(placeholder, BODY_FONT, 12, color=GRAY)

    end_run = p.add_run()
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    end_run._r.append(end)

    breaker = doc.add_paragraph()
    breaker.paragraph_format.page_break_before = True


def configure_document(doc: Document) -> None:
    section = doc.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.6)
    section.bottom_margin = Cm(2.4)
    section.left_margin = Cm(3.0)
    section.right_margin = Cm(2.6)

    normal = doc.styles["Normal"]
    normal.font.name = BODY_FONT
    normal.font.size = Pt(12)
    normal.font.color.rgb = BLACK
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)
    normal.paragraph_format.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    normal.paragraph_format.space_after = Pt(6)

    heading_specs = {
        "Heading 1": (HEADING_FONT, 18),
        "Heading 2": (HEADING_FONT, 16),
        "Heading 3": (HEADING_FONT, 14),
        "Heading 4": (HEADING_FONT, 12.5),
    }
    for style_name, (font, size) in heading_specs.items():
        style = doc.styles[style_name]
        style.font.name = font
        style._element.rPr.rFonts.set(qn("w:eastAsia"), font)
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = BLACK
        style.paragraph_format.space_before = Pt(12)
        style.paragraph_format.space_after = Pt(8)
        style.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE

    footer = section.footer.paragraphs[0]
    add_page_number(footer)


def strip_inline(text: str) -> str:
    text = text.replace("**", "")
    text = text.replace("`", "")
    return text


def add_inline_runs(paragraph, text: str, base_size: float = 12, indent: bool = True) -> None:
    set_paragraph_body(paragraph, first_line=indent)
    parts = re.split(r"(`[^`]+`|\\*\\*[^*]+\\*\\*)", text)
    for part in parts:
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            run = paragraph.add_run(part[2:-2])
            style_run(run, BODY_FONT, base_size, bold=True)
        elif part.startswith("`") and part.endswith("`"):
            run = paragraph.add_run(part[1:-1])
            style_run(run, CODE_FONT, max(base_size - 1, 9), color=RGBColor(80, 80, 80))
        else:
            run = paragraph.add_run(part)
            style_run(run, BODY_FONT, base_size)


def add_caption(doc: Document, text: str) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(10)
    run = p.add_run(strip_inline(text.strip("_")))
    style_run(run, BODY_FONT, 10.5, italic=True, color=GRAY)


def fit_image(path: Path, max_width_in: float = 5.75, max_height_in: float = 6.25) -> tuple[float, float]:
    from PIL import Image

    with Image.open(path) as im:
        width, height = im.size
    aspect = width / height
    display_width = max_width_in
    display_height = display_width / aspect
    if display_height > max_height_in:
        display_height = max_height_in
        display_width = display_height * aspect
    return display_width, display_height


def add_image(doc: Document, image_path: Path) -> None:
    width, height = fit_image(image_path)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run()
    run.add_picture(str(image_path), width=Inches(width), height=Inches(height))


def add_code_block(doc: Document, code_lines: list[str]) -> None:
    for line in code_lines:
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Pt(18)
        p.paragraph_format.first_line_indent = Pt(0)
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
        p_pr = p._p.get_or_add_pPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:fill"), "F7F7F7")
        p_pr.append(shd)
        run = p.add_run(line if line else " ")
        style_run(run, CODE_FONT, 8.5, color=RGBColor(40, 40, 40))
    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_after = Pt(6)


def parse_table(lines: list[str]) -> list[list[str]]:
    rows: list[list[str]] = []
    for line in lines:
        clean = line.strip().strip("|")
        rows.append([strip_inline(cell.strip()) for cell in clean.split("|")])
    return rows


def add_markdown_table(doc: Document, table_lines: list[str]) -> None:
    rows = parse_table([table_lines[0], *table_lines[2:]])
    if not rows:
        return
    col_count = max(len(row) for row in rows)
    table = doc.add_table(rows=len(rows), cols=col_count)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    table.autofit = True

    for r_idx, row in enumerate(rows):
        for c_idx in range(col_count):
            cell = table.cell(r_idx, c_idx)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            set_cell_borders(cell)
            if r_idx == 0:
                set_cell_shading(cell, LIGHT_GRAY)
            text = row[c_idx] if c_idx < len(row) else ""
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if r_idx == 0 else WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
            run = p.add_run(text)
            style_run(run, BODY_FONT, 10.5, bold=(r_idx == 0))
    doc.add_paragraph()


def image_path_from_markdown(raw_path: str) -> Path:
    override = DOCX_IMAGE_OVERRIDES.get(raw_path)
    if override is not None and override.exists():
        return override
    return (ROOT / "docs" / raw_path).resolve()


def generate(out_path: Path = DEFAULT_OUT_PATH) -> None:
    text = MD_PATH.read_text(encoding="utf-8")
    lines = text.splitlines()
    doc = Document()
    configure_document(doc)

    mermaid_idx = 0
    i = 0
    in_code = False
    code_lang = ""
    code_lines: list[str] = []

    while i < len(lines):
        line = lines[i]

        if line.startswith("```"):
            if not in_code:
                in_code = True
                code_lang = line.strip("`").strip()
                code_lines = []
            else:
                if code_lang == "mermaid":
                    if mermaid_idx < len(MERMAID_IMAGES):
                        add_image(doc, MERMAID_IMAGES[mermaid_idx])
                        mermaid_idx += 1
                else:
                    add_code_block(doc, code_lines)
                in_code = False
                code_lang = ""
                code_lines = []
            i += 1
            continue

        if in_code:
            code_lines.append(line)
            i += 1
            continue

        if not line.strip():
            i += 1
            continue

        if line.strip() == "---":
            i += 1
            continue

        img = re.match(r"!\[(.*?)\]\((.*?)\)", line.strip())
        if img:
            add_image(doc, image_path_from_markdown(img.group(2)))
            if i + 1 < len(lines) and lines[i + 1].strip().startswith("_"):
                add_caption(doc, lines[i + 1].strip())
                i += 2
            else:
                i += 1
            continue

        if line.strip().startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$", lines[i + 1]):
            table_lines = [line, lines[i + 1]]
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                table_lines.append(lines[i])
                i += 1
            add_markdown_table(doc, table_lines)
            continue

        if line.startswith("# "):
            add_visual_title(doc, strip_inline(line[2:].strip()), size=22)
            i += 1
            continue

        if line.startswith("## "):
            title = strip_inline(line[3:].strip())
            if title == "摘要":
                add_visual_title(doc, title, size=16)
                i += 1
                continue
            if title == "目录":
                add_visual_title(doc, title, size=16, page_break_before=True)
                add_auto_toc(doc)
                i += 1
                while i < len(lines) and lines[i].strip() != "---":
                    i += 1
                continue
            p = doc.add_paragraph(style="Heading 1")
            p.paragraph_format.page_break_before = True
            run = p.add_run(title)
            style_run(run, HEADING_FONT, 16, bold=True)
            i += 1
            continue

        if line.startswith("### "):
            p = doc.add_paragraph(style="Heading 2")
            run = p.add_run(strip_inline(line[4:].strip()))
            style_run(run, HEADING_FONT, 14, bold=True)
            i += 1
            continue

        if line.startswith("#### "):
            p = doc.add_paragraph(style="Heading 3")
            run = p.add_run(strip_inline(line[5:].strip()))
            style_run(run, HEADING_FONT, 12.5, bold=True)
            i += 1
            continue

        if line.strip().startswith("_") and line.strip().endswith("_"):
            add_caption(doc, line.strip())
            i += 1
            continue

        bullet = re.match(r"^\s*-\s+(.*)", line)
        if bullet:
            p = doc.add_paragraph(style="List Bullet")
            p.paragraph_format.space_after = Pt(3)
            add_inline_runs(p, bullet.group(1), base_size=12, indent=False)
            i += 1
            continue

        numbered = re.match(r"^\s*\d+\.\s+(.*)", line)
        if numbered:
            p = doc.add_paragraph(style="List Number")
            p.paragraph_format.space_after = Pt(3)
            add_inline_runs(p, numbered.group(1), base_size=12, indent=False)
            i += 1
            continue

        # Cover metadata lines are centered in Chinese report style.
        if line.startswith("_设计题目") or line.startswith("_学生姓名") or line.startswith("_完成日期"):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(8)
            run = p.add_run(strip_inline(line.strip("_ ")))
            style_run(run, BODY_FONT, 12)
            i += 1
            continue

        p = doc.add_paragraph()
        add_inline_runs(p, line.strip(), base_size=12, indent=True)
        i += 1

    doc.save(out_path)
    neutralize_default_blue_theme(out_path)


def neutralize_default_blue_theme(path: Path) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with ZipFile(path, "r") as zin:
        files = {name: zin.read(name) for name in zin.namelist()}

    for name, data in list(files.items()):
        if not (name.endswith(".xml") or name.endswith(".rels")):
            continue
        text = data.decode("utf-8", "ignore")
        original = text
        for old, new in BLUE_THEME_TOKENS.items():
            text = text.replace(old, new)
        if text != original:
            files[name] = text.encode("utf-8")

    settings_name = "word/settings.xml"
    if settings_name in files:
        settings = files[settings_name].decode("utf-8", "ignore")
        if "<w:updateFields" not in settings:
            settings = settings.replace("</w:settings>", '<w:updateFields w:val="true"/></w:settings>')
        files[settings_name] = settings.encode("utf-8")

    with ZipFile(tmp, "w", ZIP_DEFLATED) as zout:
        for name, data in files.items():
            zout.writestr(name, data)
    shutil.move(str(tmp), str(path))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate the Word version of the Zhipiao Agent report.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT_PATH)
    args = parser.parse_args()
    generate(args.out)

"""Structured renderers for complete vendor-assurance reports.

The report is rendered from the same section model for every download format.
Document output is deliberately print-oriented: 12-point text, 1.5 line
spacing, 1.5-inch left and right margins, full-width tables, and a landscape
section for wide control-level tables.
"""

from dataclasses import dataclass, field
from html import escape
from io import BytesIO
import csv
import json
from typing import Iterable, Sequence

from app.ui_helpers import PROJECT_TITLE, label


BODY_SIZE = 12
LINE_SPACING = 1.5
LEFT_RIGHT_MARGIN_IN = 1.5
TOP_BOTTOM_MARGIN_IN = 1.0

NARRATIVE_FIELDS = {
    "question", "question_text", "vendor_claim", "verified_answer", "description",
    "action", "action_text", "calculation_reason", "justification", "conditions",
    "notes", "note", "explanation", "purpose", "material", "service_description",
    "reviewer_note", "rejection_reason", "trigger",
}
CENTRED_FIELDS = {
    "count", "total", "answered", "verified", "rows", "source_rows", "working_rows",
    "vendor_count", "completion", "completion_percentage", "loaded",
    "risk_value", "score", "total_points", "percentage", "version", "version_no",
    "date", "review_date", "received_date", "expiry_date", "deadline", "due_date",
    "assessment_date", "condition_deadline", "next_due_date", "status", "severity",
    "rating", "risk_rating", "current_rating", "previous_rating", "overdue",
}


@dataclass
class ReportSection:
    """One titled, tabular section shared by all report renderers."""

    title: str
    records: list[dict] = field(default_factory=list)
    columns: tuple[str, ...] = ()
    description: str = ""

    def __iter__(self):
        """Retain compatibility with the historical ``(title, rows, columns)`` API."""
        yield self.title
        yield self.records
        yield self.columns or None


def normalise_sections(sections: Iterable[ReportSection | Sequence]) -> list[ReportSection]:
    result = []
    for item in sections:
        if isinstance(item, ReportSection):
            result.append(item)
            continue
        title, records, columns = item[:3]
        description = item[3] if len(item) > 3 else ""
        result.append(ReportSection(str(title), list(records or []), tuple(columns or ()), description))
    return result


def _value(value):
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return ", ".join(_value(item) for item in value)
    if isinstance(value, dict):
        return "; ".join(f"{label(key)}: {_value(item)}" for key, item in value.items())
    return str(value)


def _fields(section: ReportSection) -> list[str]:
    if section.columns:
        return list(section.columns)
    return list(dict.fromkeys(key for record in section.records for key in record)) or ["value"]


def _alignment(field_name: str) -> str:
    field = field_name.casefold()
    if field in NARRATIVE_FIELDS or any(token in field for token in ("description", "question", "reason", "justification", "condition")):
        return "justify"
    if field in CENTRED_FIELDS or any(field.endswith(token) for token in ("_date", "_count", "_score", "_rating", "_status", "_severity", "_percentage")):
        return "center"
    return "left"


def _is_wide(section: ReportSection) -> bool:
    fields = _fields(section)
    return len(fields) >= 5 or section.title.casefold() in {
        "question results", "evidence details", "findings and corrective actions",
        "linked services", "material changes and review triggers",
    }


def _column_weights(fields: Sequence[str]) -> list[float]:
    weights = []
    for field_name in fields:
        field = field_name.casefold()
        if field in {"question", "question_text", "calculation_reason", "description", "action", "action_text", "service_description", "justification", "conditions"}:
            weights.append(3.3)
        elif field in {"vendor_claim", "verified_answer", "reviewer_note", "rejection_reason", "material", "explanation"}:
            weights.append(2.3)
        elif field in {"field", "report_item", "measure", "category", "vendor", "vendor_name", "service_name", "purpose"}:
            weights.append(1.45)
        else:
            weights.append(1.0)
    return weights


def _report_rows(section: ReportSection):
    fields = _fields(section)
    rows = [fields]
    rows.extend([[ _value(record.get(field_name, "")) for field_name in fields] for record in section.records])
    if not section.records:
        rows.append(["No records." if index == 0 else "" for index in range(len(fields))])
    return fields, rows


def report_csv(sections) -> str:
    """Return a complete, tabular CSV with one row per section field."""
    rows = []
    for section in normalise_sections(sections):
        for record in section.records or [{}]:
            for field_name in _fields(section):
                if field_name in record:
                    rows.append({"section": section.title, "field": label(field_name), "value": _value(record[field_name])})
    from io import StringIO
    buffer = StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=("section", "field", "value"), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def report_markdown(title: str, sections) -> str:
    lines = [f"# {title}", "", f"**Project:** {PROJECT_TITLE}", ""]
    for section in normalise_sections(sections):
        fields, rows = _report_rows(section)
        lines.extend([f"## {section.title}", ""])
        if section.description:
            lines.extend([section.description, ""])
        lines.append("| " + " | ".join(label(field_name) for field_name in fields) + " |")
        lines.append("| " + " | ".join("---" for _ in fields) + " |")
        for row in rows[1:]:
            lines.append("| " + " | ".join(value.replace("|", "\\|").replace("\n", "<br>") for value in row) + " |")
        lines.append("")
    return "\n".join(lines)


def _pdf_paragraph(text, style, alignment):
    from reportlab.platypus import Paragraph

    style = style.clone(f"{style.name}-{alignment}")
    from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
    style.alignment = {"center": TA_CENTER, "justify": TA_JUSTIFY, "left": TA_LEFT}[alignment]
    safe = escape(_value(text)).replace("\n", "<br/>")
    return Paragraph(safe or "&nbsp;", style)


def _pdf_widths(fields, available_width):
    weights = _column_weights(fields)
    total = sum(weights) or 1
    return [available_width * weight / total for weight in weights]


def report_pdf(title: str, sections) -> bytes:
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import inch
        from reportlab.platypus import BaseDocTemplate, Frame, NextPageTemplate, PageBreak, PageTemplate, Paragraph, Spacer, Table, TableStyle
    except ImportError as exc:
        raise RuntimeError("PDF export requires the reportlab dependency.") from exc

    sections = normalise_sections(sections)
    buffer = BytesIO()
    portrait = A4
    wide = landscape(A4)
    left_right = LEFT_RIGHT_MARGIN_IN * inch
    top_bottom = TOP_BOTTOM_MARGIN_IN * inch

    class NumberedCanvas(__import__("reportlab.pdfgen.canvas", fromlist=["Canvas"]).Canvas):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self._saved_page_states = []

        def showPage(self):
            self._saved_page_states.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            page_count = len(self._saved_page_states)
            for state in self._saved_page_states:
                self.__dict__.update(state)
                self.draw_page_number(page_count)
                super().showPage()
            super().save()

        def draw_page_number(self, page_count):
            self.saveState()
            self.setFont("Helvetica", 10)
            self.setFillColor(colors.HexColor("#475569"))
            self.drawCentredString(self._pagesize[0] / 2, .45 * inch, f"Page {self._pageNumber} of {page_count}")
            self.restoreState()

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("ReportTitle", parent=styles["Title"], fontName="Helvetica-Bold",
                                 fontSize=18, leading=27, alignment=TA_CENTER,
                                 textColor=colors.HexColor("#123B5D"), spaceAfter=18)
    report_style = ParagraphStyle("ReportHeading", parent=styles["Heading1"], fontName="Helvetica-Bold",
                                  fontSize=16, leading=24, alignment=TA_LEFT,
                                  textColor=colors.HexColor("#123B5D"), spaceBefore=6, spaceAfter=12)
    section_style = ParagraphStyle("SectionHeading", parent=styles["Heading2"], fontName="Helvetica-Bold",
                                   fontSize=14, leading=21, alignment=TA_LEFT,
                                   textColor=colors.HexColor("#17324D"), spaceBefore=12, spaceAfter=6,
                                   keepWithNext=True)
    body_style = ParagraphStyle("Body", parent=styles["BodyText"], fontName="Helvetica",
                                fontSize=BODY_SIZE, leading=BODY_SIZE * LINE_SPACING,
                                alignment=TA_JUSTIFY, spaceAfter=6)
    header_style = ParagraphStyle("TableHeader", parent=body_style, fontName="Helvetica-Bold",
                                  alignment=TA_CENTER, textColor=colors.HexColor("#FFFFFF"), leading=18)
    cell_style = ParagraphStyle("TableCell", parent=body_style, leading=BODY_SIZE * LINE_SPACING,
                                spaceAfter=0)

    frames = {
        "Portrait": Frame(left_right, top_bottom, portrait[0] - 2 * left_right,
                           portrait[1] - 2 * top_bottom, id="portrait"),
        "Landscape": Frame(left_right, top_bottom, wide[0] - 2 * left_right,
                           wide[1] - 2 * top_bottom, id="landscape"),
    }
    document = BaseDocTemplate(buffer, title=title, leftMargin=left_right, rightMargin=left_right,
                               topMargin=top_bottom, bottomMargin=top_bottom,
                               pagesize=portrait, pageTemplates=[
                                   PageTemplate(id="Portrait", frames=frames["Portrait"], pagesize=portrait),
                                   PageTemplate(id="Landscape", frames=frames["Landscape"], pagesize=wide),
                               ])
    story = [Paragraph(escape(PROJECT_TITLE), title_style), Paragraph(escape(title), report_style)]
    current_template = "Portrait"
    for index, section in enumerate(sections):
        target = "Landscape" if _is_wide(section) else "Portrait"
        if target != current_template:
            story.extend([NextPageTemplate(target), PageBreak()])
            current_template = target
        story.append(Paragraph(escape(section.title), section_style))
        if section.description:
            story.append(Paragraph(escape(section.description), body_style))
        fields, rows = _report_rows(section)
        available = (wide[0] if target == "Landscape" else portrait[0]) - 2 * left_right
        data = []
        for row_index, row in enumerate(rows):
            if row_index == 0:
                data.append([_pdf_paragraph(label(value), header_style, "center") for value in row])
            else:
                data.append([_pdf_paragraph(value, cell_style, _alignment(field_name))
                             for field_name, value in zip(fields, row)])
        table = Table(data, colWidths=_pdf_widths(fields, available), repeatRows=1,
                      hAlign="LEFT", splitByRow=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#123B5D")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), .5, colors.HexColor("#94A3B8")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F9")]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 7), ("RIGHTPADDING", (0, 0), (-1, -1), 7),
            ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.extend([table, Spacer(1, 10)])
    document.build(story, canvasmaker=NumberedCanvas)
    return buffer.getvalue()


def _set_cell_shading(cell, fill):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    properties = cell._tc.get_or_add_tcPr()
    shading = properties.find(qn("w:shd"))
    if shading is None:
        shading = OxmlElement("w:shd")
        properties.append(shading)
    shading.set(qn("w:fill"), fill)


def _set_cell_borders(cell, colour="94A3B8", size="6"):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    properties = cell._tc.get_or_add_tcPr()
    borders = properties.first_child_found_in("w:tcBorders")
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        properties.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        tag = "w:" + edge
        element = borders.find(qn(tag))
        if element is None:
            element = OxmlElement(tag)
            borders.append(element)
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), size)
        element.set(qn("w:color"), colour)


def _repeat_header(row):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    properties = row._tr.get_or_add_trPr()
    header = OxmlElement("w:tblHeader")
    header.set(qn("w:val"), "true")
    properties.append(header)


def _set_page_number(paragraph):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    run = paragraph.add_run("Page ")
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    run._r.addnext(field)
    paragraph.add_run(" of ")
    field2 = OxmlElement("w:fldSimple")
    field2.set(qn("w:instr"), "NUMPAGES")
    run._r.addnext(field2)


def _configure_docx_section(section, landscape_mode=False):
    from docx.enum.section import WD_ORIENT
    from docx.shared import Inches
    section.left_margin = Inches(LEFT_RIGHT_MARGIN_IN)
    section.right_margin = Inches(LEFT_RIGHT_MARGIN_IN)
    section.top_margin = Inches(TOP_BOTTOM_MARGIN_IN)
    section.bottom_margin = Inches(TOP_BOTTOM_MARGIN_IN)
    if landscape_mode:
        section.orientation = WD_ORIENT.LANDSCAPE
        section.page_width, section.page_height = section.page_height, section.page_width
    else:
        section.orientation = WD_ORIENT.PORTRAIT


def _docx_widths(fields, total_width):
    weights = _column_weights(fields)
    total = sum(weights) or 1
    return [int(total_width * weight / total) for weight in weights]


def report_docx(title: str, sections) -> bytes:
    try:
        from docx import Document
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Pt
    except ImportError as exc:
        raise RuntimeError("Word export requires the python-docx dependency.") from exc

    document = Document()
    _configure_docx_section(document.sections[0], False)
    normal = document.styles["Normal"]
    normal.font.name = "Arial"
    normal.font.size = Pt(BODY_SIZE)
    normal.paragraph_format.line_spacing = LINE_SPACING
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    for style_name, size in (("Title", 18), ("Heading 1", 16), ("Heading 2", 14)):
        style = document.styles[style_name]
        style.font.name = "Arial"
        style.font.size = Pt(size)
        style.font.bold = True
        style.paragraph_format.line_spacing = LINE_SPACING
        style.paragraph_format.space_before = Pt(10)
        style.paragraph_format.space_after = Pt(6)

    title_paragraph = document.add_paragraph(style="Title")
    title_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_paragraph.add_run(PROJECT_TITLE)
    document.add_heading(title, level=1)
    current_wide = False
    sections = normalise_sections(sections)
    for section_index, section in enumerate(sections):
        wide = _is_wide(section)
        if wide != current_wide and section_index:
            new_section = document.add_section()
            _configure_docx_section(new_section, wide)
            current_wide = wide
        heading = document.add_heading(section.title, level=2)
        heading.paragraph_format.keep_with_next = True
        if section.description:
            paragraph = document.add_paragraph(section.description)
            paragraph.paragraph_format.line_spacing = LINE_SPACING
            paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        fields, rows = _report_rows(section)
        table = document.add_table(rows=1, cols=len(fields))
        table.autofit = False
        table.allow_autofit = False
        table.style = "Table Grid"
        section_obj = document.sections[-1]
        total_width = section_obj.page_width - section_obj.left_margin - section_obj.right_margin
        widths = _docx_widths(fields, total_width)
        header = table.rows[0]
        _repeat_header(header)
        for cell, field_name, width in zip(header.cells, fields, widths):
            cell.width = width
            cell.text = label(field_name)
            _set_cell_shading(cell, "123B5D")
            _set_cell_borders(cell)
            for paragraph in cell.paragraphs:
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                paragraph.paragraph_format.line_spacing = LINE_SPACING
                for run in paragraph.runs:
                    run.font.name = "Arial"
                    run.font.size = Pt(BODY_SIZE)
                    run.font.bold = True
                    run.font.color.rgb = __import__("docx.shared", fromlist=["RGBColor"]).RGBColor(255, 255, 255)
        for row_index, row in enumerate(rows[1:], start=1):
            cells = table.add_row().cells
            for cell, field_name, value, width in zip(cells, fields, row, widths):
                cell.width = width
                cell.text = _value(value)
                _set_cell_borders(cell)
                if row_index % 2 == 0:
                    _set_cell_shading(cell, "F1F5F9")
                for paragraph in cell.paragraphs:
                    paragraph.alignment = {"center": WD_ALIGN_PARAGRAPH.CENTER,
                                           "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
                                           "left": WD_ALIGN_PARAGRAPH.LEFT}[_alignment(field_name)]
                    paragraph.paragraph_format.line_spacing = LINE_SPACING
                    paragraph.paragraph_format.space_after = Pt(0)
                    for run in paragraph.runs:
                        run.font.name = "Arial"
                        run.font.size = Pt(BODY_SIZE)
        document.add_paragraph().paragraph_format.space_after = Pt(4)

    for section in document.sections:
        footer = section.footer.paragraphs[0]
        footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
        footer.paragraph_format.line_spacing = LINE_SPACING
        _set_page_number(footer)
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def report_xlsx(title: str, sections) -> bytes:
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        from openpyxl.utils import get_column_letter
        from openpyxl.worksheet.page import PageMargins
    except ImportError as exc:
        raise RuntimeError("Spreadsheet export requires the openpyxl dependency.") from exc

    workbook = Workbook()
    workbook.remove(workbook.active)
    used = set()
    sheet_names = {
        "Report metadata": "Metadata", "Vendor profile": "Vendor Profile",
        "Risk and assessment summary": "Risk Summary", "Evidence summary": "Evidence Summary",
        "Findings and corrective actions": "Findings and Actions", "Decision record": "Decision",
        "Reassessment information": "Reassessment", "Domain completeness": "Completeness",
        "Question results": "Question Results", "Linked services": "Linked Services",
        "Source files": "Source Files",
    }
    thin = Side(style="thin", color="94A3B8")
    for section in normalise_sections(sections):
        base = sheet_names.get(section.title, "".join(char for char in section.title if char.isalnum() or char in " _-").strip() or "Report")
        name = base[:31]
        suffix = 2
        while name in used:
            name = f"{base[:27]} {suffix}"
            suffix += 1
        used.add(name)
        sheet = workbook.create_sheet(name)
        fields, rows = _report_rows(section)
        sheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(fields))
        title_cell = sheet.cell(1, 1, section.title)
        title_cell.font = Font(name="Arial", size=14, bold=True, color="FFFFFF")
        title_cell.fill = PatternFill("solid", fgColor="123B5D")
        title_cell.alignment = Alignment(horizontal="left", vertical="center")
        sheet.row_dimensions[1].height = 25
        if section.description:
            sheet.merge_cells(start_row=2, start_column=1, end_row=2, end_column=len(fields))
            subtitle = sheet.cell(2, 1, section.description)
            subtitle.font = Font(name="Arial", size=BODY_SIZE, italic=True, color="475569")
            subtitle.alignment = Alignment(horizontal="justify", vertical="top", wrap_text=True)
            sheet.row_dimensions[2].height = 38
        header_row = 4 if section.description else 3
        for column_index, field_name in enumerate(fields, 1):
            cell = sheet.cell(header_row, column_index, label(field_name))
            cell.font = Font(name="Arial", size=BODY_SIZE, bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="17324D")
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = Border(top=thin, left=thin, right=thin, bottom=thin)
        sheet.row_dimensions[header_row].height = 32
        for row_index, row in enumerate(rows[1:], header_row + 1):
            for column_index, (field_name, value) in enumerate(zip(fields, row), 1):
                cell = sheet.cell(row_index, column_index, value)
                cell.font = Font(name="Arial", size=BODY_SIZE, color="1F2937")
                cell.alignment = Alignment(horizontal=_alignment(field_name), vertical="top", wrap_text=True)
                if row_index % 2 == 0:
                    cell.fill = PatternFill("solid", fgColor="F1F5F9")
                cell.border = Border(top=thin, left=thin, right=thin, bottom=thin)
            sheet.row_dimensions[row_index].height = 36
        weights = _column_weights(fields)
        for index, weight in enumerate(weights, 1):
            sheet.column_dimensions[get_column_letter(index)].width = min(48, max(14, 12 * weight))
        sheet.freeze_panes = f"A{header_row + 1}"
        sheet.auto_filter.ref = f"A{header_row}:{get_column_letter(len(fields))}{max(header_row, sheet.max_row)}"
        sheet.sheet_view.showGridLines = False
        sheet.page_setup.fitToWidth = 1
        sheet.page_setup.fitToHeight = 0
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
        sheet.page_margins = PageMargins(left=LEFT_RIGHT_MARGIN_IN, right=LEFT_RIGHT_MARGIN_IN,
                                         top=TOP_BOTTOM_MARGIN_IN, bottom=TOP_BOTTOM_MARGIN_IN,
                                         header=.3, footer=.3)
        sheet.print_title_rows = f"{header_row}:{header_row}"
        sheet.page_setup.orientation = "landscape" if _is_wide(section) else "portrait"
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def report_html(title: str, sections) -> str:
    sections = normalise_sections(sections)
    blocks = []
    for section in sections:
        fields, rows = _report_rows(section)
        header = "".join(f'<th scope="col">{escape(label(field_name))}</th>' for field_name in fields)
        body = "".join(
            "<tr>" + "".join(f'<td class="{_alignment(field_name)}">{escape(_value(value)).replace(chr(10), "<br>")}</td>'
                              for field_name, value in zip(fields, row)) + "</tr>"
            for row in rows[1:]
        )
        description = f"<p class='section-description'>{escape(section.description)}</p>" if section.description else ""
        blocks.append(f'<section><h2>{escape(section.title)}</h2>{description}<table class="assurance-table" aria-label="{escape(section.title)}"><thead><tr>{header}</tr></thead><tbody>{body}</tbody></table></section>')
    return ("<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"<title>{escape(title)}</title><style>@page{{size:A4;margin:1.5in}}body{{font-family:Arial,sans-serif;font-size:12pt;line-height:1.5;color:#1F2937}}"
            "h1{font-size:18pt;color:#123B5D;text-align:center}h2{font-size:14pt;color:#17324D;margin-top:18pt}"
            "p{line-height:1.5;text-align:justify}section{break-inside:auto}table{width:100%;border-collapse:collapse;table-layout:fixed}"
            "th,td{border:1px solid #94A3B8;padding:7px;vertical-align:top;overflow-wrap:anywhere;line-height:1.5}"
            "th{background:#123B5D;color:#FFF;text-align:center;font-weight:700}tr:nth-child(even) td{background:#F1F5F9}"
            "td.justify{text-align:justify}td.center{text-align:center}td.left{text-align:left}.section-description{text-align:justify}"
            "@media print{thead{display:table-header-group}tr{break-inside:avoid}}</style></head><body>"
            f"<h1>{escape(PROJECT_TITLE)}</h1><h1>{escape(title)}</h1>{''.join(blocks)}</body></html>")


def render_formats(title: str, sections) -> dict[str, bytes | str]:
    sections = normalise_sections(sections)
    return {
        "csv": report_csv(sections),
        "md": report_markdown(title, sections),
        "html": report_html(title, sections),
        "pdf": report_pdf(title, sections),
        "docx": report_docx(title, sections),
        "xlsx": report_xlsx(title, sections),
    }



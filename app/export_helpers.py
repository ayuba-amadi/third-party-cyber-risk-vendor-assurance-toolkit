"""Serialize CSV records and reports without touching the source directory."""
from collections import Counter
import csv
from dataclasses import asdict
from datetime import datetime, timezone
from html import escape
from io import BytesIO, StringIO
import json
from zipfile import ZIP_DEFLATED, ZipFile

from app.ui_helpers import PROJECT_TITLE, TABLE_CSS, label, table_html
from app.report_renderers import ReportSection, render_formats
from src.config import APPLICATION_VERSION
from src.operational_reports import LIMITATION, markdown_fields

REPORT_TYPES = (
    "Individual vendor assessment", "Management summary", "Decision report",
    "Remediation report", "Reassessment comparison", "Concentration risk", "Data quality",
)


def json_text(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def _display_value(value):
    if value is None or value == "":
        return ""
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def report_csv(sections):
    """Flatten the shared human-readable report sections into a consistent CSV."""
    rows = []
    for section, records, columns in sections:
        for record in records or [{}]:
            keys = columns or tuple(record)
            for key in keys:
                if key in record:
                    rows.append(dict(section=section, field=label(key), value=_display_value(record[key])))
    return csv_text(rows, ("section", "field", "value"))


def report_markdown(title, sections):
    lines = [f"# {title}", ""]
    for heading, records, columns in sections:
        lines.extend([f"## {heading}", ""])
        for record in records or [{}]:
            if not record:
                lines.append("No records.")
            else:
                for key in columns or tuple(record):
                    if key in record:
                        lines.append(f"- **{label(key)}:** {_display_value(record[key]) or 'None'}")
            lines.append("")
    return "\n".join(lines)


def report_pdf(title, sections):
    try:
        from reportlab.lib import colors
        from reportlab.lib.enums import TA_CENTER
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import (PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table,
                                        TableStyle)
    except ImportError as exc:
        raise RuntimeError("PDF export requires the reportlab dependency.") from exc
    buffer = BytesIO()
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="ReportTitle", parent=styles["Title"], alignment=TA_CENTER, textColor=colors.HexColor("#123B5D")))
    styles.add(ParagraphStyle(name="Cell", parent=styles["BodyText"], fontSize=8.5, leading=10))
    doc = SimpleDocTemplate(buffer, pagesize=A4, rightMargin=14 * mm, leftMargin=14 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm, title=title)
    story = [Paragraph(escape(PROJECT_TITLE), styles["ReportTitle"]), Spacer(1, 5 * mm),
             Paragraph(escape(title), styles["Heading1"]), Spacer(1, 3 * mm)]
    for heading, records, columns in sections:
        story.append(Paragraph(escape(heading), styles["Heading2"]))
        if not records:
            story.append(Paragraph("No records.", styles["Cell"]))
            continue
        fields = list(columns or records[0])
        data = [[Paragraph(escape(label(field)), styles["Cell"]) for field in fields]]
        for record in records:
            data.append([Paragraph(escape(_display_value(record.get(field, "")) or ""), styles["Cell"]) for field in fields])
        available_width = A4[0] - 28 * mm
        preferred = [55 if field in {"description", "question_text", "calculation_reason", "justification", "conditions"}
                     else 30 if field in {"field", "value", "vendor", "service_name", "linked_vendors"}
                     else 22 for field in fields]
        scale = min(1, available_width / (sum(preferred) * mm))
        table = Table(data, colWidths=[width * mm * scale for width in preferred], repeatRows=1, hAlign="LEFT")
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E5E7EB")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#17324D")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("GRID", (0, 0), (-1, -1), .35, colors.HexColor("#CBD5E1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.extend([table, Spacer(1, 4 * mm)])
    def footer(canvas, document):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#64748B"))
        canvas.drawRightString(A4[0] - 14 * mm, 9 * mm, f"Page {document.page}")
        canvas.restoreState()
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()


def report_docx(title, sections):
    try:
        from docx import Document
        from docx.enum.text import WD_ALIGN_PARAGRAPH
    except ImportError as exc:
        raise RuntimeError("Word export requires the python-docx dependency.") from exc
    document = Document()
    heading = document.add_heading(PROJECT_TITLE, 0)
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    document.add_heading(title, level=1)
    for section, records, columns in sections:
        document.add_heading(section, level=2)
        if not records:
            document.add_paragraph("No records.")
            continue
        fields = list(columns or records[0])
        table = document.add_table(rows=1, cols=len(fields))
        table.style = "Table Grid"
        for cell, field in zip(table.rows[0].cells, fields):
            cell.text = label(field)
        for record in records:
            cells = table.add_row().cells
            for cell, field in zip(cells, fields):
                cell.text = _display_value(record.get(field, ""))
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def report_xlsx(title, sections):
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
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
    for section, records, columns in sections:
        base = sheet_names.get(section, "".join(char for char in section if char.isalnum() or char in " _-").strip() or "Report")
        name = base[:31]
        suffix = 2
        while name in used:
            name = f"{base[:27]} {suffix}"
            suffix += 1
        used.add(name)
        sheet = workbook.create_sheet(name)
        fields = list(columns or (records[0] if records else {"value": ""}))
        sheet.append([label(field) for field in fields])
        for record in records:
            sheet.append([_display_value(record.get(field, "")) for field in fields])
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="17324D")
            cell.fill = PatternFill("solid", fgColor="E5E7EB")
            cell.alignment = Alignment(horizontal="center", vertical="top", wrap_text=True)
        for row in sheet.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
        for index, column in enumerate(sheet.columns, 1):
            width = min(55, max(12, max(len(str(cell.value or "")) for cell in column) + 2))
            sheet.column_dimensions[get_column_letter(index)].width = width
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def csv_text(rows, fields=None):
    if fields is None:
        fields = list(dict.fromkeys(key for row in rows for key in row))
    buffer = StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({key: json_text(value).strip() if isinstance(value, (list, dict)) else value
                         for key, value in row.items()})
    return buffer.getvalue()


def table_csv(workspace, name, rows):
    return csv_text(rows, workspace.tables[name].headers)


def report_payload(workspace, kind, vendor_id="", assessment_id=""):
    metadata = dict(report=kind, report_date=workspace.report_date.isoformat(), fictional_data=True,
                    source_commit=workspace.commit, version=APPLICATION_VERSION,
                    source_files=[table.path.name for table in workspace.tables.values()],
                    limitations=LIMITATION, warnings=[asdict(issue) for issue in workspace.validation.issues])
    if kind == "Data quality":
        metadata["validation_summary"] = workspace.validation.summary
        metadata["calculation_reason"] = "The validator checks CSV fields, values, relationships and review history."
        rows = [dict(file=table.path.name, source_rows=len(workspace.source[name].rows),
                     working_rows=len(table.rows), loaded=table.loaded)
                for name, table in workspace.tables.items()]
        return metadata, rows

    vendors, assessments, criticality, risks, decisions, actions = workspace.operations
    metadata["warnings"].extend(workspace.decision_errors.values())

    def matches(row):
        return ((not vendor_id or row["vendor_id"] == vendor_id) and
                (not assessment_id or row["assessment_id"] == assessment_id))

    if kind in ("Management summary", "Concentration risk"):
        management, concentration, reviews = workspace.management()
        rows = management if kind == "Management summary" else concentration
        if kind == "Management summary":
            metadata["overdue_reviews"] = reviews
        metadata["scope"] = "Portfolio-wide, using the current assessment for each vendor."
        metadata["calculation_reason"] = (
            "Vendor counts use the current assessment. Open findings count distinct finding records."
            if kind == "Management summary" else
            "The report counts distinct vendor links per service and distinct service links per vendor."
        )
    elif kind == "Reassessment comparison":
        rows = [workspace.history(vid) for vid in vendors if not vendor_id or vid == vendor_id]
    elif kind == "Remediation report":
        rows = [row for row in actions if matches(row)]
        rows += [row for row in decisions.values() if row["outcome"] == "Conditionally Approved" and matches(row)]
    elif kind == "Decision report":
        rows = []
        for assessment in assessments.values():
            if matches(assessment):
                aid = assessment["assessment_id"]
                recorded = next((row for row in workspace.rows("decision") if row["assessment_id"] == aid), {})
                status = ("Awaiting decision" if not recorded else
                          "Recorded decision after report date" if recorded["decision_date"] > metadata["report_date"]
                          else "Recorded decision requires review")
                rows.append(decisions.get(aid, dict(
                    vendor_id=assessment["vendor_id"], assessment_id=aid,
                    outcome=status,
                    recorded_decision=recorded, source_ids=[aid, assessment["vendor_id"]] +
                    ([recorded["decision_id"]] if recorded else []),
                )))
    elif kind == "Individual vendor assessment":
        result, scores, domains = risks[assessment_id]
        evidence_ids = [row["evidence_id"] for row in scores if row["evidence_id"]]
        questions = {row["question_id"]: row["question_text"] for row in workspace.rows("question")}
        services = {row["service_id"]: row for row in workspace.rows("business_service")}
        decision = decisions.get(assessment_id, {})
        rows = [dict(
            vendor=vendors[vendor_id], assessment=assessments[assessment_id],
            criticality=criticality[assessment_id].to_dict(), risk=result, domain_progress=domains,
            questions=[dict(row, question_text=questions[row["question_id"]]) for row in scores],
            linked_services=[services[sid] for sid in criticality[assessment_id].linked_services],
            authorised_decision=decision or {"status": "See decision register for recorded status"},
            findings_and_actions=[row for row in actions if matches(row)],
            source_ids=[vendor_id, assessment_id, *questions, *evidence_ids] +
            ([decision["decision_id"]] if decision else []),
        )]
    else:
        raise ValueError(f"Unknown report type: {kind}")
    rows = [dict(row) for row in rows]
    names = {row["source_id"]: row["name"] for row in rows if kind == "Concentration risk"}
    for row in rows:
        if "vendor_id" in row:
            row["vendor_name"] = vendors[row["vendor_id"]]["vendor_name"]
        if "vendor_ids" in row:
            row["vendor_names"] = [vendors[vid]["vendor_name"] for vid in row["vendor_ids"]]
        if "linked_ids" in row:
            row["linked_names"] = [names[identifier] for identifier in row["linked_ids"]]
    return metadata, rows


SOURCE_PURPOSES = {
    "vendor": "Supplier profiles and review dates",
    "business_service": "Business services and service tiers",
    "vendor_service_link": "Supplier-to-service relationships",
    "assessment": "Assessment dates, versions and status",
    "assessment_criticality_snapshot": "Criticality inputs by assessment version",
    "question": "Questionnaire, weights and evidence criteria",
    "response": "Vendor claims and reviewer answers",
    "evidence_item": "Evidence records and review status",
    "finding": "Assessment findings",
    "corrective_action": "Action owners, deadlines and closure",
    "decision": "Human approvals, rejections and conditions",
    "change_event": "Material changes and reassessment links",
    "reviewer_audit_entry": "Review and editing history",
}

EVIDENCE_NOTES = {
    "Missing": "Evidence is unavailable.",
    "Received": "Evidence is awaiting review.",
    "Accepted": "The reviewer accepted the evidence.",
    "Rejected": "The evidence failed review.",
    "Expired": "The evidence is out of date.",
}


def field_rows(fields):
    return [dict(field=label(key), value=value) for key, value in fields.items()]


def _vendor_profile(vendor, assessment=None):
    fields = (
        ("Vendor", vendor.get("vendor_name", "")),
        ("Category", vendor.get("category", "")),
        ("Service description", vendor.get("service_description", "")),
        ("Business owner", vendor.get("business_owner", "")),
        ("Data sensitivity", vendor.get("data_sensitivity", "")),
        ("Data types", vendor.get("data_types", "")),
        ("System access", vendor.get("system_access", "")),
        ("Dependency impact", vendor.get("dependency_impact", "")),
        ("Replaceability", vendor.get("replaceability", "")),
        ("Subcontractor use", vendor.get("subcontractor_use", "")),
        ("Assessment status", vendor.get("assessment_status", "")),
        ("Assessment type", f"{assessment.get('trigger', 'Assessment')} assessment" if assessment else ""),
        ("Next due date", vendor.get("next_review_date", "")),
    )
    return [dict(field=field, value=value) for field, value in fields]


def finding_rows(rows, vendors=None):
    return [
        dict(vendor=(vendors.get(row["vendor_id"], {}).get("vendor_name", "") if vendors else row.get("vendor_name", "")),
             severity=row["severity"], description=row["description"], action=row["action_text"],
             responsible_party=row["responsible_party"], deadline=row["due_date"],
             status=row["action_status"] or row["finding_status"],
             overdue="Overdue" if row["action_overdue"] else "No")
        for row in rows
    ]


def decision_rows(rows, *, include_ids=False):
    result = []
    for row in rows:
        recorded = row.get("recorded_decision", row)
        details = dict(decision=row.get("outcome", row.get("status")),
                       decision_maker=recorded.get("decision_maker_role"),
                       justification=recorded.get("justification"), conditions=recorded.get("conditions"),
                       deadline=recorded.get("condition_deadline"), review_date=recorded.get("review_date"))
        if include_ids:
            details = dict(vendor=row.get("vendor_name", ""), assessment=row.get("assessment_name", ""), **details)
        result.append(details)
    return result


def reassessment_rows(history, risks, *, include_ids=False):
    result = []
    previous = ""
    for version in history["versions"]:
        aid = version["assessment_id"]
        current = risks[aid][0]["final_rating"] if aid in risks else ""
        changes = [event["change_type"] for event in history["change_events"]
                   if event["reassessment_assessment_id"] == aid]
        pending = version["selection"] == "Current" and history["reassessment_required"]
        details = dict(version=version["version_no"], assessment_date=version["assessment_date"],
                       material_change=changes or (version["trigger"] if version["trigger"] == "Material change" else "None linked"),
                       previous_rating=previous, current_rating=current,
                       reassessment_status="Reassessment due" if pending else version["status"])
        if include_ids:
            details = dict(vendor_id=history["vendor_id"], assessment_id=aid, **details)
        result.append(details)
        previous = current
    return result


def report_sections(metadata, rows, *, workspace=None, vendor_id="", assessment_id=""):
    """Project an existing report payload into display tables without altering its exports."""
    kind = metadata["report"]
    individual = rows[0] if kind == "Individual vendor assessment" and rows else None
    vendor = (individual["vendor"] if individual else
              next((row for row in workspace.rows("vendor") if row["vendor_id"] == vendor_id), {})
              if workspace and vendor_id else {})
    vendor_scope = vendor.get("vendor_name", "Portfolio-wide") if vendor else "Portfolio-wide"
    if individual:
        assessment_scope = f"{individual['assessment'].get('trigger', 'Assessment')} assessment · {individual['assessment'].get('status', '')}"
    else:
        assessment_scope = "All in scope"
    risks = workspace.operations[3] if workspace and workspace.operations else {}

    sections = []

    descriptions = {
        "Report metadata": "Basic information identifying this report and its reporting scope.",
        "Vendor profile": "The supplier profile and business characteristics used in the assessment.",
        "Risk and assessment summary": "Calculated criticality, risk, evidence, and completeness results.",
        "Evidence summary": "Evidence-status totals used by the assessment calculation.",
        "Findings and corrective actions": "Open findings, accountable parties, deadlines, and remediation status.",
        "Decision record": "The recorded human decision and its supporting conditions.",
        "Reassessment information": "Assessment versions, ratings, and reassessment status.",
        "Domain completeness": "Question completion and verification totals by control domain.",
        "Question results": "Control-level claims, verified answers, evidence status, and calculated risk values.",
        "Linked services": "Business services linked to the assessed supplier.",
        "Source files": "Source tables included in the working report and their purpose.",
        "Report limitations and methodology": "Important limitations and the method used to calculate and interpret results.",
    }

    def add(title, records, columns=None):
        sections.append(ReportSection(title, list(records or []), tuple(columns or ()), descriptions.get(title, "")))

    add("Report metadata", [dict(report_item=key, value=value) for key, value in (
        ("Report type", kind), ("Vendor", vendor_scope), ("Assessment", assessment_scope),
        ("Report date", metadata["report_date"]), ("Data status", "Fictional data"),
    ) if value not in ("", None)])
    if vendor:
        add("Vendor profile", _vendor_profile(vendor, individual["assessment"] if individual else None))

    findings_columns = ("vendor", "severity", "description", "action", "responsible_party",
                        "deadline", "status", "overdue")
    reassessment_columns = ("version", "assessment_date", "material_change", "previous_rating",
                            "current_rating", "reassessment_status")
    if individual:
        criticality, risk, questions = (individual[key] for key in ("criticality", "risk", "questions"))
        counts = Counter(row["effective_evidence_status"] for row in questions)
        total = len(questions)
        failures = risk["confirmed_critical_failures"]
        add("Risk and assessment summary", [dict(measure=key, result=value, explanation=note)
            for key, value, note in (
                ("Criticality score", criticality["total_points"], "Total points across the criticality factors."),
                ("Criticality band", criticality["final_band"], criticality["override_reasons"] or "Based on the total points."),
                ("Risk percentage", f"{float(risk['risk_percent']):.2f}%", risk["calculation_trace"][0]),
                ("Risk rating", risk["final_rating"], risk["score_label"]),
                ("Completeness", risk["completeness"], f"{risk['verified_count']} of {total} questions verified."),
                ("Verified responses", risk["verified_count"], "Reviewer-verified answers supported by accepted evidence."),
                ("Accepted evidence", counts["Accepted"], f"Effective status on {risk['evidence_as_of']}."),
                ("Confirmed critical failures", len(failures), failures or "No confirmed failures."),
            )])
        add("Evidence summary", [dict(evidence_status=status, count=counts[status],
                                      percentage=f"{counts[status] / total:.1%}" if total else "0.0%", notes=note)
                                 for status, note in EVIDENCE_NOTES.items()])
        add("Findings and corrective actions", finding_rows(individual["findings_and_actions"],
                                                           {vendor_id: vendor}), findings_columns)
        add("Decision record", decision_rows([individual["authorised_decision"]]))
        if workspace:
            try:
                history = workspace.history(vendor["vendor_id"])
            except ValueError as exc:
                add("Reassessment information", [dict(reassessment_status=str(exc))], reassessment_columns)
            else:
                add("Reassessment information", reassessment_rows(history, risks), reassessment_columns)
                if history["change_events"]:
                    add("Material changes and review triggers", [dict(change_date=event["change_date"],
                                                                        change_type=event["change_type"],
                                                                        material=event["material"])
                                                                   for event in history["change_events"]])
                if history["pending_triggers"]:
                    add("Outstanding review triggers", [dict(trigger=value) for value in history["pending_triggers"]])
        bank = {row["question_id"]: row for row in workspace.rows("question")} if workspace else {}
        add("Domain completeness", [dict(domain=bank.get(f"{row['domain']}-01", {}).get("domain", row["domain"]),
                                           total=row["total_questions"], answered=row["answered_count"],
                                           verified=row["verified_count"])
                                     for row in individual["domain_progress"]])
        add("Question results", [{key: row.get(key, "") for key in (
            "question_text", "vendor_claim", "verified_answer", "effective_evidence_status",
            "risk_value", "calculation_reason")} for row in questions])
        add("Linked services", [dict(service_name=row.get("service_name", ""), service_tier=row.get("service_tier", ""),
                                      service_owner=row.get("service_owner", "")) for row in individual["linked_services"]])
    elif kind == "Decision report":
        add("Decision record", decision_rows(rows))
    elif kind == "Remediation report":
        add("Findings and corrective actions", finding_rows([row for row in rows if "finding_id" in row],
                                                            workspace.operations[0] if workspace else None), findings_columns)
        add("Conditional decisions", decision_rows([row for row in rows if "outcome" in row]))
    elif kind == "Reassessment comparison":
        add("Reassessment information", [record for history in rows
                                         for record in reassessment_rows(history, risks)], reassessment_columns)
        add("Material changes", [dict(change_date=event["change_date"], change_type=event["change_type"],
                                      material=event["material"])
                                 for history in rows for event in history["change_events"]])
        add("Outstanding review triggers", [dict(trigger=trigger)
                                            for history in rows for trigger in history["pending_triggers"]])
    else:
        if kind == "Management summary":
            add("Management summary", [dict(category=row.get("breakdown", ""), item=row.get("group", ""),
                                              count=row.get("count", 0)) for row in rows])
        elif kind == "Concentration risk":
            add("Linked services", [dict(service_name=row.get("name", ""), service_tier=row.get("tier", ""),
                                          vendor_count=row.get("count", 0), linked_vendors=row.get("linked_names", []))
                                     for row in rows])
        else:
            add("Source table checks", rows)
        if kind == "Management summary":
            vendor_names = {item["vendor_id"]: item["vendor_name"] for item in workspace.rows("vendor")} if workspace else {}
            add("Overdue reviews", [dict(vendor=vendor_names.get(row.get("vendor_id"), row.get("vendor", "")),
                                         review_date=row.get("review_date", ""))
                                    for row in metadata["overdue_reviews"]])

    counts = {table.path.name: len(table.rows) for table in workspace.tables.values()} if workspace else {}
    add("Source files", [dict(file=file, rows=counts.get(file), purpose=SOURCE_PURPOSES.get(file.removesuffix(".csv"), ""))
                         for file in metadata["source_files"]])
    add("Report limitations and methodology", [
        dict(item="Limitations", details=metadata.get("limitations", "")),
        dict(item="Scope", details=metadata.get("scope", "")),
        dict(item="Calculation method", details=metadata.get("calculation_reason", "")),
    ])
    return sections


def render_report(metadata, rows, *, sections=None):
    title = metadata["report"]
    if sections is None:
        sections = report_sections(metadata, rows)
    formats = render_formats(title, sections)
    markdown = formats["md"]
    tables = "".join(f"<h2>{escape(heading)}</h2>{table_html(records, columns=columns, name=heading)}"
                     for heading, records, columns in sections)
    notes = "".join(f"<p>{escape(metadata[key])}</p>" for key in ("limitations", "scope", "calculation_reason")
                    if metadata.get(key))
    formats["json"] = json_text(dict(metadata, results=rows,
                                      human_readable_sections=[dict(section=heading, records=records)
                                                               for heading, records, _ in sections]))
    return formats


def export_package(workspace, reports, *, changed=None):
    if changed is None:
        changed = {name: workspace.changed_rows(name) for name in workspace.tables}
    manifest = dict(
        report_date=workspace.report_date.isoformat(),
        exported_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        source_commit=workspace.commit, version=APPLICATION_VERSION, fictional_data=True,
        validation_summary=workspace.validation.summary, decision_errors=workspace.decision_errors,
        changed_row_counts={name: len(rows) for name, rows in changed.items() if rows},
    )
    buffer = BytesIO()
    with ZipFile(buffer, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json_text(manifest))
        archive.writestr("validation.json", json_text([asdict(issue) for issue in workspace.validation.issues]))
        for name, rows in changed.items():
            if rows:
                archive.writestr(f"changes/{name}.csv", table_csv(workspace, name, rows))
        for name, formats in reports.items():
            for extension, content in formats.items():
                archive.writestr(f"reports/{name}.{extension}", content)
    return buffer.getvalue()


import streamlit as st

from app.export_helpers import REPORT_TYPES, export_package, render_report, report_payload, report_sections
from app.ui_helpers import select_assessment, select_vendor, start, show_rows

ws = start("Reports", "Choose a report and scope. Check the report date, review the result, then download the required formats.")
kind = st.selectbox("Report type", REPORT_TYPES)
vid = aid = ""
if kind in ("Individual vendor assessment", "Decision report", "Remediation report", "Reassessment comparison"):
    portfolio = kind != "Individual vendor assessment" and st.checkbox("Include all vendors", value=True)
    if not portfolio:
        vid = select_vendor(ws, "report")
        if kind != "Reassessment comparison":
            aid = select_assessment(ws, vid, "report")
st.caption(f"Report date · {ws.report_date.isoformat()} · overdue and expiry states use this session date.")
if kind == "Management summary" and ws.operations is not None:
    management, concentration, reviews = ws.management()
    vendors, _, _, _, _, _ = ws.operations
    st.subheader("Management summary overview")
    totals = {row["group"]: row["count"] for row in management if row["breakdown"] == "total"}
    st.metric("Current vendors", totals.get("Current vendors", len(vendors)))
    st.subheader("Criticality, decisions and attention flags")
    summary_rows = [row for row in management if row["breakdown"] in ("criticality", "decision", "flag")]
    show_rows([dict(breakdown=row["breakdown"], group=row["group"], count=row["count"],
                    source_ids=row["source_ids"]) for row in summary_rows])
    with st.expander("Concentration risk"):
        show_rows([dict(service=row["name"], tier=row["tier"], vendor_count=row["count"],
                        linked_vendors=row["linked_ids"])
                   for row in concentration if row["kind"] == "Service" and row["concentration"]])
    st.subheader("Reconciliation")
    current_count = len(vendors)
    counts = {
        "Criticality groups": sum(row["count"] for row in management if row["breakdown"] == "criticality"),
        "Decision groups": sum(row["count"] for row in management if row["breakdown"] == "decision"),
        "Current vendor total": current_count,
    }
    show_rows([dict(measure=heading, count=count, expected=current_count,
                    status="Valid" if count == current_count else "Invalid")
               for heading, count in counts.items()], name="Management reconciliation")
    st.caption(f"Overdue reviews · {len(reviews)}. Counts reconcile by vendor ID.")
possible = (kind == "Data quality" or ws.operations is not None) and (
    kind != "Individual vendor assessment" or bool(aid))
key = (kind, vid, aid)
if st.button("Generate report", disabled=not possible):
    try:
        metadata, rows = report_payload(ws, kind, vid, aid)
        sections = report_sections(metadata, rows, workspace=ws, vendor_id=vid, assessment_id=aid)
        ws.reports[key] = (metadata, sections, render_report(metadata, rows, sections=sections))
    except (KeyError, ValueError) as exc:
        st.error(str(exc))
if key in ws.reports:
    metadata, sections, formats = ws.reports[key]
    slug = kind.lower().replace(" ", "-")
    st.subheader("Generated report")
    st.info("\n\n".join(metadata[field] for field in ("limitations", "scope", "calculation_reason")
                           if metadata.get(field)))
    report_tabs = st.tabs(["Report tables", "Downloads", "Technical details"])
    with report_tabs[0]:
        for heading, rows, columns in sections:
            st.subheader(heading)
            show_rows(rows, columns=columns, name=heading)
    with report_tabs[2]:
        st.info("Technical metadata is retained in the generated report and package.")
        show_rows([metadata], name="Report metadata")
    with report_tabs[1]:
        st.subheader("Download complete report")
        package = "assessment" if kind == "Individual vendor assessment" else "management" if kind == "Management summary" else "complete-report"
        downloads = (
            ("pdf", "application/pdf", "Download PDF", f"{slug}.pdf"),
            ("docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "Download Word document", f"{slug}.docx"),
            ("xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "Download spreadsheet", f"{slug}.xlsx"),
            ("csv", "text/csv", "Download CSV", f"{slug}.csv"),
            ("json", "application/json", "Download JSON", f"{slug}.json"),
            ("md", "text/markdown", "Download Markdown", f"{slug}.md"),
            ("html", "text/html", "Download HTML", f"{slug}.html"),
            ("package", "application/zip", "Download complete package", f"{package}-package.zip"),
        )
        # Use one Streamlit column per format so the controls remain a single
        # horizontal row on desktop.  A normal container renders elements in a
        # vertical block; columns are required here to make the intended flat
        # download toolbar explicit and reliable across Streamlit versions.
        with st.container(key="report-download-row"):
            columns = st.columns(len(downloads), gap="small")
            for column, (extension, mime, label_text, filename) in zip(columns, downloads):
                payload = export_package(ws, {slug: formats}) if extension == "package" else formats[extension]
                with column:
                    st.download_button(
                        label_text,
                        payload,
                        filename,
                        mime,
                        key=f"complete_{extension}_{slug}",
                        width="stretch",
                    )

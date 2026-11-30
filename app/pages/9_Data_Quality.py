from collections import Counter
from dataclasses import asdict
import streamlit as st

from app.ui_helpers import filters, show_issues, show_rows, start, status_badge

ws = start("Data quality", "Run validation first. If an error appears, follow the correction guidance before continuing.")
if st.button("Run validation"):
    ws.refresh()
    if ws.validation.passed and not ws.decision_errors:
        st.success("Validation passed.")
    else:
        st.warning("Validation found issues. Review the records below.")
passed = ws.validation.passed and not ws.decision_errors
status_badge("Valid" if passed else "Invalid")
st.write(f"Last validation (UTC) · {ws.validated_at}")
st.write("Working data is valid." if passed else "Working data needs correction before calculated results can be used.")
issues_by_file = Counter(issue.file for issue in ws.validation.issues if issue.severity == "ERROR")
error_count = sum(issues_by_file.values()) + len(ws.decision_errors)
warning_count = sum(issue.severity != "ERROR" for issue in ws.validation.issues)
cols = st.columns(3)
for col, label, value, state in zip(cols, ("Errors", "Warnings", "Source tables"),
                                   (error_count, warning_count, len(ws.tables)),
                                   ("Invalid" if error_count else "Valid", "Incomplete" if warning_count else "Valid", "Valid")):
    with col:
        status_badge(state)
        st.metric(label, value)
quality_tabs = st.tabs(["Summary", "Source table checks", "Validation findings", "All records", "Technical details"])
with quality_tabs[1]:
    st.subheader("Source table checks")
    show_rows([dict(file=table.path.name, source_rows=len(ws.source[name].rows),
                    working_rows=len(table.rows), loaded=table.loaded, errors=issues_by_file[str(table.path)])
               for name, table in ws.tables.items()], name="Source table checks")
issues = ws.validation.issues
categories = {
    "Duplicate records": lambda issue: issue.category == "duplicates",
    "Missing fields": lambda issue: issue.category == "missing_fields",
    "Invalid values or dates": lambda issue: issue.category in ("invalid_values", "date_errors"),
    "Orphan relationships": lambda issue: issue.category == "orphans",
    "Evidence inconsistencies": lambda issue: issue.file.endswith("/evidence_item.csv"),
    "Decision inconsistencies": lambda issue: issue.file.endswith("/decision.csv"),
    "Reassessment inconsistencies": lambda issue: issue.file.endswith(("/change_event.csv", "/assessment_criticality_snapshot.csv",
                                                                       "/assessment.csv")),
}
with quality_tabs[2]:
    st.subheader("Validation findings")
    for caption, matches in categories.items():
        relevant = [issue for issue in issues if matches(issue)]
        extra = list(ws.decision_errors.values()) if caption == "Decision inconsistencies" else []
        with st.expander(f"{caption} · {len(relevant) + len(extra)}", expanded=bool(relevant or extra)):
            show_issues(relevant)
            for error in extra:
                st.error(error)
            if not relevant and not extra:
                st.write("No issues found.")
with quality_tabs[3]:
    st.subheader("All validation records")
    st.caption("Filter to duplicate identifiers, missing fields, invalid values and dates, or broken references.")
    rows = filters([asdict(issue) for issue in issues], ("severity", "category"), "quality")
    show_rows(rows)
with quality_tabs[4]:
    st.subheader("Technical details")
    st.caption(f"Validation timestamp (UTC) · {ws.validated_at}")
    show_rows([dict(table=name, path=str(table.path), loaded=table.loaded) for name, table in ws.tables.items()], name="Technical details")

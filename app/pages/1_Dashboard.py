import altair as alt
import streamlit as st

from app.ui_helpers import (dashboard_intro, decision_badge, metric_card, section_header, severity_badge,
                            show_rows, start, status_badge, vendor_label)

ws = start("Overview", "Open a count to see the records behind it. Use the page list to review or update individual records.",
           before_title=dashboard_intro, show_title=False, compact_workflow=True)
if ws.operations is None:
    st.stop()

vendors, assessments, criticality, risks, decisions, actions = ws.operations
management, concentration, reviews = ws.management()
groups = {row["group"]: row for row in management if row["breakdown"] in ("total", "criticality", "decision", "flag")}
current_actions = [row for row in actions if row["current"]]
current_decisions = [row for row in decisions.values() if row["selection"] == "Current"]
services = [row for row in concentration if row["kind"] == "Service" and row["concentration"]]


def named(rows):
    return [dict(row, vendor=vendor_label(ws, row["vendor_id"])) for row in rows]


def population(group):
    return named([dict(vendor_id=vid, assessment_id=vendors[vid]["current_assessment_id"],
                       service=vendors[vid]["service_description"])
                  for vid in groups.get(group, {}).get("vendor_ids", [])
                  if group != "Awaiting decision" or vendors[vid]["current_assessment_id"] not in ws.decision_errors])


section_header("What requires attention now?", "Current counts use the selected report date and each vendor’s current assessment.")
criticality_counts = {band: len(groups.get(band, {}).get("vendor_ids", [])) for band in ("Critical", "High", "Medium", "Low")}
decision_counts = {outcome: len(groups.get(outcome, {}).get("vendor_ids", [])) for outcome in ("Approved", "Conditionally Approved", "Rejected", "Awaiting decision")}
top_metrics = (
    ("Current vendors", len(population("Current vendors"))),
    ("Critical vendors", criticality_counts["Critical"]),
    ("High vendors", criticality_counts["High"]),
    ("Overdue actions", sum(bool(a["action_overdue"]) for a in current_actions)),
    ("Expired approvals", sum(bool(d["expired_approval"]) for d in current_decisions)),
    ("Confirmed critical failures", len(population("Confirmed critical failure"))),
)
for col, (title, value) in zip(st.columns(6), top_metrics):
    with col:
        metric_card(title, value)
st.caption("Use the workflow header to move from an attention item to the relevant review page.")
st.markdown(f"**Current vendors · {len(population('Current vendors'))}**")
st.markdown(f"**Expired approvals · {sum(bool(d['expired_approval']) for d in current_decisions)}**")

section_header("Risk distribution", "Criticality is ordered from highest to lowest.")
for col, band in zip(st.columns(4), ("Critical", "High", "Medium", "Low")):
    with col:
        severity_badge(band)
        metric_card(f"{band} vendors", criticality_counts[band])
with st.container(border=True):
    chart = alt.Chart(alt.Data(values=[
        {"Criticality": band, "Current vendors": criticality_counts[band]} for band in ("Critical", "High", "Medium", "Low")
    ])).mark_bar().encode(
        x=alt.X("Criticality:N", sort=list(criticality_counts), axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Current vendors:Q", axis=alt.Axis(tickMinStep=1)),
        color=alt.Color("Criticality:N", scale=alt.Scale(domain=["Critical", "High", "Medium", "Low"],
                                                         range=["#B91C1C", "#C2410C", "#A16207", "#15803D"]),
                      legend=None),
        tooltip=["Criticality:N", "Current vendors:Q"],
    )
    st.altair_chart(chart.properties(height=240), width="stretch")
section_header("Decision status", "Recorded human decisions for current assessments.")
for col, outcome in zip(st.columns(4), ("Approved", "Conditionally Approved", "Rejected", "Awaiting decision")):
    with col:
        decision_badge(outcome)
        metric_card(outcome, decision_counts[outcome])
with st.container(border=True):
    st.bar_chart({"Decision status": list(decision_counts),
                  "Current vendors": list(decision_counts.values())},
                 x="Decision status", y="Current vendors", color="#1D4ED8", height=240)
section_header("Attention required", "Each row points to the next practical action.")
attention = []
if ws.decision_errors:
    attention.extend([
        dict(issue_type="Decision review", vendor=vendor_label(ws, assessments[row["assessment_id"]]["vendor_id"]),
             severity="High", due_date=row.get("review_date", ""), recommended_action="Review decision record",
             detail=ws.decision_errors[row["assessment_id"]])
        for row in ws.rows("decision") if row["assessment_id"] in ws.decision_errors
        and vendors[assessments[row["assessment_id"]]["vendor_id"]]["current_assessment_id"] == row["assessment_id"]
    ])
attention.extend(dict(issue_type="Critical failure", vendor=row["vendor"], severity="Critical", due_date="",
                      recommended_action="Review assessment", detail=row.get("assessment_id", ""))
                  for row in population("Confirmed critical failure"))
attention.extend(dict(issue_type="Overdue review", vendor=vendor_label(ws, row["vendor_id"]), severity="High",
                      due_date=row.get("review_date", ""), recommended_action="Complete reassessment", detail="")
                  for row in reviews)
attention.extend(dict(issue_type="Open finding", vendor=vendor_label(ws, row["vendor_id"]), severity=row["severity"],
                      due_date=row.get("due_date", ""), recommended_action="Review remediation", detail=row.get("finding_id", ""))
                  for row in current_actions if row["finding_status"] == "Open")
attention.extend(dict(issue_type="Open condition", vendor=vendor_label(ws, row["vendor_id"]), severity="Medium",
                      due_date=row.get("condition_deadline", ""), recommended_action="Track condition", detail=row.get("decision_id", ""))
                  for row in current_decisions if row["open_condition"])
attention.extend(dict(issue_type="Incomplete assessment", vendor=row["vendor"], severity="Medium", due_date="",
                      recommended_action="Complete assessment", detail=row.get("assessment_id", ""))
                  for row in population("Incomplete"))
show_rows(attention, columns=("issue_type", "vendor", "severity", "due_date", "recommended_action", "detail"), name="Attention required")

with st.expander("Portfolio detail"):
    show_rows(population("Current vendors"), name="Current vendors")
    show_rows(named([row for row in current_actions if row["action_overdue"]]), name="Overdue corrective actions")
    show_rows(named([row for row in current_decisions if row["expired_approval"]]), name="Expired approvals")
    show_rows([dict(service_id=row["source_id"], service_name=row["name"], tier=row["tier"],
                    linked_vendors=[vendor_label(ws, vid) for vid in row["linked_ids"]]) for row in services],
              name="Concentration-risk services")

section_header("Recent reassessments")
recent = sorted((row for row in assessments.values() if row["supersedes_id"]
                 and row["assessment_date"] <= ws.report_date.isoformat()),
                key=lambda row: row["assessment_date"], reverse=True)
show_rows(named(recent[:10]))


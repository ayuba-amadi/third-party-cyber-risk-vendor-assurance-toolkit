import streamlit as st

from app.ui_helpers import select_vendor, show_rows, start, status_badge

ws = start("Reassessment", "Select a vendor and compare the saved versions, material changes, evidence and decision records.")
if ws.operations is None:
    st.stop()
vid = select_vendor(ws, "reassessment")
try:
    history = ws.history(vid)
except ValueError as exc:
    st.error(str(exc))
    st.stop()

st.info("The previous assessment has been preserved. A reassessment creates a new version. It does not overwrite the previous assessment.")
st.subheader("Assessment version comparison")
if len(history["versions"]) > 1:
    previous, current = history["versions"][-2], history["versions"][-1]
    st.subheader("Current assessment | Previous assessment")
    change_cols = st.columns(3)
    change_cols[0].metric("Criticality", f"{current['criticality_band']} · previous {previous['criticality_band']}")
    change_cols[1].metric("Risk rating", f"{current['risk_percent']}% · previous {previous['risk_percent']}%")
    change_cols[2].metric("Version", f"{current['version_no']} · previous {previous['version_no']}")
show_rows([{field: row[field] for field in ("selection", "assessment_id", "version_no", "assessment_date",
           "criticality_score", "criticality_band", "risk_percent", "completeness", "decision_status", "decision_id")}
           | {"risk_rating": ws.operations[3][row["assessment_id"]][0]["final_rating"]}
           for row in history["versions"]], name="Assessment version comparison")
eligibility = ws.decision_errors.get(history["current_assessment_id"])
if eligibility:
    st.warning(f"The current recorded decision requires review. {eligibility}")
with st.expander("Technical factor traces and evidence differences", expanded=False):
    bank = {row["question_id"]: row["question_text"] for row in ws.rows("question")}
    for version in history["versions"]:
        st.write(f"**{version['selection']} · {version['assessment_id']} · Version {version['version_no']}**")
        st.write(f"Data sensitivity {version['data_sensitivity']} · Access {version['system_access']} · "
                 f"Dependency {version['dependency_impact']} · Replaceability {version['replaceability']}")
        if version["evidence_flags"]:
            for flag in version["evidence_flags"]:
                qid, status = flag.split(":", 1)
                st.write(f"{qid} · {bank[qid]} · {status}")
        else:
            st.write("No flagged evidence.")
st.subheader("Material changes and review triggers")
show_rows(history["change_events"])
status_badge("Reassessment due" if history["pending_triggers"] else "Valid")
for trigger in history["pending_triggers"]:
    st.warning(trigger)
if not history["pending_triggers"]:
    st.write("No outstanding reassessment trigger on the selected report date.")

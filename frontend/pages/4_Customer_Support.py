import streamlit as st
from streamlit_autorefresh import st_autorefresh

from common import apply_design, check_backend, fetch, render_incident_list, render_observations, render_page_header, render_predictions

st.set_page_config(page_title="Watchtower — Customer Support", layout="wide")
apply_design()
st_autorefresh(interval=4000, key="cx_refresh")

render_page_header("Guest experience", "Customer support", "Keep a close read on guest sentiment, complaints, and service recovery.")
check_backend()

state = fetch("/world-state", {})
incidents = fetch("/incidents?department=Customer Experience&limit=50", [])
observations = fetch("/observations?limit=100", [])
predictions = fetch("/predictions?department=Customer Experience&limit=10", [])

r = state.get("customer", {})

c1, c2, c3 = st.columns(3)
c1.metric("Avg Rating (last 20)", r.get("satisfaction_score", "—"),
          delta=round(r.get("satisfaction_score", 0) - r.get("baseline_satisfaction", 0), 2) if r else None)
c2.metric("Complaints Today", r.get("complaints", "—"))
c3.metric("Refunds Today", r.get("refunds", "—"))

st.divider()
st.subheader("Latest guest feedback")
recent = list(reversed(r.get("recent_feedback", [])))
if not recent:
    st.caption("No reviews yet.")
for rev in recent[:8]:
    st.write(f"{rev['rating']}/5 — {rev['text']}")

st.divider()
st.subheader(f"Items to watch ({len(predictions)})")
render_predictions(predictions, limit=5)

st.divider()
left, right = st.columns([3, 2])
with left:
    st.subheader(f"Open incidents ({len([i for i in incidents if i['status']=='OPEN'])})")
    render_incident_list(incidents)
with right:
    st.subheader("Recent signals")
    render_observations(observations, watcher_filter="Customer Experience", limit=10)

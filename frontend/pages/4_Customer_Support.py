import streamlit as st
from streamlit_autorefresh import st_autorefresh

from common import check_backend, fetch, render_incident_list, render_observations, render_predictions

st.set_page_config(page_title="Watchtower — Customer Support", page_icon="💬", layout="wide")
st_autorefresh(interval=4000, key="cx_refresh")

st.title("💬 Customer Support Dashboard")
check_backend()

state = fetch("/world-state", {})
incidents = fetch("/incidents?department=Customer Experience&limit=50", [])
observations = fetch("/observations?limit=100", [])
predictions = fetch("/predictions?department=Customer Experience&limit=10", [])

r = state.get("reviews", {})

c1, c2, c3 = st.columns(3)
c1.metric("Avg Rating (last 20)", r.get("avg_rating_last_20", "—"),
          delta=round(r.get("avg_rating_last_20", 0) - r.get("baseline_rating", 0), 2) if r else None)
c2.metric("Complaints Today", r.get("complaints_today", "—"))
c3.metric("Refunds Today", r.get("refunds_today", "—"))

st.divider()
st.subheader("Recent Reviews")
recent = list(reversed(r.get("recent", [])))
if not recent:
    st.caption("No reviews yet.")
for rev in recent[:8]:
    stars = "⭐" * rev["rating"] + "☆" * (5 - rev["rating"])
    st.write(f"{stars}  —  {rev['text']}")

st.divider()
st.subheader(f"⚡ Early Warnings ({len(predictions)})")
render_predictions(predictions, limit=5)

st.divider()
left, right = st.columns([3, 2])
with left:
    st.subheader(f"🚨 Customer Support Incidents ({len([i for i in incidents if i['status']=='OPEN'])})")
    render_incident_list(incidents)
with right:
    st.subheader("👁️ Customer Experience Observations")
    render_observations(observations, watcher_filter="Customer Experience", limit=10)

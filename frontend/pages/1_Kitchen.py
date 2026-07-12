import streamlit as st
from streamlit_autorefresh import st_autorefresh

from common import check_backend, fetch, render_incident_list, render_observations, render_predictions

st.set_page_config(page_title="Watchtower — Kitchen", page_icon="🍳", layout="wide")
st_autorefresh(interval=4000, key="kitchen_refresh")

st.title("🍳 Kitchen Dashboard")
check_backend()

state = fetch("/world-state", {})
incidents = fetch("/incidents?department=Kitchen&limit=50", [])
observations = fetch("/observations?limit=100", [])
predictions = fetch("/predictions?department=Kitchen&limit=10", [])

kitchen = state.get("kitchen", {})

c1, c2, c3, c4 = st.columns(4)
c1.metric("Avg Prep Time (min)", kitchen.get("avg_prep_time_min", "—"),
          delta=round(kitchen.get("avg_prep_time_min", 0) - kitchen.get("baseline_prep_time_min", 0), 1)
          if kitchen else None, delta_color="inverse")
c2.metric("Baseline Prep Time (min)", kitchen.get("baseline_prep_time_min", "—"))
c3.metric("Queue Length", kitchen.get("queue_length", "—"))
c4.metric("Station Utilization", f"{kitchen.get('station_utilization_pct', '—')}%")

if kitchen.get("equipment_issue"):
    st.error("⚠️ Equipment fault flagged by station sensors.")

st.divider()
st.subheader(f"⚡ Early Warnings ({len(predictions)})")
render_predictions(predictions, limit=5)

st.divider()
left, right = st.columns([3, 2])
with left:
    st.subheader(f"🚨 Kitchen Incidents ({len([i for i in incidents if i['status']=='OPEN'])})")
    render_incident_list(incidents)
with right:
    st.subheader("👁️ Kitchen Observations")
    render_observations(observations, watcher_filter="Kitchen", limit=10)

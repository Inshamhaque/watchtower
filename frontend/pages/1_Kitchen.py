import streamlit as st
from streamlit_autorefresh import st_autorefresh

from common import apply_design, check_backend, fetch, render_incident_list, render_observations, render_page_header, render_predictions

st.set_page_config(page_title="Watchtower — Kitchen", layout="wide")
apply_design()
st_autorefresh(interval=4000, key="kitchen_refresh")

render_page_header("Service operations", "Kitchen", "Monitor throughput, station load, and the exceptions slowing the pass.")
check_backend()

state = fetch("/world-state", {})
incidents = fetch("/incidents?department=Kitchen&limit=50", [])
observations = fetch("/observations?limit=100", [])
predictions = fetch("/predictions?department=Kitchen&limit=10", [])

kitchen = state.get("workflows", {}).get("kitchen", {})

c1, c2, c3, c4 = st.columns(4)
c1.metric("Avg Prep Time (min)", kitchen.get("cycle_time_min", "—"),
          delta=round(kitchen.get("cycle_time_min", 0) - kitchen.get("baseline_cycle_time_min", 0), 1)
          if kitchen else None, delta_color="inverse")
c2.metric("Baseline Prep Time (min)", kitchen.get("baseline_cycle_time_min", "—"))
c3.metric("Queue Length", kitchen.get("queue_length", "—"))
c4.metric("Station Utilization", f"{kitchen.get('utilization_pct', '—')}%")

if kitchen and not kitchen.get("capacity_ok", True):
    st.error("Equipment fault flagged by station sensors.")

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
    render_observations(observations, watcher_filter="Kitchen", limit=10)

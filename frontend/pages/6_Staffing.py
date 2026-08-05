import streamlit as st
from streamlit_autorefresh import st_autorefresh

from common import apply_design, check_backend, fetch, render_incident_list, render_observations, render_page_header, render_predictions

st.set_page_config(page_title="Watchtower — Staffing", layout="wide")
apply_design()
st_autorefresh(interval=4000, key="staffing_refresh")

render_page_header("Team capacity", "Staffing", "Balance the team on the floor with the pace and needs of the current service.")
check_backend()

state = fetch("/world-state", {})
incidents = fetch("/incidents?department=Staffing&limit=50", [])
observations = fetch("/observations?limit=100", [])
predictions = fetch("/predictions?department=Staffing&limit=10", [])

s = state.get("workforce", {})
rosters = state.get("roster_views", {})

c1, c2, c3, c4 = st.columns(4)
c1.metric("Staff On Shift", s.get("on_duty", "—"))
c2.metric("Required For Current Load", s.get("required_for_load", "—"))
c3.metric("Avg Workload", f"{s.get('avg_utilization_pct', '—')}%")
c4.metric("Overtime Hours Today", s.get("overtime_hours", "—"))

if s and s.get("on_duty", 0) < s.get("required_for_load", 0):
    st.warning("Currently understaffed for the current order load.")

st.divider()
st.subheader("Shift roster")
roster = rosters.get("staff", [])
for person in roster:
    status = "On Shift" if person["on_shift"] else "Off"
    workload = f" · {person['workload_pct']}% workload" if person["on_shift"] else ""
    st.write(f"**{person['name']}** — {person['role']}  {status}{workload}")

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
    render_observations(observations, watcher_filter="Staffing", limit=10)

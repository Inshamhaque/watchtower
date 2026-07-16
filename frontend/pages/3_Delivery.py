import streamlit as st
from streamlit_autorefresh import st_autorefresh

from common import apply_design, check_backend, fetch, render_incident_list, render_observations, render_page_header, render_predictions

st.set_page_config(page_title="Watchtower — Delivery", layout="wide")
apply_design()
st_autorefresh(interval=4000, key="delivery_refresh")

render_page_header("Last-mile service", "Delivery", "Track driver capacity, route conditions, and the delivery experience in real time.")
check_backend()

state = fetch("/world-state", {})
incidents = fetch("/incidents?department=Delivery&limit=50", [])
observations = fetch("/observations?limit=100", [])
predictions = fetch("/predictions?department=Delivery&limit=10", [])

d = state.get("deliveries", {})

c1, c2, c3, c4 = st.columns(4)
c1.metric("Avg Delivery Time (min)", d.get("avg_delivery_time_min", "—"),
          delta=round(d.get("avg_delivery_time_min", 0) - d.get("baseline_delivery_time_min", 0), 1) if d else None,
          delta_color="inverse")
c2.metric("Active Deliveries", d.get("active_deliveries", "—"))
c3.metric("Drivers Available", f"{d.get('drivers_available', '—')}/{d.get('drivers_total', '—')}")
c4.metric("Route Congestion", f"{d.get('route_congestion_pct', '—')}%")

st.divider()
st.subheader("Driver roster")
STATUS_LABEL = {"available": "Available", "delivering": "Delivering", "called_out": "Called Out"}
roster = d.get("roster", [])
if roster:
    cols = st.columns(len(roster))
    for col, driver in zip(cols, roster):
        col.metric(driver["name"], STATUS_LABEL.get(driver["status"], driver["status"]))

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
    render_observations(observations, watcher_filter="Delivery", limit=10)

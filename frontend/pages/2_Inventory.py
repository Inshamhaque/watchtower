import streamlit as st
from streamlit_autorefresh import st_autorefresh

from common import apply_design, check_backend, fetch, render_incident_list, render_observations, render_page_header

st.set_page_config(page_title="Watchtower — Inventory", layout="wide")
apply_design()
st_autorefresh(interval=4000, key="inventory_refresh")

render_page_header("Supply & readiness", "Inventory", "Keep the ingredients that matter on hand before service is affected.")
check_backend()

state = fetch("/world-state", {})
incidents = fetch("/incidents?department=Inventory&limit=50", [])
observations = fetch("/observations?limit=100", [])

inv = state.get("resources", {})

st.subheader("Stock position")
cols = st.columns(len(inv) or 1)
for col, (item, data) in zip(cols, inv.items()):
    threshold = data.get("reorder_threshold", 0)
    if not threshold:
        continue
    low = data["level"] <= threshold
    col.metric(item.replace("_", " ").title(), f"{data['level']} {data['unit']}",
               delta=f"threshold {threshold}{data['unit']}",
               delta_color="inverse" if low else "off")
    if low:
        col.error("Reorder now")

st.divider()
for item, data in inv.items():
    threshold = data.get("reorder_threshold", 0)
    if not threshold:
        continue
    frac = min(1.0, data["level"] / max(data["level"], threshold * 3, 1))
    st.progress(frac, text=f"{item.replace('_', ' ').title()}: {data['level']} {data['unit']}"
                + (" — at/below reorder threshold" if data["level"] <= threshold else ""))

st.divider()
left, right = st.columns([3, 2])
with left:
    st.subheader(f"Open incidents ({len([i for i in incidents if i['status']=='OPEN'])})")
    render_incident_list(incidents)
with right:
    st.subheader("Recent signals")
    render_observations(observations, watcher_filter="Inventory", limit=10)

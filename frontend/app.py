import streamlit as st
from streamlit_autorefresh import st_autorefresh
import pandas as pd
import plotly.express as px

from common import (
    check_backend,
    fetch,
    render_incident_list,
    render_observations,
    render_predictions,
)

st.set_page_config(
    page_title="Watchtower — Manager",
    page_icon="🗼",
    layout="wide",
)

st_autorefresh(interval=4000, key="manager_refresh")

st.title("🗼 Restaurant Operations Watchtower")
st.caption(
    "World State → Watchers → Supervisor → Incident Manager, running live against a simulated restaurant."
)

check_backend()

state = fetch("/world-state", {})
incidents = fetch("/incidents?limit=100", [])
observations = fetch("/observations?limit=100", [])
predictions = fetch("/predictions?limit=20", [])

kitchen = state.get("kitchen", {})
orders = state.get("orders", {})
revenue = state.get("revenue", {})
deliveries = state.get("deliveries", {})
staff = state.get("staff", {})
reviews = state.get("reviews", {})
clock = state.get("clock", {})

if clock:
    st.caption(
        f"🕒 **{clock.get('label', '—')}** · "
        f"{clock.get('period', '—')} · "
        f"demand multiplier **{clock.get('rush_multiplier', 1.0)}x**"
    )

st.subheader("Restaurant at a Glance")

c1, c2, c3, c4, c5, c6 = st.columns(6)

c1.metric("Orders Today", orders.get("total_today", "—"))
c2.metric("Revenue Today", f"${revenue.get('total_today', 0):,.0f}")
c3.metric("Kitchen Queue", kitchen.get("queue_length", "—"))
c4.metric("Active Deliveries", deliveries.get("active_deliveries", "—"))
c5.metric("Staff On Shift", staff.get("on_shift", "—"))
c6.metric("Avg Rating", reviews.get("avg_rating_last_20", "—"))

st.divider()

open_incidents = [
    i for i in incidents
    if i.get("status") == "OPEN"
]

st.subheader(f"⚡ Early Warnings ({len(predictions)})")
st.caption(
    "Leading indicators trending toward a threshold — surfaced before they become a confirmed incident below."
)

render_predictions(predictions, limit=5)

st.divider()

counts_by_dept = {}

for inc in open_incidents:
    for dept in inc.get("affected_departments", []):
        counts_by_dept[dept] = counts_by_dept.get(dept, 0) + 1

left, right = st.columns([3, 2])

with left:
    st.subheader(f"🚨 Active Incidents ({len(open_incidents)})")
    render_incident_list(incidents)

with right:

    st.subheader("📊 Incidents by Department")

    if counts_by_dept:

        df = pd.DataFrame(
            {
                "Department": list(counts_by_dept.keys()),
                "Incident Count": list(counts_by_dept.values()),
            }
        )

        fig = px.bar(
            df,
            x="Incident Count",
            y="Department",
            orientation="h",
            text="Incident Count",
            color="Department",
            color_discrete_sequence=px.colors.qualitative.Set2,
        )

        fig.update_traces(
            textposition="outside",
            hovertemplate="<b>%{y}</b><br>Open Incidents: %{x}<extra></extra>",
        )

        fig.update_layout(
            height=340,
            margin=dict(l=10, r=10, t=10, b=10),
            showlegend=False,
            plot_bgcolor="rgba(0,0,0,0)",
            paper_bgcolor="rgba(0,0,0,0)",
            xaxis_title="Open Incidents",
            yaxis_title=None,
            xaxis=dict(
                rangemode="tozero",
                dtick=1,
                gridcolor="rgba(180,180,180,0.2)",
            ),
            yaxis=dict(showgrid=False),
        )

        st.plotly_chart(
            fig,
            use_container_width=True,
            config={
                "displayModeBar": False,
                "responsive": True,
            },
        )

    else:
        st.caption("No department has active incidents right now.")

    st.subheader("👁️ Recent Observations")
    render_observations(observations, limit=10)

st.divider()

st.caption(
    "Department views: use the sidebar to switch between Kitchen, Inventory, Delivery, "
    "Customer Support, Marketing & Sales, and Staffing dashboards — each shows only what's relevant to it."
)
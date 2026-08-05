import streamlit as st
from streamlit_autorefresh import st_autorefresh
import pandas as pd
import plotly.express as px

from common import (
    apply_design,
    check_backend,
    fetch,
    render_incident_list,
    render_observations,
    render_predictions,
)

st.set_page_config(
    page_title="Watchtower — Executive",
    layout="wide",
)
apply_design()
st_autorefresh(interval=11000, key="executive_refresh")

health = check_backend()
adapter_name = health.get("adapter", "").title() if isinstance(health, dict) else ""

st.title("Watchtower — Executive")
st.caption(
    "Agentic Operational Intelligence · "
    f"{adapter_name} adapter"
)

state = fetch("/world-state", {})
incidents = fetch("/incidents?limit=100", [])
observations = fetch("/observations?limit=100", [])
predictions = fetch("/predictions?limit=20", [])

resources = state.get("resources", {})
workforce = state.get("workforce", {})
business = state.get("business", {})
customer = state.get("customer", {})
clock = state.get("clock", {})

if clock:
    st.caption(
        f"**{clock.get('label', '—')}** · "
        f"{clock.get('period', '—')} · "
        f"demand multiplier **{clock.get('rush_multiplier', 1.0)}x**"
    )

open_incidents = [i for i in incidents if i.get("status") == "OPEN"]

# Generic, adapter-agnostic KPI row computed from the typed world-state sections.
resources_at_risk = sum(
    1 for r in resources.values()
    if r.get("reorder_threshold", 0) > 0 and r.get("level", 0) <= r["reorder_threshold"]
)
workforce_util = (
    f"{workforce.get('avg_utilization_pct', '—')}%"
    if workforce else "—"
)

st.subheader("Operations at a Glance")

c1, c2, c3, c4, c5, c6 = st.columns(6)

c1.metric("Open Incidents", len(open_incidents))
c2.metric("Early Warnings", len(predictions))
c3.metric("Resources At Risk", resources_at_risk)
c4.metric("Workforce Utilization", workforce_util)
c5.metric("Avg Satisfaction", customer.get("satisfaction_score", "—"))
c6.metric("Volume Today", business.get("volume", "—"))

st.divider()

st.subheader(f"Early Warnings ({len(predictions)})")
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
    st.subheader(f"Active Incidents ({len(open_incidents)})")
    render_incident_list(incidents)

with right:

    st.subheader("Incidents by Department")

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

        st.plotly_chart(fig, width="stretch")

    else:
        st.success("No open incidents across any department.")

    st.divider()
    st.subheader("Recent signals")
    render_observations(observations, limit=8)

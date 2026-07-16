import streamlit as st
from streamlit_autorefresh import st_autorefresh

from common import apply_design, check_backend, fetch, render_incident_list, render_observations, render_page_header, render_predictions

st.set_page_config(page_title="Watchtower — Marketing & Sales", layout="wide")
apply_design()
st_autorefresh(interval=4000, key="sales_refresh")

render_page_header("Commercial performance", "Marketing & sales", "See how demand, orders, and promotions are performing across today’s service.")
check_backend()

state = fetch("/world-state", {})
incidents = fetch("/incidents?department=Sales&limit=50", [])
observations = fetch("/observations?limit=100", [])
predictions = fetch("/predictions?department=Sales&limit=10", [])

rev = state.get("revenue", {})
orders = state.get("orders", {})

c1, c2, c3, c4 = st.columns(4)
c1.metric("Revenue Today", f"${rev.get('total_today', 0):,.0f}")
c2.metric("Orders Today", orders.get("total_today", "—"))
c3.metric("Avg Order Value", f"${rev.get('avg_order_value', 0):,.2f}",
          delta=round(rev.get("avg_order_value", 0) - rev.get("baseline_order_value", 0), 2) if rev else None)
c4.metric("Promo Orders Today", rev.get("promo_orders_today", "—"))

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
    render_observations(observations, watcher_filter="Sales", limit=10)

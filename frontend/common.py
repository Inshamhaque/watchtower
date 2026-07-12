import os
import sys
import time

import requests
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend.config import BACKEND_URL  # noqa: E402

SEVERITY_COLOR = {
    "HIGH": "#e63946", "high": "#e63946",
    "MEDIUM": "#f4a261", "medium": "#f4a261",
    "LOW": "#2a9d8f", "low": "#2a9d8f",
}


def fetch(path: str, default):
    try:
        r = requests.get(f"{BACKEND_URL}{path}", timeout=3)
        r.raise_for_status()
        return r.json()
    except Exception:
        return default


def check_backend() -> dict:
    health = fetch("/health", {"status": "unreachable", "llm_enabled": False})
    if health.get("status") != "ok":
        st.error("Backend not reachable. Start it with: `uvicorn backend.main:app --reload`")
        st.stop()
    if not health.get("llm_enabled"):
        st.info("No GROQ_API_KEY set — Supervisor is running on its deterministic fallback reasoning. "
                 "Add a key to .env to enable live Groq-powered correlation.", icon="ℹ️")
    return health


def render_incident_card(inc: dict):
    color = SEVERITY_COLOR.get(inc["severity"], "#6c757d")
    with st.container(border=True):
        st.markdown(
            f"<span style='background-color:{color};color:white;padding:2px 10px;"
            f"border-radius:12px;font-size:0.8em;font-weight:600'>{inc['severity']}</span>"
            f"&nbsp;&nbsp;**{inc['incident_type']}**  "
            f"<span style='color:gray;font-size:0.85em'>(confidence {inc['confidence']:.0%})</span>",
            unsafe_allow_html=True,
        )
        st.write(inc["root_cause"])
        st.write("**Affected:** " + ", ".join(inc["affected_departments"]))
        if inc["recommendations"]:
            st.write("**Recommendations:**")
            for r in inc["recommendations"]:
                st.write(f"- {r}")
        st.caption(f"Updated {time.strftime('%H:%M:%S', time.localtime(inc['updated_at']))}")


def render_incident_list(incidents: list, empty_message: str = "No active incidents. Operations nominal."):
    open_incidents = [i for i in incidents if i.get("status") == "OPEN"]
    if not open_incidents:
        st.success(empty_message)
        return
    for inc in open_incidents:
        render_incident_card(inc)


def render_observations(observations: list, watcher_filter: str = None, limit: int = 8):
    items = observations
    if watcher_filter:
        items = [o for o in items if o["watcher"] == watcher_filter]
    if not items:
        st.caption("No anomalies detected yet.")
        return
    for obs in items[:limit]:
        st.caption(f"{obs['reason']} (severity: {obs['severity']}, conf: {obs['confidence']:.0%})")


def render_predictions(predictions: list, watcher_filter: str = None, limit: int = 5):
    """Renders leading-indicator early warnings -- trends heading toward a
    threshold that hasn't been crossed yet. Distinct styling from incidents
    since these are forecasts, not confirmed problems."""
    items = predictions
    if watcher_filter:
        items = [p for p in items if p["watcher"] == watcher_filter]
    if not items:
        st.caption("No early warnings right now — nothing is trending toward a threshold.")
        return
    for p in items[:limit]:
        with st.container(border=True):
            st.markdown(
                f"<span style='background-color:#ffb703;color:#3a2e00;padding:2px 10px;"
                f"border-radius:12px;font-size:0.8em;font-weight:600'>⚡ EARLY WARNING</span>"
                f"&nbsp;&nbsp;**{p['watcher']}**  "
                f"<span style='color:gray;font-size:0.85em'>(ETA ~{round(p['eta_seconds'])}s, "
                f"confidence {p['confidence']:.0%})</span>",
                unsafe_allow_html=True,
            )
            st.write(p["message"])

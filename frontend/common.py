import os
import sys
import time

import requests
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend.config import BACKEND_URL  # noqa: E402

SEVERITY_COLOR = {
    "HIGH": "#b94535", "high": "#b94535",
    "MEDIUM": "#b87818", "medium": "#b87818",
    "LOW": "#2f776a", "low": "#2f776a",
}


def apply_design():
    """Shared, deliberately understated visual language for every workspace."""
    st.markdown("""
    <style>
      :root { --ink:#edf3ef; --muted:#9ba8a3; --line:#2d3935; --paper:#101615; --panel:#19211f; --teal:#62bca9; }
      .stApp { background: var(--paper); color: var(--ink); }
      [data-testid="stAppViewContainer"] { background: var(--paper); }
      [data-testid="stHeader"] { background: rgba(16,22,21,.94); }
      [data-testid="stSidebar"] { background: #0b100f; border-right: 1px solid var(--line); }
      [data-testid="stSidebar"] * { color: #edf3ef !important; }
      [data-testid="stSidebar"] [data-testid="stRadio"] label:hover { background: #202b28; }
      h1, h2, h3 { font-family: inherit !important; color: var(--ink) !important; letter-spacing: -.02em; font-weight: 650 !important; }
      h1 { font-size: 2.25rem !important; margin-bottom: .15rem !important; }
      h2 { font-size: 1.35rem !important; margin-top: 1.75rem !important; }
      h3 { font-size: 1.05rem !important; }
      [data-testid="stMetric"] { background: transparent; border: 1px solid var(--line); border-radius: 10px; padding: 1rem 1rem .85rem; }
      [data-testid="stMetricLabel"] { color: var(--muted) !important; font-size: .72rem !important; font-weight: 700 !important; letter-spacing: .08em; text-transform: uppercase; }
      [data-testid="stMetricValue"] { color: var(--ink) !important; font-family: inherit; }
      [data-testid="stMetricDelta"] { font-size: .76rem !important; }
      [data-testid="stVerticalBlockBorderWrapper"] { border-color: var(--line) !important; border-radius: 10px !important; background: transparent; box-shadow: none !important; }
      [data-testid="stAlert"] { border-radius: 8px; border: 1px solid var(--line); }
      [data-testid="stAlert"] p, [data-testid="stAlert"] div, .stMarkdown, p, li { color: var(--ink); }
      [data-testid="stProgress"] > div > div { background-color: var(--teal); }
      hr { border-color: var(--line) !important; margin: 1.8rem 0 !important; }
      .eyebrow { color: var(--teal); font-size: .72rem; font-weight: 750; letter-spacing: .12em; text-transform: uppercase; margin-bottom: .35rem; }
      .page-deck { color: var(--muted); font-size: .97rem; margin: 0 0 1.35rem; }
      .section-kicker { color: var(--muted); font-size: .72rem; font-weight: 700; letter-spacing: .1em; text-transform: uppercase; margin-bottom: -.9rem; }
      .incident-meta { color: var(--muted); font-size: .82rem; }
      .observation { padding: .6rem 0; border-bottom: 1px solid var(--line); color: #d8e1dc; font-size: .91rem; }
      [data-testid="stCaptionContainer"] { color: var(--muted) !important; }
      [data-testid="stCaptionContainer"] * { color: var(--muted) !important; }
      .js-plotly-plot .plotly, .js-plotly-plot .plotly .main-svg { background: transparent !important; }
    </style>
    """, unsafe_allow_html=True)


def render_page_header(eyebrow: str, title: str, description: str):
    st.markdown(f"<div class='eyebrow'>{eyebrow}</div><h1>{title}</h1><p class='page-deck'>{description}</p>", unsafe_allow_html=True)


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
                 "Add a key to .env to enable live Groq-powered correlation.")
    return health


def render_incident_card(inc: dict):
    color = SEVERITY_COLOR.get(inc["severity"], "#6c757d")
    with st.container(border=True):
        st.markdown(
            f"<span style='background-color:{color};color:white;padding:3px 9px;"
            f"border-radius:5px;font-size:0.68em;font-weight:700;letter-spacing:.06em'>{inc['severity']}</span>"
            f"&nbsp;&nbsp;<strong>{inc['incident_type']}</strong>  "
            f"<span class='incident-meta'>Confidence {inc['confidence']:.0%}</span>",
            unsafe_allow_html=True,
        )
        st.write(inc["root_cause"])
        st.write("**Affected:** " + ", ".join(inc["affected_departments"]))
        if inc["recommendations"]:
            st.write("**Recommendations:**")
            for r in inc["recommendations"]:
                st.write(f"- {r}")
        st.caption(f"Last reviewed {time.strftime('%H:%M:%S', time.localtime(inc['updated_at']))}")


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
        st.markdown(f"<div class='observation'>{obs['reason']} <span class='incident-meta'>· {obs['severity'].title()} · {obs['confidence']:.0%} confidence</span></div>", unsafe_allow_html=True)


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
                f"<span style='background-color:#f5e5bd;color:#654800;padding:3px 9px;"
                f"border-radius:5px;font-size:0.68em;font-weight:700;letter-spacing:.06em'>WATCH ITEM</span>"
                f"&nbsp;&nbsp;<strong>{p['watcher']}</strong>  "
                f"<span class='incident-meta'>Expected in ~{round(p['eta_seconds'])}s · {p['confidence']:.0%} confidence</span>",
                unsafe_allow_html=True,
            )
            st.write(p["message"])

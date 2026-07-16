import json
import logging
import time
from typing import Dict, List, Optional, TypedDict

from backend.config import GROQ_API_KEY, GROQ_MODEL, LLM_ENABLED
from backend.models import Incident, Observation

logger = logging.getLogger("watchtower.supervisor")

SYSTEM_PROMPT = """You are the Supervisor Agent inside "Restaurant Operations Watchtower", \
an autonomous ops-monitoring platform. You receive structured, deterministic observations \
from specialized watcher agents (Inventory, Kitchen, Delivery, Customer Experience, Sales, \
Staffing). Your job is NOT to compute metrics (that is already done). Your job is to reason \
ABOUT them: correlate related observations into a single incident, infer the most likely root \
cause, and recommend concrete actions.

Respond with ONLY a single JSON object, no markdown fences, no prose, matching exactly this shape:
{
  "incident_type": "short label, e.g. 'Kitchen Bottleneck'",
  "severity": "LOW" | "MEDIUM" | "HIGH",
  "confidence": float between 0 and 1,
  "root_cause": "one or two sentence causal explanation linking the observations",
  "affected_departments": ["Kitchen", "Inventory", "Manager", ...],
  "recommendations": ["short actionable step", "short actionable step"]
}
"""


class SupervisorState(TypedDict):
    observations: List[dict]
    raw_llm_output: Optional[str]
    incident: Optional[dict]


def _build_user_prompt(observations: List[Observation]) -> str:
    obs_json = json.dumps([o.model_dump() for o in observations], indent=2)
    return (
        "Here are the current watcher observations. Correlate them into ONE incident "
        "if they share a plausible root cause, otherwise focus on the most severe one:\n\n"
        f"{obs_json}"
    )


def _llm_node(state: SupervisorState) -> SupervisorState:
    from langchain_groq import ChatGroq
    from langchain_core.messages import SystemMessage, HumanMessage

    llm = ChatGroq(model=GROQ_MODEL, api_key=GROQ_API_KEY, temperature=0.2)
    observations = [Observation(**o) for o in state["observations"]]
    messages = [SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content=_build_user_prompt(observations))]
    response = llm.invoke(messages)
    return {**state, "raw_llm_output": response.content}


def _parse_node(state: SupervisorState) -> SupervisorState:
    raw = (state.get("raw_llm_output") or "").strip()
    # strip accidental markdown fences
    if raw.startswith("```"):
        raw = raw.strip("`")
        if raw.lower().startswith("json"):
            raw = raw[4:]
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        logger.warning(
            "Groq returned non-JSON output; using deterministic fallback. Output: %r",
            raw[:500],
        )
        parsed = _fallback_incident(state["observations"])
    return {**state, "incident": parsed}


def _fallback_incident(observations: List[dict]) -> dict:
    """Deterministic rule-based fallback used when no Groq key is configured
    or the LLM call/parse fails, so the demo always produces a valid incident."""
    obs = [Observation(**o) for o in observations]
    print("llm not working, falling back to deterministic rules for incident correlation")
    print(f"observations: {len(obs)}")
    if not obs:
        return {
            "incident_type": "No Active Issues",
            "severity": "LOW",
            "confidence": 1.0,
            "root_cause": "No watcher observations exceeded thresholds.",
            "affected_departments": [],
            "recommendations": [],
        }

    severity_rank = {"low": 0, "medium": 1, "high": 2}
    worst = max(obs, key=lambda o: severity_rank.get(o.severity, 0))
    watchers = sorted(set(o.watcher for o in obs))
    has = {name: name in watchers for name in
           ["Inventory", "Kitchen", "Delivery", "Customer Experience", "Sales", "Staffing"]}

    departments = list(watchers) + (["Manager"] if worst.severity == "high" else [])
    recs: List[str] = []

    if has["Inventory"] and has["Kitchen"]:
        incident_type = "Kitchen Bottleneck"
        root_cause = ("Inventory shortages are constraining kitchen throughput, driving prep times "
                       "and queue length above normal operating range.")
        recs += ["Trigger emergency reorder for the affected inventory items.",
                 "Reassign staff to the kitchen line to clear the order queue."]
    elif has["Kitchen"]:
        incident_type = "Kitchen Slowdown"
        root_cause = "Kitchen prep time, queue length, or equipment health has degraded beyond normal range."
        recs += ["Reassign staff to the kitchen line to clear the order queue.",
                 "Notify front-of-house to set customer expectations on wait time."]
    elif has["Inventory"]:
        incident_type = "Inventory Shortage"
        root_cause = "One or more inventory items have dropped to or below their reorder threshold."
        recs += ["Trigger emergency reorder for the affected inventory items.",
                 "Notify kitchen to substitute or 86 low-stock menu items if needed."]
    elif has["Delivery"]:
        incident_type = "Delivery Delay"
        root_cause = "Rising delivery times, low driver availability, or route congestion are slowing fulfillment."
        recs += ["Pull in an on-call driver or reduce delivery radius temporarily.",
                 "Proactively notify affected customers of delayed ETAs."]
    elif has["Customer Experience"]:
        incident_type = "Customer Satisfaction Decline"
        root_cause = "Recent reviews, complaints, or refunds indicate a drop in customer satisfaction."
        recs += ["Have a manager review and respond to recent negative reviews.",
                 "Audit recent orders for a common cause (late delivery, wrong items, food quality)."]
    elif has["Sales"]:
        incident_type = "Sales Dip"
        root_cause = "Revenue rate or average order value has dropped meaningfully below baseline."
        recs += ["Check whether a kitchen/delivery issue is suppressing order volume.",
                 "Consider a time-boxed promotion to recover order volume."]
    elif has["Staffing"]:
        incident_type = "Staffing Shortage"
        root_cause = "Staff on shift is below what's required for current order load, risking burnout and delays."
        recs += ["Call in on-call staff or offer a shift incentive.",
                 "Temporarily slow order intake (e.g. pause promoted listings) until staffing recovers."]
    else:
        incident_type = "Operational Anomaly"
        root_cause = "A watcher flagged an anomaly outside normal operating thresholds."
        recs += ["Review the relevant department dashboard for details."]

    return {
        "incident_type": incident_type,
        "severity": worst.severity.upper(),
        "confidence": round(sum(o.confidence for o in obs) / len(obs), 2),
        "root_cause": root_cause,
        "affected_departments": departments,
        "recommendations": recs,
    }


def _build_graph():
    from langgraph.graph import StateGraph, END

    graph = StateGraph(SupervisorState)
    graph.add_node("analyze", _llm_node)
    graph.add_node("finalize", _parse_node)
    graph.set_entry_point("analyze")
    graph.add_edge("analyze", "finalize")
    graph.add_edge("finalize", END)
    return graph.compile()


class SupervisorAgent:
    """
    Correlates watcher observations into a standardized Incident.
    Uses a small LangGraph graph (analyze -> finalize) backed by Groq when an
    API key is configured; otherwise falls back to deterministic rules so the
    system still runs end-to-end without credentials.
    """

    def __init__(self):
        self._graph = _build_graph() if LLM_ENABLED else None

    def correlate(self, observations: List[Observation]) -> Optional[Incident]:
        if not observations:
            return None

        if self._graph is not None:
            try:
                result = self._graph.invoke({
                    "observations": [o.model_dump() for o in observations],
                    "raw_llm_output": None,
                    "incident": None,
                })
                incident_dict = result["incident"]
            except Exception:
                logger.exception(
                    "Groq correlation failed; using deterministic fallback for %d observation(s).",
                    len(observations),
                )
                incident_dict = _fallback_incident([o.model_dump() for o in observations])
        else:
            incident_dict = _fallback_incident([o.model_dump() for o in observations])

        incident_dict["source_observation_ids"] = [o.id for o in observations]
        return Incident(**incident_dict)


class IncidentManager:
    """
    Owns communication and lifecycle, NOT reasoning. Dedupes incidents that
    are still active for the same incident_type so the UI isn't spammed,
    and keeps a bounded in-memory incident store.
    """

    def __init__(self, dedup_window_seconds: float = 45.0, max_incidents: int = 200):
        self._incidents: Dict[str, Incident] = {}
        self._dedup_window = dedup_window_seconds
        self._max_incidents = max_incidents

    def route(self, incident: Incident) -> Incident:
        now = time.time()
        # look for an OPEN incident of the same type created within the dedup window
        for existing in self._incidents.values():
            if (existing.incident_type == incident.incident_type
                    and existing.status == "OPEN"
                    and now - existing.created_at <= self._dedup_window):
                existing.confidence = max(existing.confidence, incident.confidence)
                existing.recommendations = incident.recommendations or existing.recommendations
                existing.source_observation_ids = list(
                    set(existing.source_observation_ids) | set(incident.source_observation_ids)
                )
                existing.updated_at = now
                return existing

        self._incidents[incident.id] = incident
        if len(self._incidents) > self._max_incidents:
            oldest_id = min(self._incidents, key=lambda k: self._incidents[k].created_at)
            del self._incidents[oldest_id]
        return incident

    def list_incidents(self, limit: int = 50) -> List[Incident]:
        items = sorted(self._incidents.values(), key=lambda i: i.updated_at, reverse=True)
        return items[:limit]


supervisor_agent = SupervisorAgent()
incident_manager = IncidentManager()

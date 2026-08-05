import json
import logging
from typing import Dict, List, Optional, TypedDict

from core.config import GROQ_API_KEY, GROQ_MODEL, LLM_ENABLED
from core.models import Incident, IncidentTemplate, Observation

logger = logging.getLogger("watchtower.supervisor")

_SEVERITY_RANK = {"low": 0, "medium": 1, "high": 2}


def build_supervisor_prompt(domain_name: str, departments: List[str],
                            capabilities: List[str]) -> str:
    """Domain-neutral system prompt: names the environment generically and
    describes the capabilities the watchers cover. No industry vocabulary lives
    in core — it all comes from the active adapter."""
    dept_json = json.dumps(departments)
    return (
        f'You are the Supervisor Agent inside "Watchtower", an autonomous operational-intelligence '
        f'platform. You monitor the "{domain_name}" domain. You receive structured, deterministic '
        f'observations from generic watcher agents covering these capabilities: '
        f'{", ".join(capabilities)}. Your job is NOT to compute metrics (that is already done). '
        f'Your job is to reason ABOUT them: correlate related observations into a single incident, '
        f'infer the most likely root cause, and recommend concrete actions.\n\n'
        f'Departments in this environment: {dept_json}\n\n'
        f'Respond with ONLY a single JSON object, no markdown fences, no prose, matching exactly this shape:\n'
        f'{{\n'
        f'  "incident_type": "short label, e.g. \'Operational Bottleneck\'",\n'
        f'  "severity": "LOW" | "MEDIUM" | "HIGH",\n'
        f'  "confidence": float between 0 and 1,\n'
        f'  "root_cause": "one or two sentence causal explanation linking the observations",\n'
        f'  "affected_departments": {dept_json},\n'
        f'  "recommendations": ["short actionable step", "short actionable step"]\n'
        f'}}\n'
    )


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


class SupervisorAgent:
    """The only reasoning layer in the pipeline.

    Correlates grouped observations into an Incident. When an LLM is configured
    it runs a small LangGraph (analyze -> finalize); otherwise — or when the
    LLM call/parse fails — it falls back to deterministic, adapter-driven
    template matching. The deterministic path never reasons; it only looks up
    the adapter's IncidentTemplates.
    """

    def __init__(self, incident_templates: List[IncidentTemplate], system_prompt: str,
                 llm_enabled: bool = LLM_ENABLED):
        self._templates = incident_templates
        self._system_prompt = system_prompt
        self.has_llm = llm_enabled
        self._graph = self._build_graph() if llm_enabled else None

    # -- LangGraph path (analyze -> finalize) --------------------------

    def _build_graph(self):
        from langgraph.graph import END, StateGraph

        graph = StateGraph(SupervisorState)
        graph.add_node("analyze", self._llm_node)
        graph.add_node("finalize", self._parse_node)
        graph.set_entry_point("analyze")
        graph.add_edge("analyze", "finalize")
        graph.add_edge("finalize", END)
        return graph.compile()

    def _llm_node(self, state: SupervisorState) -> SupervisorState:
        from langchain_core.messages import HumanMessage, SystemMessage
        from langchain_groq import ChatGroq

        llm = ChatGroq(model=GROQ_MODEL, api_key=GROQ_API_KEY, temperature=0.2)
        observations = [Observation(**o) for o in state["observations"]]
        messages = [
            SystemMessage(content=self._system_prompt),
            HumanMessage(content=_build_user_prompt(observations)),
        ]
        response = llm.invoke(messages)
        return {**state, "raw_llm_output": response.content}

    def _parse_node(self, state: SupervisorState) -> SupervisorState:
        raw = (state.get("raw_llm_output") or "").strip()
        if raw.startswith("```"):
            raw = raw.strip("`")
            if raw.lower().startswith("json"):
                raw = raw[4:]
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            logger.warning("LLM returned non-JSON output; using deterministic fallback. Output: %r",
                           raw[:500])
            parsed = self._fallback_incident(state["observations"])
        return {**state, "incident": parsed}

    # -- Deterministic fallback (no LLM / parse failure) ---------------

    def _fallback_incident(self, observations: List[dict]) -> dict:
        obs = [Observation(**o) for o in observations]
        if not obs:
            return {
                "incident_type": "No Active Issues",
                "severity": "LOW",
                "confidence": 1.0,
                "root_cause": "No watcher observations exceeded thresholds.",
                "affected_departments": [],
                "recommendations": [],
            }

        watcher_labels = {o.watcher for o in obs}
        worst = max(obs, key=lambda o: _SEVERITY_RANK.get(o.severity, 0))

        # Longest matching template wins, so a combined Kitchen+Inventory trigger
        # beats either individual one when both watchers fire.
        matched = next(
            (t for t in sorted(self._templates, key=lambda t: len(t.trigger), reverse=True)
             if t.trigger <= watcher_labels),
            None,
        )
        if matched is None:
            matched = IncidentTemplate(
                trigger=watcher_labels,
                incident_type="Operational Anomaly",
                root_cause="A watcher flagged anomalies outside normal operating thresholds.",
                recommendations=["Review the relevant department dashboard for details."],
                departments=list(watcher_labels),
            )

        departments = list(matched.departments)
        if worst.severity == "high" and "Manager" not in departments:
            departments = departments + ["Manager"]

        return {
            "incident_type": matched.incident_type,
            "severity": worst.severity.upper(),
            "confidence": round(sum(o.confidence for o in obs) / len(obs), 2),
            "root_cause": matched.root_cause,
            "affected_departments": departments,
            "recommendations": list(matched.recommendations),
        }

    # -- public entry point --------------------------------------------

    def correlate(self, observations: List[Observation]) -> Optional[Incident]:
        if not observations:
            return None
        obs_dicts = [o.model_dump() for o in observations]
        incident_dict: dict
        if self._graph is not None:
            try:
                result = self._graph.invoke({
                    "observations": obs_dicts,
                    "raw_llm_output": None,
                    "incident": None,
                })
                incident_dict = result["incident"]
            except Exception:
                logger.exception("LLM correlation failed; using deterministic fallback for "
                                 "%d observation(s).", len(observations))
                incident_dict = self._fallback_incident(obs_dicts)
        else:
            incident_dict = self._fallback_incident(obs_dicts)

        incident_dict["source_observation_ids"] = [o.id for o in observations]
        return Incident(**incident_dict)

import asyncio
import logging
from collections import defaultdict
from typing import Dict, List, Optional

from core.config import LLM_ENABLED, TICK_INTERVAL
from core.models import Observation, Prediction
from core.predictions import PredictiveAgent
from core.routing import IncidentManager
from core.supervisor import SupervisorAgent, build_supervisor_prompt
from core.watchers import WatcherEngine
from core.world_state import OperationalWorldState

logger = logging.getLogger("watchtower.orchestrator")

_MAX_RECENT_OBSERVATIONS = 150
_MAX_RECENT_PREDICTIONS = 50


class Runtime:
    """Composition root: wires one domain adapter into the generic core pipeline.

    Owns the world state, the watcher engine, the supervisor, the incident
    manager, and the recent feeds the API serves. This is what both the API and
    the tests construct — nothing in it knows about any specific industry.
    """

    def __init__(self, adapter, world_state: Optional[OperationalWorldState] = None,
                 llm_enabled: bool = LLM_ENABLED):
        self.adapter = adapter
        self.world_state = world_state or OperationalWorldState()
        self.watcher_engine = WatcherEngine(adapter.metric_specs)
        self.predictive_agent = PredictiveAgent(adapter.metric_specs, self.world_state)
        capabilities = sorted({s.capability for s in adapter.metric_specs})
        departments = [d.name for d in adapter.departments]
        system_prompt = build_supervisor_prompt(adapter.display_name, departments, capabilities)
        self.supervisor = SupervisorAgent(adapter.incident_templates, system_prompt,
                                          llm_enabled=llm_enabled)
        self.incident_manager = IncidentManager()
        self.recent_observations: List[Observation] = []
        self.recent_predictions: List[Prediction] = []

        self.world_state.seed(adapter.initial_state())
        self.world_state.register_handlers(adapter.event_handlers)
        self.world_state.register_trends(adapter.metric_specs)

    def _group_observations(self, observations: List[Observation]) -> List[List[Observation]]:
        """Group observations into candidate incidents.

        Observations are grouped by watcher; groups whose watcher labels the
        adapter declares correlated (e.g. Kitchen + Inventory) are merged so the
        Supervisor sees the cross-domain signal as one unit.
        """
        groups: Dict[str, List[Observation]] = defaultdict(list)
        for obs in observations:
            groups[obs.watcher].append(obs)

        for combo in self.adapter.correlation_groups:
            present = [w for w in combo if w in groups]
            if len(present) >= 2:
                combined = []
                for w in present:
                    combined += groups.pop(w)
                groups["+".join(present)] = combined
        return list(groups.values())

    def tick_once(self) -> None:
        """Advance the pipeline one step: simulate -> apply -> watch -> correlate -> route."""
        for event in self.adapter.tick(self.world_state) or []:
            self.world_state.apply_event(event)
        self.world_state.record_tick_history()
        state = self.world_state.snapshot()

        observations = self.watcher_engine.check(state)
        if observations:
            self.recent_observations.extend(observations)
            if len(self.recent_observations) > _MAX_RECENT_OBSERVATIONS:
                del self.recent_observations[:-_MAX_RECENT_OBSERVATIONS]
            for group in self._group_observations(observations):
                incident = self.supervisor.correlate(group)
                if incident is not None:
                    self.incident_manager.route(incident)

        predictions = self.predictive_agent.check()
        if predictions:
            self.recent_predictions.extend(predictions)
            if len(self.recent_predictions) > _MAX_RECENT_PREDICTIONS:
                del self.recent_predictions[:-_MAX_RECENT_PREDICTIONS]


async def tick_loop(runtime: Runtime) -> None:
    """Background loop started by the FastAPI lifespan."""
    while True:
        try:
            runtime.tick_once()
        except Exception:
            logger.exception("tick_loop error")
        await asyncio.sleep(TICK_INTERVAL)

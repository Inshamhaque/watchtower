import asyncio
import logging
from collections import defaultdict
from typing import List

from backend.agents import incident_manager, supervisor_agent
from backend.config import TICK_INTERVAL
from backend.event_generator import generate_tick
from backend.models import Observation, Prediction
from backend.predictor import predictive_agent
from backend.watchers import (
    customer_experience_watcher,
    delivery_watcher,
    inventory_watcher,
    kitchen_watcher,
    sales_watcher,
    staffing_watcher,
)
from backend.world_state import world_state

logger = logging.getLogger("watchtower.orchestrator")

recent_observations: List[Observation] = []
recent_predictions: List[Prediction] = []
_MAX_RECENT_OBSERVATIONS = 150
_MAX_RECENT_PREDICTIONS = 50

ALL_WATCHERS = [
    inventory_watcher,
    kitchen_watcher,
    delivery_watcher,
    customer_experience_watcher,
    sales_watcher,
    staffing_watcher,
]


def _group_observations(observations: List[Observation]) -> List[List[Observation]]:
    """
    Groups this tick's observations into candidate incidents. Observations from
    the same watcher are grouped together (e.g. multiple Kitchen signals become
    one Kitchen incident). Inventory + Kitchen are additionally merged when both
    fire in the same tick, since a supply shortage causing a kitchen bottleneck
    is the flagship cross-domain correlation this system is designed to catch.
    Other domains are kept separate to avoid spurious cross-department merges.
    """
    by_watcher = defaultdict(list)
    for obs in observations:
        by_watcher[obs.watcher].append(obs)

    if inventory_watcher.name in by_watcher and kitchen_watcher.name in by_watcher:
        merged = by_watcher.pop(inventory_watcher.name) + by_watcher.pop(kitchen_watcher.name)
        by_watcher["Inventory+Kitchen"] = merged

    return list(by_watcher.values())


async def tick_loop():
    """
    The main event-driven loop:
      1. Simulate restaurant activity -> mutates World State
      2. Each watcher observes the latest World State snapshot
      3. Supervisor correlates each group of observations into an Incident
      4. Incident Manager routes/dedupes and stores it
    Runs forever as a background asyncio task.
    """
    while True:
        try:
            generate_tick()
            world_state.record_tick_history()
            state = world_state.snapshot()

            observations: List[Observation] = []
            for watcher in ALL_WATCHERS:
                observations += watcher.check(state)

            if observations:
                recent_observations.extend(observations)
                if len(recent_observations) > _MAX_RECENT_OBSERVATIONS:
                    del recent_observations[:-_MAX_RECENT_OBSERVATIONS]

                for group in _group_observations(observations):
                    incident = supervisor_agent.correlate(group)
                    if incident is not None:
                        incident_manager.route(incident)

            predictions = predictive_agent.check()
            if predictions:
                recent_predictions.extend(predictions)
                if len(recent_predictions) > _MAX_RECENT_PREDICTIONS:
                    del recent_predictions[:-_MAX_RECENT_PREDICTIONS]

        except Exception:
            logger.exception("tick_loop error")

        await asyncio.sleep(TICK_INTERVAL)

import time
from typing import Dict, List

from core.config import TICK_INTERVAL
from core.models import MetricSpec, Prediction
from core.world_state import OperationalWorldState

_MIN_ETA_SECONDS = 8
_MAX_ETA_SECONDS = 90
_COOLDOWN_SECONDS = 30.0


class PredictiveAgent:
    """Leading-indicator early warnings.

    Unlike a watcher (which fires once a threshold is breached), this agent
    watches each metric's trend and warns when it is projected to cross its
    threshold within the near future — before the incident happens.
    """

    def __init__(self, specs: List[MetricSpec], world_state: OperationalWorldState,
                 cooldown_seconds: float = _COOLDOWN_SECONDS):
        self._specs = specs
        self._world_state = world_state
        self._cooldown = cooldown_seconds
        self._last_emitted: Dict[str, float] = {}

    def check(self) -> List[Prediction]:
        predictions: List[Prediction] = []
        state = self._world_state.snapshot()
        now = time.time()

        for spec in self._specs:
            if spec.scope != "scalar":
                continue  # trend forecasting only applies to scalar metrics
            trend = self._world_state.get_trend(spec.key)
            if trend is None:
                continue

            current = trend["current"]
            slope = trend["slope_per_sec"]
            threshold = spec.threshold(state)

            moving_toward = (
                (spec.direction == "up" and slope > 0 and current < threshold)
                or (spec.direction == "down" and slope < 0 and current > threshold)
            )
            if not moving_toward or slope == 0:
                continue
            if current >= threshold if spec.direction == "up" else current <= threshold:
                continue  # already breached — that's a watcher's job, not a prediction

            eta_seconds = abs((threshold - current) / slope)
            if not (_MIN_ETA_SECONDS <= eta_seconds <= _MAX_ETA_SECONDS):
                continue

            last = self._last_emitted.get(spec.key)
            if last is not None and now - last < self._cooldown:
                continue

            predictions.append(Prediction(
                watcher=spec.watcher,
                metric=spec.key,
                current_value=round(current, 2),
                threshold=round(threshold, 2),
                trend_per_tick=round(slope * TICK_INTERVAL, 3),
                eta_seconds=round(eta_seconds, 1),
                confidence=round(min(0.9, 0.4 + trend["samples"] / 20), 2),
                message=(f"{spec.label.capitalize()} is trending toward its threshold "
                         f"({round(current, 2)}{spec.unit} → {round(threshold, 2)}{spec.unit}); "
                         f"projected in ~{round(eta_seconds)}s if this continues."),
            ))
            self._last_emitted[spec.key] = now

        return predictions

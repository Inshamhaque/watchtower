import time
from typing import Any, Dict, List, Optional

from backend.models import Prediction
from backend.world_state import world_state


def _threshold_kitchen_prep(state: Dict[str, Any]) -> float:
    return state["kitchen"]["baseline_prep_time_min"] * 1.4


def _threshold_kitchen_queue(_state: Dict[str, Any]) -> float:
    return 8.0


def _threshold_delivery_time(state: Dict[str, Any]) -> float:
    return state["deliveries"]["baseline_delivery_time_min"] * 1.35


def _threshold_driver_ratio(_state: Dict[str, Any]) -> float:
    return 0.4


def _threshold_workload(_state: Dict[str, Any]) -> float:
    return 90.0


def _threshold_revenue_rate(state: Dict[str, Any]) -> float:
    return state["revenue"]["baseline_revenue_rate"] * 0.55


def _threshold_rating(state: Dict[str, Any]) -> float:
    return state["reviews"]["baseline_rating"] - 0.8


# Each tracked metric: which watcher it belongs to, which direction is "bad",
# how to compute its current threshold from the live state, and how to phrase it.
TRACKED_METRICS = [
    {"key": "kitchen.avg_prep_time_min", "watcher": "Kitchen", "direction": "up",
     "threshold": _threshold_kitchen_prep, "label": "average prep time", "unit": " min"},
    {"key": "kitchen.queue_length", "watcher": "Kitchen", "direction": "up",
     "threshold": _threshold_kitchen_queue, "label": "kitchen queue length", "unit": " orders"},
    {"key": "deliveries.avg_delivery_time_min", "watcher": "Delivery", "direction": "up",
     "threshold": _threshold_delivery_time, "label": "average delivery time", "unit": " min"},
    {"key": "deliveries.driver_availability_ratio", "watcher": "Delivery", "direction": "down",
     "threshold": _threshold_driver_ratio, "label": "driver availability", "unit": ""},
    {"key": "staff.avg_workload_pct", "watcher": "Staffing", "direction": "up",
     "threshold": _threshold_workload, "label": "average staff workload", "unit": "%"},
    {"key": "revenue.revenue_rate_per_tick", "watcher": "Sales", "direction": "down",
     "threshold": _threshold_revenue_rate, "label": "revenue rate", "unit": "/tick ($)"},
    {"key": "reviews.avg_rating_last_20", "watcher": "Customer Experience", "direction": "down",
     "threshold": _threshold_rating, "label": "average rating", "unit": ""},
]

_MIN_ETA_SECONDS = 8
_MAX_ETA_SECONDS = 90
_APPROX_TICK_SECONDS = 4


class PredictiveAgent:
    """
    Leading-indicator early warning. Watchers only fire once a metric has
    actually crossed a threshold. This agent looks one layer earlier: it
    reads each tracked metric's short-term trend (rate of change, not just
    current value) and flags when that trend is projected to cross the
    threshold soon, *before* it actually does. This is what lets Watchtower
    warn a manager ~10-90 seconds ahead of a real incident, directly
    delivering on the "surface problems before they escalate" pitch.
    """

    def __init__(self, cooldown_seconds: float = 30.0):
        self._last_emitted: Dict[str, float] = {}
        self._cooldown = cooldown_seconds

    def check(self) -> List[Prediction]:
        predictions: List[Prediction] = []
        state = world_state.snapshot()
        now = time.time()

        for spec in TRACKED_METRICS:
            trend = world_state.get_trend(spec["key"])
            if trend is None:
                continue

            current = trend["current"]
            slope = trend["slope_per_sec"]
            threshold = spec["threshold"](state)

            moving_toward_threshold = (
                (spec["direction"] == "up" and slope > 0 and current < threshold) or
                (spec["direction"] == "down" and slope < 0 and current > threshold)
            )
            if not moving_toward_threshold:
                continue

            already_breached = current >= threshold if spec["direction"] == "up" else current <= threshold
            if already_breached:
                continue  # that's a real incident's job, not a prediction

            eta_seconds = abs((threshold - current) / slope) if slope != 0 else None
            if eta_seconds is None or not (_MIN_ETA_SECONDS <= eta_seconds <= _MAX_ETA_SECONDS):
                continue

            last = self._last_emitted.get(spec["key"])
            if last and now - last < self._cooldown:
                continue

            predictions.append(Prediction(
                watcher=spec["watcher"],
                metric=spec["key"],
                current_value=round(current, 2),
                threshold=round(threshold, 2),
                trend_per_tick=round(slope * _APPROX_TICK_SECONDS, 3),
                eta_seconds=round(eta_seconds, 1),
                confidence=round(min(0.9, 0.4 + trend["samples"] / 20), 2),
                message=(
                    f"{spec['label'].capitalize()} is trending toward its threshold "
                    f"({current}{spec['unit']} → {round(threshold, 2)}{spec['unit']}); "
                    f"projected in ~{round(eta_seconds)}s if this continues."
                ),
            ))
            self._last_emitted[spec["key"]] = now

        return predictions


predictive_agent = PredictiveAgent()

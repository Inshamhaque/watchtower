import copy
import threading
import time
from typing import Any, Callable, Dict, List, Optional

from core.events import EventRegistry
from core.models import (BusinessMetrics, CustomerState, Event, MetricSpec, Resource,
                         Workflow, Workforce)

_HISTORY_WINDOW = 20


class OperationalWorldState:
    """The single source of truth for an operational environment.

    The schema is domain-neutral: every environment is expressed as resources,
    workflows, a workforce, business metrics, and customer state. Adapters seed
    the initial sections and register event handlers; nothing in this class
    knows about any specific industry.

    Thread-safe: the tick loop and the API run on different threads.
    """

    def __init__(self, initial: Optional[Dict[str, Any]] = None):
        self._lock = threading.Lock()
        self._history: Dict[str, List[tuple]] = {}
        self._trend_getters: Dict[str, Callable[[dict], float]] = {}
        self._registry = EventRegistry()
        self._state: Dict[str, Any] = initial or self._empty_state()

    @staticmethod
    def _empty_state() -> Dict[str, Any]:
        return {
            "resources": {},
            "workflows": {},
            "workforce": Workforce(),
            "business": BusinessMetrics(),
            "customer": CustomerState(),
            "events_log": [],
            "last_updated": time.time(),
        }

    # -- wiring (called once by the composition root) --------------------

    def seed(self, initial: Dict[str, Any]) -> None:
        """Populate the generic sections from an adapter's initial state."""
        with self._lock:
            self._state.update(initial)

    def register_handlers(self, handlers: Dict[str, Callable]) -> None:
        self._registry.register_many(handlers)

    def register_trends(self, specs: List[MetricSpec]) -> None:
        """Register which metrics to keep a rolling history for (from adapter specs)."""
        with self._lock:
            self._trend_getters = {s.key: s.value for s in specs if s.value is not None}

    # -- reads / writes ------------------------------------------------

    def snapshot(self) -> Dict[str, Any]:
        """Deep copy of the current state, safe to mutate by callers."""
        with self._lock:
            return copy.deepcopy(self._state)

    def can_handle(self, event_type: str) -> bool:
        return self._registry.has(event_type)

    def apply_event(self, event: Event) -> None:
        """Route a normalized Event through its registered handler, if any."""
        if not self._registry.has(event.type):
            return
        with self._lock:
            handler = self._registry.get(event.type)
            handler(self._state, event)
            log = self._state["events_log"]
            log.append(event.model_dump())
            self._state["events_log"] = log[-50:]
            self._state["last_updated"] = time.time()

    # -- trend history (feeds the predictive early-warning agent) -------

    def record_tick_history(self) -> None:
        """Snapshot every registered trend metric once per tick."""
        with self._lock:
            now = time.time()
            for key, getter in self._trend_getters.items():
                try:
                    value = getter(self._state)
                except Exception:
                    continue
                if value is None:
                    continue
                hist = self._history.setdefault(key, [])
                hist.append((now, value))
                if len(hist) > _HISTORY_WINDOW:
                    del hist[:-_HISTORY_WINDOW]

    def get_trend(self, key: str, window: int = 6) -> Optional[Dict[str, float]]:
        """Linear slope of a registered metric over the recent window.

        Returns {"current", "slope_per_sec", "samples"} or None when there isn't
        enough history yet.
        """
        with self._lock:
            hist = self._history.get(key, [])
            if len(hist) < 3:
                return None
            recent = hist[-window:]
            (t0, v0), (t1, v1) = recent[0], recent[-1]
            dt = t1 - t0
            if dt <= 0:
                return None
            return {
                "current": v1,
                "slope_per_sec": (v1 - v0) / dt,
                "samples": len(recent),
            }

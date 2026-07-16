import copy
import threading
import time
from typing import Any, Dict, List, Optional

from backend.entities import DRIVER_ROSTER, STAFF_ROSTER
from backend.sim_clock import period_label, rush_multiplier, sim_now

_HISTORY_WINDOW = 20

# Metrics tracked for trend/prediction purposes: history_key -> getter(state) -> float
_TRACKED_METRICS = {
    "kitchen.avg_prep_time_min": lambda s: s["kitchen"]["avg_prep_time_min"],
    "kitchen.queue_length": lambda s: s["kitchen"]["queue_length"],
    "deliveries.avg_delivery_time_min": lambda s: s["deliveries"]["avg_delivery_time_min"],
    "deliveries.driver_availability_ratio": lambda s: (
        s["deliveries"]["drivers_available"] / s["deliveries"]["drivers_total"]
        if s["deliveries"]["drivers_total"] else 1.0
    ),
    "staff.avg_workload_pct": lambda s: s["staff"]["avg_workload_pct"],
    "revenue.revenue_rate_per_tick": lambda s: s["revenue"]["revenue_rate_per_tick"],
    "reviews.avg_rating_last_20": lambda s: s["reviews"]["avg_rating_last_20"],
}


class WorldState:
    """
    The single source of truth for the restaurant.
    Every event mutates this state. Every watcher reads a snapshot of it.
    Thread-safe since the event generator and watchers run on background threads.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._history: Dict[str, List[tuple]] = {}
        self._state: Dict[str, Any] = {
            "inventory": {
                # item -> {stock, unit, reorder_threshold, consumption_rate (units/min)}
                "chicken_breast": {"stock": 40, "unit": "kg", "reorder_threshold": 10, "consumption_rate": 0.0},
                "tomatoes": {"stock": 30, "unit": "kg", "reorder_threshold": 8, "consumption_rate": 0.0},
                "cheese": {"stock": 25, "unit": "kg", "reorder_threshold": 6, "consumption_rate": 0.0},
                "buns": {"stock": 200, "unit": "pcs", "reorder_threshold": 40, "consumption_rate": 0.0},
            },
            "kitchen": {
                "queue_length": 2,
                "avg_prep_time_min": 9.5,
                "baseline_prep_time_min": 9.5,
                "station_utilization_pct": 55,
                "equipment_issue": False,
            },
            "orders": {
                "total_today": 0,
                "last_order_at": None,
            },
            "revenue": {
                "total_today": 0.0,
                "avg_order_value": 12.0,
                "baseline_order_value": 12.0,
                "revenue_rate_per_tick": 24.0,   # EMA of $ earned per tick
                "baseline_revenue_rate": 24.0,
                "promo_orders_today": 0,
            },
            "deliveries": {
                "active_deliveries": 1,
                "avg_delivery_time_min": 22.0,
                "baseline_delivery_time_min": 22.0,
                "drivers_available": 4,
                "drivers_total": 5,
                "route_congestion_pct": 30,
            },
            "staff": {
                "on_shift": 6,
                "required_for_current_load": 4,
                "avg_workload_pct": 55,
                "overtime_hours_today": 0.0,
            },
            "reviews": {
                "recent": [],                 # rolling list of {rating, text, timestamp}
                "avg_rating_last_20": 4.4,
                "baseline_rating": 4.4,
                "complaints_today": 0,
                "refunds_today": 0,
            },
            "events_log": [],  # rolling list of recent raw events, most recent last
            "last_updated": time.time(),
        }

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            state = copy.deepcopy(self._state)

        dt = sim_now()
        state["clock"] = {
            "label": dt.strftime("%a %I:%M %p"),
            "period": period_label(dt),
            "rush_multiplier": rush_multiplier(dt),
        }
        state["staff"]["roster"] = self._staff_roster(state)
        state["deliveries"]["roster"] = self._driver_roster(state)
        return state

    @staticmethod
    def _staff_roster(state: Dict[str, Any]) -> List[Dict[str, Any]]:
        on_shift = state["staff"]["on_shift"]
        workload = state["staff"]["avg_workload_pct"]
        roster = []
        for i, person in enumerate(STAFF_ROSTER):
            working = i < on_shift
            roster.append({
                "name": person["name"], "role": person["role"],
                "on_shift": working, "workload_pct": workload if working else 0,
            })
        return roster

    @staticmethod
    def _driver_roster(state: Dict[str, Any]) -> List[Dict[str, Any]]:
        avail = state["deliveries"]["drivers_available"]
        total = state["deliveries"]["drivers_total"]
        busy = max(0, total - avail)
        roster = []
        for i, name in enumerate(DRIVER_ROSTER):
            if i >= total:
                status = "called_out"
            elif i < busy:
                status = "delivering"
            else:
                status = "available"
            roster.append({"name": name, "status": status})
        return roster

    def get_trend(self, key: str, window: int = 6) -> Optional[Dict[str, float]]:
        """Simple linear trend (change per second) over the last `window` samples
        for a tracked metric. Used by the Predictive Agent for early warnings."""
        with self._lock:
            hist = self._history.get(key, [])
            if len(hist) < 3:
                return None
            recent = hist[-window:]
            (t0, v0), (t1, v1) = recent[0], recent[-1]
            dt = t1 - t0
            if dt <= 0:
                return None
            return {"current": v1, "slope_per_sec": (v1 - v0) / dt, "samples": len(recent)}

    def _record_history(self) -> None:
        """Must be called while holding self._lock. Snapshots tracked scalar
        metrics into bounded rolling histories for trend analysis."""
        now = time.time()
        for key, getter in _TRACKED_METRICS.items():
            try:
                value = getter(self._state)
            except Exception:
                continue
            hist = self._history.setdefault(key, [])
            hist.append((now, value))
            if len(hist) > _HISTORY_WINDOW:
                del hist[:-_HISTORY_WINDOW]

    def apply_event(self, event: Dict[str, Any]) -> None:
        """Applies a structured event dict to the world state."""
        with self._lock:
            etype = event["type"]
            s = self._state

            if etype == "order_created":
                s["orders"]["total_today"] += 1
                s["orders"]["last_order_at"] = event["timestamp"]
                s["kitchen"]["queue_length"] += 1
                for item, qty in event["consumes"].items():
                    if item in s["inventory"]:
                        s["inventory"][item]["stock"] = max(0, round(s["inventory"][item]["stock"] - qty, 2))

                price = event.get("price", 0.0)
                s["revenue"]["total_today"] = round(s["revenue"]["total_today"] + price, 2)
                if event.get("is_promo"):
                    s["revenue"]["promo_orders_today"] += 1
                cur_aov = s["revenue"]["avg_order_value"]
                s["revenue"]["avg_order_value"] = round(cur_aov * 0.85 + price * 0.15, 2)
                cur_rate = s["revenue"]["revenue_rate_per_tick"]
                s["revenue"]["revenue_rate_per_tick"] = round(cur_rate * 0.7 + price * 0.3 * event.get("orders_this_tick", 1), 2)

            elif etype == "order_completed":
                s["kitchen"]["queue_length"] = max(0, s["kitchen"]["queue_length"] - 1)

            elif etype == "prep_time_sample":
                cur = s["kitchen"]["avg_prep_time_min"]
                s["kitchen"]["avg_prep_time_min"] = round(cur * 0.7 + event["value"] * 0.3, 2)

            elif etype == "supplier_delay":
                item = event["item"]
                if item in s["inventory"]:
                    s["inventory"][item]["consumption_rate"] += event.get("extra_drain", 0)

            elif etype == "equipment_issue":
                s["kitchen"]["equipment_issue"] = event["value"]

            elif etype == "restock":
                item = event["item"]
                if item in s["inventory"]:
                    s["inventory"][item]["stock"] += event["qty"]

            elif etype == "utilization_sample":
                s["kitchen"]["station_utilization_pct"] = event["value"]

            elif etype == "revenue_rate_sample":
                cur = s["revenue"]["revenue_rate_per_tick"]
                s["revenue"]["revenue_rate_per_tick"] = round(cur * 0.6 + event["value"] * 0.4, 2)

            elif etype == "delivery_dispatched":
                s["deliveries"]["active_deliveries"] += 1
                s["deliveries"]["drivers_available"] = max(0, s["deliveries"]["drivers_available"] - 1)

            elif etype == "delivery_completed":
                s["deliveries"]["active_deliveries"] = max(0, s["deliveries"]["active_deliveries"] - 1)
                s["deliveries"]["drivers_available"] = min(
                    s["deliveries"]["drivers_total"], s["deliveries"]["drivers_available"] + 1
                )

            elif etype == "delivery_time_sample":
                cur = s["deliveries"]["avg_delivery_time_min"]
                s["deliveries"]["avg_delivery_time_min"] = round(cur * 0.7 + event["value"] * 0.3, 2)

            elif etype == "congestion_sample":
                s["deliveries"]["route_congestion_pct"] = event["value"]

            elif etype == "driver_callout":
                s["deliveries"]["drivers_total"] = max(1, s["deliveries"]["drivers_total"] - 1)
                s["deliveries"]["drivers_available"] = max(0, s["deliveries"]["drivers_available"] - 1)

            elif etype == "driver_returns":
                s["deliveries"]["drivers_total"] += 1
                s["deliveries"]["drivers_available"] += 1

            elif etype == "review_added":
                reviews = s["reviews"]["recent"]
                reviews.append({"rating": event["rating"], "text": event["text"], "timestamp": event["timestamp"]})
                s["reviews"]["recent"] = reviews[-20:]
                ratings = [r["rating"] for r in s["reviews"]["recent"]]
                s["reviews"]["avg_rating_last_20"] = round(sum(ratings) / len(ratings), 2)
                if event["rating"] <= 2:
                    s["reviews"]["complaints_today"] += 1
                if event.get("refund"):
                    s["reviews"]["refunds_today"] += 1

            elif etype == "staffing_sample":
                s["staff"]["on_shift"] = event["on_shift"]
                s["staff"]["required_for_current_load"] = event["required"]
                cur = s["staff"]["avg_workload_pct"]
                s["staff"]["avg_workload_pct"] = round(cur * 0.6 + event["workload_pct"] * 0.4)

            elif etype == "overtime_logged":
                s["staff"]["overtime_hours_today"] = round(s["staff"]["overtime_hours_today"] + event["hours"], 2)

            log = s["events_log"]
            log.append(event)
            s["events_log"] = log[-50:]  # keep it bounded
            s["last_updated"] = time.time()

    def record_tick_history(self) -> None:
        """Call exactly once per simulation tick (not per event) so trend samples
        are evenly spaced in real time -- required for get_trend() to produce a
        meaningful slope rather than noise from multiple events firing within
        the same tick."""
        with self._lock:
            self._record_history()


world_state = WorldState()

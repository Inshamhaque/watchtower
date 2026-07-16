import time
from typing import Dict, List

from backend.models import Observation

_SEVERITY_RANK = {"low": 0, "medium": 1, "high": 2}


class BaseWatcher:
    """
    Shared emission gating so a persistent anomaly doesn't spam a fresh
    Observation every single tick (every 4s by default). A given metric only
    re-fires when: it's new, its severity has escalated, or a cooldown window
    has elapsed since it last fired. This keeps the observation feed a
    meaningful signal instead of a repeated-noise firehose.
    """

    _COOLDOWN_SECONDS = 25.0

    def __init__(self):
        self._last_emitted: Dict[str, tuple] = {}  # metric_key -> (timestamp, severity)

    def _emit(self, observations: List[Observation], metric_key: str, **kwargs) -> None:
        now = time.time()
        severity = kwargs["severity"]
        last = self._last_emitted.get(metric_key)
        should_emit = (
            last is None
            or _SEVERITY_RANK.get(severity, 0) > _SEVERITY_RANK.get(last[1], 0)
            or now - last[0] >= self._COOLDOWN_SECONDS
        )
        if should_emit:
            observations.append(Observation(metric=metric_key, **kwargs))
            self._last_emitted[metric_key] = (now, severity)

    def _clear(self, metric_key: str) -> None:
        """Call when a condition returns to normal, so it fires immediately if it recurs."""
        self._last_emitted.pop(metric_key, None)


class InventoryWatcher(BaseWatcher):
    """Watches stock levels against reorder thresholds. Purely deterministic."""

    name = "Inventory"

    def check(self, state: Dict) -> List[Observation]:
        observations = []
        for item, data in state["inventory"].items():
            stock, threshold = data["stock"], data["reorder_threshold"]
            key = f"stock_level:{item}"
            if stock <= threshold:
                ratio = stock / threshold if threshold else 0
                severity = "high" if ratio <= 0.4 else "medium" if ratio <= 0.8 else "low"
                self._emit(
                    observations, key,
                    watcher=self.name, severity=severity, value=stock, expected=threshold,
                    confidence=0.95,
                    reason=f"{item.replace('_', ' ').title()} stock ({stock}{data['unit']}) is at or below "
                           f"reorder threshold ({threshold}{data['unit']}).",
                )
            else:
                self._clear(key)
        return observations


class KitchenWatcher(BaseWatcher):
    """Watches prep time, queue length, and equipment health. Purely deterministic."""

    name = "Kitchen"

    def check(self, state: Dict) -> List[Observation]:
        observations = []
        kitchen = state["kitchen"]
        baseline = kitchen["baseline_prep_time_min"]
        avg = kitchen["avg_prep_time_min"]

        if avg >= baseline * 1.4:
            deviation = (avg - baseline) / baseline
            severity = "high" if deviation >= 0.8 else "medium" if deviation >= 0.4 else "low"
            self._emit(
                observations, "average_prep_time",
                watcher=self.name, severity=severity, value=avg, expected=baseline, confidence=0.9,
                reason=f"Average prep time ({avg} min) is {round(deviation * 100)}% above baseline ({baseline} min).",
            )
        else:
            self._clear("average_prep_time")

        if kitchen["queue_length"] >= 8:
            severity = "high" if kitchen["queue_length"] >= 14 else "medium"
            self._emit(
                observations, "queue_length",
                watcher=self.name, severity=severity, value=kitchen["queue_length"], expected=4, confidence=0.85,
                reason=f"Kitchen order queue has backed up to {kitchen['queue_length']} orders.",
            )
        else:
            self._clear("queue_length")

        if kitchen["station_utilization_pct"] >= 85:
            self._emit(
                observations, "station_utilization",
                watcher=self.name, severity="medium", value=kitchen["station_utilization_pct"],
                expected=70, confidence=0.8,
                reason=f"Station utilization at {kitchen['station_utilization_pct']}%, nearing capacity.",
            )
        else:
            self._clear("station_utilization")

        if kitchen["equipment_issue"]:
            self._emit(
                observations, "equipment_status",
                watcher=self.name, severity="high", value=1, expected=0, confidence=0.99,
                reason="Kitchen equipment fault flagged by station sensors.",
            )
        else:
            self._clear("equipment_status")

        return observations


class DeliveryWatcher(BaseWatcher):
    """Watches delivery delays, driver availability, and route congestion. Deterministic."""

    name = "Delivery"

    def check(self, state: Dict) -> List[Observation]:
        observations = []
        d = state["deliveries"]
        baseline = d["baseline_delivery_time_min"]
        avg = d["avg_delivery_time_min"]

        if avg >= baseline * 1.35:
            deviation = (avg - baseline) / baseline
            severity = "high" if deviation >= 0.7 else "medium" if deviation >= 0.35 else "low"
            self._emit(
                observations, "average_delivery_time",
                watcher=self.name, severity=severity, value=avg, expected=baseline, confidence=0.88,
                reason=f"Average delivery time ({avg} min) is {round(deviation * 100)}% above baseline ({baseline} min).",
            )
        else:
            self._clear("average_delivery_time")

        if d["drivers_total"] > 0:
            availability_ratio = d["drivers_available"] / d["drivers_total"]
            if availability_ratio <= 0.4:
                severity = "high" if availability_ratio <= 0.2 else "medium"
                self._emit(
                    observations, "driver_availability",
                    watcher=self.name, severity=severity, value=d["drivers_available"],
                    expected=d["drivers_total"], confidence=0.85,
                    reason=f"Only {d['drivers_available']}/{d['drivers_total']} drivers currently available.",
                )
            else:
                self._clear("driver_availability")

        if d["route_congestion_pct"] >= 65:
            self._emit(
                observations, "route_congestion",
                watcher=self.name, severity="medium" if d["route_congestion_pct"] < 85 else "high",
                value=d["route_congestion_pct"], expected=40, confidence=0.75,
                reason=f"Route congestion at {d['route_congestion_pct']}%, above normal traffic levels.",
            )
        else:
            self._clear("route_congestion")

        return observations


class CustomerExperienceWatcher(BaseWatcher):
    """Watches reviews, complaints, and refunds. Deterministic."""

    name = "Customer Experience"

    def check(self, state: Dict) -> List[Observation]:
        observations = []
        r = state["reviews"]
        baseline = r["baseline_rating"]
        avg = r["avg_rating_last_20"]

        if len(r["recent"]) >= 3 and avg <= baseline - 0.8:
            deviation = baseline - avg
            severity = "high" if deviation >= 1.6 else "medium" if deviation >= 1.0 else "low"
            self._emit(
                observations, "average_rating",
                watcher=self.name, severity=severity, value=avg, expected=baseline, confidence=0.82,
                reason=f"Average rating over last {len(r['recent'])} reviews ({avg}) is well below baseline ({baseline}).",
            )
        else:
            self._clear("average_rating")

        if r["complaints_today"] >= 3:
            self._emit(
                observations, "complaints_today",
                watcher=self.name, severity="high" if r["complaints_today"] >= 6 else "medium",
                value=r["complaints_today"], expected=1, confidence=0.85,
                reason=f"{r['complaints_today']} customer complaints logged today, above normal levels.",
            )
        else:
            self._clear("complaints_today")

        if r["refunds_today"] >= 2:
            self._emit(
                observations, "refunds_today",
                watcher=self.name, severity="medium", value=r["refunds_today"], expected=0, confidence=0.8,
                reason=f"{r['refunds_today']} refunds issued today.",
            )
        else:
            self._clear("refunds_today")

        return observations


class SalesWatcher(BaseWatcher):
    """Watches revenue trend and average order value. Deterministic."""

    name = "Sales"

    def check(self, state: Dict) -> List[Observation]:
        observations = []
        rev = state["revenue"]
        baseline_rate = rev["baseline_revenue_rate"]
        rate = rev["revenue_rate_per_tick"]

        if baseline_rate > 0 and rate <= baseline_rate * 0.55:
            deviation = (baseline_rate - rate) / baseline_rate
            severity = "high" if deviation >= 0.75 else "medium" if deviation >= 0.5 else "low"
            self._emit(
                observations, "revenue_rate",
                watcher=self.name, severity=severity, value=rate, expected=baseline_rate, confidence=0.75,
                reason=f"Revenue per tick (${rate}) has dropped {round(deviation * 100)}% below baseline (${baseline_rate}).",
            )
        else:
            self._clear("revenue_rate")

        baseline_aov = rev["baseline_order_value"]
        if rev["avg_order_value"] <= baseline_aov * 0.7:
            self._emit(
                observations, "average_order_value",
                watcher=self.name, severity="medium", value=rev["avg_order_value"],
                expected=baseline_aov, confidence=0.7,
                reason=f"Average order value (${rev['avg_order_value']}) has dropped notably below baseline (${baseline_aov}).",
            )
        else:
            self._clear("average_order_value")

        return observations


class StaffingWatcher(BaseWatcher):
    """Watches shift staffing levels, workload, and overtime. Deterministic."""

    name = "Staffing"

    def check(self, state: Dict) -> List[Observation]:
        observations = []
        st = state["staff"]

        if st["on_shift"] < st["required_for_current_load"]:
            shortfall = st["required_for_current_load"] - st["on_shift"]
            severity = "high" if shortfall >= 3 else "medium" if shortfall >= 2 else "low"
            self._emit(
                observations, "staff_on_shift",
                watcher=self.name, severity=severity, value=st["on_shift"],
                expected=st["required_for_current_load"], confidence=0.8,
                reason=f"Only {st['on_shift']} staff on shift vs. {st['required_for_current_load']} needed for current load.",
            )
        else:
            self._clear("staff_on_shift")

        if st["avg_workload_pct"] >= 90:
            self._emit(
                observations, "avg_workload",
                watcher=self.name, severity="high" if st["avg_workload_pct"] >= 97 else "medium",
                value=st["avg_workload_pct"], expected=70, confidence=0.78,
                reason=f"Average staff workload at {st['avg_workload_pct']}%, indicating a shift close to burnout.",
            )
        else:
            self._clear("avg_workload")

        if st["overtime_hours_today"] >= 4:
            self._emit(
                observations, "overtime_hours",
                watcher=self.name, severity="medium", value=st["overtime_hours_today"], expected=0, confidence=0.8,
                reason=f"{st['overtime_hours_today']} overtime hours logged today already.",
            )
        else:
            self._clear("overtime_hours")

        return observations


inventory_watcher = InventoryWatcher()
kitchen_watcher = KitchenWatcher()
delivery_watcher = DeliveryWatcher()
customer_experience_watcher = CustomerExperienceWatcher()
sales_watcher = SalesWatcher()
staffing_watcher = StaffingWatcher()

from typing import Dict, List, Optional

from backend.models import Observation


class InventoryWatcher:
    """Watches stock levels against reorder thresholds. Purely deterministic."""

    name = "Inventory"

    def check(self, state: Dict) -> List[Observation]:
        observations = []
        for item, data in state["inventory"].items():
            stock, threshold = data["stock"], data["reorder_threshold"]
            if stock <= threshold:
                # severity scales with how far below threshold we are
                ratio = stock / threshold if threshold else 0
                severity = "high" if ratio <= 0.4 else "medium" if ratio <= 0.8 else "low"
                observations.append(Observation(
                    watcher=self.name,
                    severity=severity,
                    metric=f"stock_level:{item}",
                    value=stock,
                    expected=threshold,
                    confidence=0.95,
                    reason=f"{item.replace('_', ' ').title()} stock ({stock}{data['unit']}) is at or below "
                           f"reorder threshold ({threshold}{data['unit']}).",
                ))
        return observations


class KitchenWatcher:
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
            observations.append(Observation(
                watcher=self.name,
                severity=severity,
                metric="average_prep_time",
                value=avg,
                expected=baseline,
                confidence=0.9,
                reason=f"Average prep time ({avg} min) is {round(deviation * 100)}% above baseline ({baseline} min).",
            ))

        if kitchen["queue_length"] >= 8:
            severity = "high" if kitchen["queue_length"] >= 14 else "medium"
            observations.append(Observation(
                watcher=self.name,
                severity=severity,
                metric="queue_length",
                value=kitchen["queue_length"],
                expected=4,
                confidence=0.85,
                reason=f"Kitchen order queue has backed up to {kitchen['queue_length']} orders.",
            ))

        if kitchen["station_utilization_pct"] >= 85:
            observations.append(Observation(
                watcher=self.name,
                severity="medium",
                metric="station_utilization",
                value=kitchen["station_utilization_pct"],
                expected=70,
                confidence=0.8,
                reason=f"Station utilization at {kitchen['station_utilization_pct']}%, nearing capacity.",
            ))

        if kitchen["equipment_issue"]:
            observations.append(Observation(
                watcher=self.name,
                severity="high",
                metric="equipment_status",
                value=1,
                expected=0,
                confidence=0.99,
                reason="Kitchen equipment fault flagged by station sensors.",
            ))

        return observations


class DeliveryWatcher:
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
            observations.append(Observation(
                watcher=self.name,
                severity=severity,
                metric="average_delivery_time",
                value=avg,
                expected=baseline,
                confidence=0.88,
                reason=f"Average delivery time ({avg} min) is {round(deviation * 100)}% above baseline ({baseline} min).",
            ))

        if d["drivers_total"] > 0:
            availability_ratio = d["drivers_available"] / d["drivers_total"]
            if availability_ratio <= 0.4:
                severity = "high" if availability_ratio <= 0.2 else "medium"
                observations.append(Observation(
                    watcher=self.name,
                    severity=severity,
                    metric="driver_availability",
                    value=d["drivers_available"],
                    expected=d["drivers_total"],
                    confidence=0.85,
                    reason=f"Only {d['drivers_available']}/{d['drivers_total']} drivers currently available.",
                ))

        if d["route_congestion_pct"] >= 65:
            observations.append(Observation(
                watcher=self.name,
                severity="medium" if d["route_congestion_pct"] < 85 else "high",
                metric="route_congestion",
                value=d["route_congestion_pct"],
                expected=40,
                confidence=0.75,
                reason=f"Route congestion at {d['route_congestion_pct']}%, above normal traffic levels.",
            ))

        return observations


class CustomerExperienceWatcher:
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
            observations.append(Observation(
                watcher=self.name,
                severity=severity,
                metric="average_rating",
                value=avg,
                expected=baseline,
                confidence=0.82,
                reason=f"Average rating over last {len(r['recent'])} reviews ({avg}) is well below baseline ({baseline}).",
            ))

        if r["complaints_today"] >= 3:
            observations.append(Observation(
                watcher=self.name,
                severity="high" if r["complaints_today"] >= 6 else "medium",
                metric="complaints_today",
                value=r["complaints_today"],
                expected=1,
                confidence=0.85,
                reason=f"{r['complaints_today']} customer complaints logged today, above normal levels.",
            ))

        if r["refunds_today"] >= 2:
            observations.append(Observation(
                watcher=self.name,
                severity="medium",
                metric="refunds_today",
                value=r["refunds_today"],
                expected=0,
                confidence=0.8,
                reason=f"{r['refunds_today']} refunds issued today.",
            ))

        return observations


class SalesWatcher:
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
            observations.append(Observation(
                watcher=self.name,
                severity=severity,
                metric="revenue_rate",
                value=rate,
                expected=baseline_rate,
                confidence=0.75,
                reason=f"Revenue per tick (${rate}) has dropped {round(deviation * 100)}% below baseline (${baseline_rate}).",
            ))

        baseline_aov = rev["baseline_order_value"]
        if rev["avg_order_value"] <= baseline_aov * 0.7:
            observations.append(Observation(
                watcher=self.name,
                severity="medium",
                metric="average_order_value",
                value=rev["avg_order_value"],
                expected=baseline_aov,
                confidence=0.7,
                reason=f"Average order value (${rev['avg_order_value']}) has dropped notably below baseline (${baseline_aov}).",
            ))

        return observations


class StaffingWatcher:
    """Watches shift staffing levels, workload, and overtime. Deterministic."""

    name = "Staffing"

    def check(self, state: Dict) -> List[Observation]:
        observations = []
        st = state["staff"]

        if st["on_shift"] < st["required_for_current_load"]:
            shortfall = st["required_for_current_load"] - st["on_shift"]
            severity = "high" if shortfall >= 3 else "medium" if shortfall >= 2 else "low"
            observations.append(Observation(
                watcher=self.name,
                severity=severity,
                metric="staff_on_shift",
                value=st["on_shift"],
                expected=st["required_for_current_load"],
                confidence=0.8,
                reason=f"Only {st['on_shift']} staff on shift vs. {st['required_for_current_load']} needed for current load.",
            ))

        if st["avg_workload_pct"] >= 90:
            observations.append(Observation(
                watcher=self.name,
                severity="high" if st["avg_workload_pct"] >= 97 else "medium",
                metric="avg_workload",
                value=st["avg_workload_pct"],
                expected=70,
                confidence=0.78,
                reason=f"Average staff workload at {st['avg_workload_pct']}%, indicating a shift close to burnout.",
            ))

        if st["overtime_hours_today"] >= 4:
            observations.append(Observation(
                watcher=self.name,
                severity="medium",
                metric="overtime_hours",
                value=st["overtime_hours_today"],
                expected=0,
                confidence=0.8,
                reason=f"{st['overtime_hours_today']} overtime hours logged today already.",
            ))

        return observations


inventory_watcher = InventoryWatcher()
kitchen_watcher = KitchenWatcher()
delivery_watcher = DeliveryWatcher()
customer_experience_watcher = CustomerExperienceWatcher()
sales_watcher = SalesWatcher()
staffing_watcher = StaffingWatcher()

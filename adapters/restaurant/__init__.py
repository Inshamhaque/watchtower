"""Restaurant reference adapter.

Demonstrates how a concrete industry plugs into the generic Watchtower core:
seed a typed generic World State, map domain events onto it, declare what to
watch, and supply incident templates. Nothing here lives in ``core/``.
"""

from adapters.restaurant.entities import DRIVER_ROSTER, STAFF_ROSTER
from adapters.restaurant.handlers import EVENT_HANDLERS
from adapters.restaurant.sim_clock import period_label, rush_multiplier, sim_now
from adapters.restaurant.simulator import simulate_tick
from adapters.restaurant.specs import (CORRELATION_GROUPS, DEPARTMENTS,
                                       INCIDENT_TEMPLATES, METRIC_SPECS)
from core.adapter import DomainAdapter
from core.models import (BusinessMetrics, CustomerState, Resource, Workflow,
                         Workforce)


class RestaurantAdapter(DomainAdapter):
    name = "restaurant"
    display_name = "Restaurant Operations"

    # -- world state seeding -------------------------------------------------

    def initial_state(self) -> dict:
        return {
            "resources": {
                "chicken_breast": Resource(id="chicken_breast", name="Chicken Breast", unit="kg",
                                           level=40, reorder_threshold=10),
                "tomatoes": Resource(id="tomatoes", name="Tomatoes", unit="kg",
                                     level=30, reorder_threshold=8),
                "cheese": Resource(id="cheese", name="Cheese", unit="kg",
                                   level=25, reorder_threshold=6),
                "buns": Resource(id="buns", name="Buns", unit="pcs",
                                 level=200, reorder_threshold=40),
                "drivers": Resource(id="drivers", name="Drivers", unit="", level=4, capacity=5),
            },
            "workflows": {
                "kitchen": Workflow(id="kitchen", name="Kitchen", queue_length=2,
                                    cycle_time_min=9.5, baseline_cycle_time_min=9.5,
                                    utilization_pct=55, capacity_ok=True),
                "fulfillment": Workflow(id="fulfillment", name="Fulfillment", queue_length=1,
                                        cycle_time_min=22.0, baseline_cycle_time_min=22.0,
                                        utilization_pct=30),
            },
            "workforce": Workforce(on_duty=6, required_for_load=4, avg_utilization_pct=55),
            "business": BusinessMetrics(revenue_rate=24.0, baseline_revenue_rate=24.0,
                                        avg_order_value=12.0, baseline_order_value=12.0),
            "customer": CustomerState(satisfaction_score=4.4, baseline_satisfaction=4.4),
        }

    # -- events / simulation --------------------------------------------------

    @property
    def event_handlers(self) -> dict:
        return EVENT_HANDLERS

    def tick(self, world_state) -> list:
        return simulate_tick(world_state)

    def clock(self) -> dict:
        dt = sim_now()
        return {
            "label": dt.strftime("%a %I:%M %p"),
            "period": period_label(dt),
            "rush_multiplier": rush_multiplier(dt),
        }

    # -- watcher configuration ------------------------------------------------

    @property
    def metric_specs(self) -> list:
        return METRIC_SPECS

    @property
    def incident_templates(self) -> list:
        return INCIDENT_TEMPLATES

    @property
    def departments(self) -> list:
        return DEPARTMENTS

    @property
    def correlation_groups(self) -> list:
        return CORRELATION_GROUPS

    # -- frontend derived views ----------------------------------------------

    def augment_snapshot(self, snapshot: dict) -> dict:
        snapshot["roster_views"] = {
            "staff": self._staff_roster(snapshot["workforce"]),
            "drivers": self._driver_roster(snapshot["resources"]["drivers"]),
        }
        return snapshot

    @staticmethod
    def _staff_roster(workforce) -> list:
        on_shift = workforce.on_duty
        workload = workforce.avg_utilization_pct
        roster = []
        for i, person in enumerate(STAFF_ROSTER):
            working = i < on_shift
            roster.append({
                "name": person["name"], "role": person["role"],
                "on_shift": working, "workload_pct": workload if working else 0,
            })
        return roster

    @staticmethod
    def _driver_roster(drivers) -> list:
        avail = int(drivers.level)
        total = int(drivers.capacity)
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


restaurant_adapter = RestaurantAdapter()

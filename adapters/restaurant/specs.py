"""Restaurant adapter configuration: what to watch, how to react.

This file is where the restaurant *declares* its operational intelligence.
The thresholds, watcher labels, correlation rules, department mapping, and
deterministic incident templates live here as data — the generic core engine
reads this and does the work. A different industry only needs a new
``specs.py`` like this one.
"""

from core.models import DepartmentSpec, IncidentTemplate, MetricSpec
from core.watchers import severity_above, severity_below


# ---------------------------------------------------------------------------
# Department mapping (incident routing + frontend filters)
# ---------------------------------------------------------------------------

DEPARTMENTS = [
    DepartmentSpec(name="Kitchen", label="Kitchen"),
    DepartmentSpec(name="Inventory", label="Inventory"),
    DepartmentSpec(name="Delivery", label="Delivery"),
    DepartmentSpec(name="Customer Experience", label="Customer Support"),
    DepartmentSpec(name="Sales", label="Marketing & Sales"),
    DepartmentSpec(name="Staffing", label="Staffing"),
]

# Watcher labels whose observations should be correlated into ONE incident when
# they co-occur. Kitchen + Inventory is the flagship cross-domain signal: a
# supply shortage causing a kitchen bottleneck.
CORRELATION_GROUPS = [["Kitchen", "Inventory"]]


# ---------------------------------------------------------------------------
# Watcher specs — the single source of truth for the generic watcher engine.
# ---------------------------------------------------------------------------

def _workflow(state, wid):
    return state["workflows"][wid]


def _resource(state, rid):
    return state["resources"][rid]


METRIC_SPECS: list = [
    # -- Kitchen (Workflow + Quality) --
    MetricSpec(
        key="workflow.kitchen.cycle_time_min", capability="Workflow", watcher="Kitchen",
        label="average prep time", unit=" min", direction="up",
        value=lambda s: _workflow(s, "kitchen").cycle_time_min,
        threshold=lambda s: _workflow(s, "kitchen").baseline_cycle_time_min * 1.4,
        confidence=0.9,
        severity=lambda v, t: severity_above(v, t, high_mult=1.2857, medium_mult=1.0),
    ),
    MetricSpec(
        key="workflow.kitchen.queue_length", capability="Workflow", watcher="Kitchen",
        label="kitchen queue length", unit=" orders", direction="up",
        value=lambda s: float(_workflow(s, "kitchen").queue_length),
        threshold=lambda s: 8.0, confidence=0.85,
        severity=lambda v, t: severity_above(v, t, high_mult=1.75, medium_mult=1.0),
    ),
    MetricSpec(
        key="workflow.kitchen.utilization_pct", capability="Workflow", watcher="Kitchen",
        label="station utilization", unit="%", direction="up",
        value=lambda s: float(_workflow(s, "kitchen").utilization_pct),
        threshold=lambda s: 85.0, confidence=0.8,
        severity=lambda v, t: "medium",
    ),
    MetricSpec(
        key="workflow.kitchen.capacity_ok", capability="Quality", watcher="Kitchen",
        label="equipment health", unit="", direction="up",
        value=lambda s: 0.0 if _workflow(s, "kitchen").capacity_ok else 1.0,
        threshold=lambda s: 0.5, confidence=0.99,
        severity=lambda v, t: "high",
    ),
    # -- Inventory (Resource, absolute) --
    MetricSpec(
        key="resources.stock_level", capability="Resource", watcher="Inventory",
        label="stock level", unit="", direction="down",
        scope="resource_absolute", confidence=0.95,
        severity=lambda v, t: severity_below(v, t, high_frac=0.4, medium_frac=0.8),
    ),
    # -- Delivery (Workflow + Resource ratio) --
    MetricSpec(
        key="workflow.fulfillment.cycle_time_min", capability="Workflow", watcher="Delivery",
        label="average delivery time", unit=" min", direction="up",
        value=lambda s: _workflow(s, "fulfillment").cycle_time_min,
        threshold=lambda s: _workflow(s, "fulfillment").baseline_cycle_time_min * 1.35,
        confidence=0.88,
        severity=lambda v, t: severity_above(v, t, high_mult=1.2593, medium_mult=1.0),
    ),
    MetricSpec(
        key="resources.drivers.availability_ratio", capability="Resource", watcher="Delivery",
        label="driver availability", unit="", direction="down",
        scope="resource_ratio", ratio_threshold=0.4, resource_ids=["drivers"],
        confidence=0.85,
        severity=lambda v, t: severity_below(v, t, high_frac=0.5, medium_frac=1.0),
    ),
    MetricSpec(
        key="workflow.fulfillment.utilization_pct", capability="Workflow", watcher="Delivery",
        label="route congestion", unit="%", direction="up",
        value=lambda s: float(_workflow(s, "fulfillment").utilization_pct),
        threshold=lambda s: 65.0, confidence=0.75,
        severity=lambda v, t: severity_above(v, t, high_mult=1.3077, medium_mult=1.0),
    ),
    # -- Customer Experience --
    MetricSpec(
        key="customer.satisfaction_score", capability="Customer", watcher="Customer Experience",
        label="average rating", unit="", direction="down",
        value=lambda s: (s["customer"].satisfaction_score
                         if len(s["customer"].recent_feedback) >= 3 else None),
        threshold=lambda s: s["customer"].baseline_satisfaction - 0.8,
        confidence=0.82,
        severity=lambda v, t: "high" if v <= t - 0.8 else "medium" if v <= t - 0.2 else "low",
    ),
    MetricSpec(
        key="customer.complaints", capability="Customer", watcher="Customer Experience",
        label="customer complaints", unit="", direction="up",
        value=lambda s: float(s["customer"].complaints),
        threshold=lambda s: 3.0, confidence=0.85,
        severity=lambda v, t: severity_above(v, t, high_mult=2.0, medium_mult=1.0),
    ),
    MetricSpec(
        key="customer.refunds", capability="Customer", watcher="Customer Experience",
        label="refunds issued", unit="", direction="up",
        value=lambda s: float(s["customer"].refunds),
        threshold=lambda s: 2.0, confidence=0.8,
        severity=lambda v, t: "medium",
    ),
    # -- Sales (Business metrics) --
    MetricSpec(
        key="business.revenue_rate", capability="Business", watcher="Sales",
        label="revenue rate", unit="/tick ($)", direction="down",
        value=lambda s: s["business"].revenue_rate,
        threshold=lambda s: s["business"].baseline_revenue_rate * 0.55,
        confidence=0.75,
        severity=lambda v, t: severity_below(v, t, high_frac=0.4545, medium_frac=0.9091),
    ),
    MetricSpec(
        key="business.avg_order_value", capability="Business", watcher="Sales",
        label="average order value", unit=" ($)", direction="down",
        value=lambda s: s["business"].avg_order_value,
        threshold=lambda s: s["business"].baseline_order_value * 0.7,
        confidence=0.7,
        severity=lambda v, t: "medium",
    ),
    # -- Staffing (Workforce) --
    MetricSpec(
        key="workforce.shortfall", capability="Workforce", watcher="Staffing",
        label="staffing shortfall", unit=" staff", direction="up",
        value=lambda s: float(max(0, s["workforce"].required_for_load - s["workforce"].on_duty)),
        threshold=lambda s: 1.0, confidence=0.8,
        severity=lambda v, t: severity_above(v, t, high_mult=3.0, medium_mult=2.0),
    ),
    MetricSpec(
        key="workforce.avg_utilization_pct", capability="Workforce", watcher="Staffing",
        label="average staff workload", unit="%", direction="up",
        value=lambda s: float(s["workforce"].avg_utilization_pct),
        threshold=lambda s: 90.0, confidence=0.78,
        severity=lambda v, t: severity_above(v, t, high_mult=1.0778, medium_mult=1.0),
    ),
    MetricSpec(
        key="workforce.overtime_hours", capability="Workforce", watcher="Staffing",
        label="overtime hours", unit=" hrs", direction="up",
        value=lambda s: s["workforce"].overtime_hours,
        threshold=lambda s: 4.0, confidence=0.8,
        severity=lambda v, t: "medium",
    ),
]


# ---------------------------------------------------------------------------
# Deterministic incident templates (Supervisor fallback when no LLM is used).
# Matched by longest watcher-trigger set: a combined Kitchen+Inventory signal
# beats either individual one.
# ---------------------------------------------------------------------------

INCIDENT_TEMPLATES: list = [
    IncidentTemplate(
        trigger={"Kitchen", "Inventory"}, incident_type="Kitchen Bottleneck",
        root_cause="Inventory shortages are constraining kitchen throughput, driving prep "
                   "times and queue length above the normal operating range.",
        recommendations=["Trigger an emergency reorder for the affected inventory items.",
                         "Reassign staff to the kitchen line to clear the order queue."],
        departments=["Kitchen", "Inventory"],
    ),
    IncidentTemplate(
        trigger={"Kitchen"}, incident_type="Kitchen Slowdown",
        root_cause="Kitchen prep time, queue length, or equipment health has degraded beyond "
                   "the normal operating range.",
        recommendations=["Reassign staff to the kitchen line to clear the order queue.",
                         "Notify front-of-house to set customer expectations on wait time."],
        departments=["Kitchen"],
    ),
    IncidentTemplate(
        trigger={"Inventory"}, incident_type="Inventory Shortage",
        root_cause="One or more inventory items have dropped to or below their reorder threshold.",
        recommendations=["Trigger an emergency reorder for the affected inventory items.",
                         "Notify the kitchen to substitute or 86 low-stock menu items if needed."],
        departments=["Inventory"],
    ),
    IncidentTemplate(
        trigger={"Delivery"}, incident_type="Delivery Delay",
        root_cause="Rising delivery times, low driver availability, or route congestion are "
                   "slowing order fulfillment.",
        recommendations=["Pull in an on-call driver or temporarily reduce the delivery radius.",
                         "Proactively notify affected customers of delayed ETAs."],
        departments=["Delivery"],
    ),
    IncidentTemplate(
        trigger={"Customer Experience"}, incident_type="Customer Satisfaction Decline",
        root_cause="Recent reviews, complaints, or refunds indicate a drop in customer satisfaction.",
        recommendations=["Have a manager review and respond to recent negative reviews.",
                         "Audit recent orders for a common cause (late delivery, wrong items, "
                         "food quality)."],
        departments=["Customer Experience"],
    ),
    IncidentTemplate(
        trigger={"Sales"}, incident_type="Sales Dip",
        root_cause="Revenue rate or average order value has dropped meaningfully below baseline.",
        recommendations=["Check whether a kitchen or delivery issue is suppressing order volume.",
                         "Consider a time-boxed promotion to recover order volume."],
        departments=["Sales"],
    ),
    IncidentTemplate(
        trigger={"Staffing"}, incident_type="Staffing Shortage",
        root_cause="Staff on shift is below what's required for the current order load, risking "
                   "longer waits and burnout.",
        recommendations=["Call in on-call staff or offer a shift incentive.",
                         "Temporarily slow order intake until staffing recovers."],
        departments=["Staffing"],
    ),
]

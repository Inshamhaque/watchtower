import time
import uuid
from typing import Callable, Dict, List, Literal, Optional, Set

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# The operational message types. These flow through the pipeline and are the
# only thing the frontend sees, so their shapes are the public contract.
# ---------------------------------------------------------------------------


class Event(BaseModel):
    """A normalized operational event — the only thing that enters the World State.

    Adapters translate raw inputs (a simulator tick, a REST payload, a webhook)
    into Events; a handler registered for ``type`` mutates the World State.
    """

    type: str
    timestamp: float = Field(default_factory=time.time)
    source: str = "simulator"  # simulator | api | webhook
    payload: dict = Field(default_factory=dict)


class Observation(BaseModel):
    """A watcher's deterministic signal that a metric breached its threshold."""

    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:8])
    watcher: str
    severity: str  # "low" | "medium" | "high"
    metric: str
    value: float
    expected: float
    confidence: float
    reason: str
    timestamp: float = Field(default_factory=time.time)


class Incident(BaseModel):
    """A correlated, routed operational incident."""

    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:8])
    incident_type: str
    severity: str  # "LOW" | "MEDIUM" | "HIGH"
    confidence: float
    root_cause: str
    affected_departments: List[str]
    recommendations: List[str] = Field(default_factory=list)
    source_observation_ids: List[str] = Field(default_factory=list)
    status: str = "OPEN"  # "OPEN" | "ACKNOWLEDGED" | "RESOLVED"
    created_at: float = Field(default_factory=time.time)
    updated_at: float = Field(default_factory=time.time)


class Prediction(BaseModel):
    """A leading-indicator early warning: a metric trending toward a watcher's
    threshold but not yet across it. Distinct from an Incident, which only
    exists once a threshold has actually been breached."""

    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:8])
    watcher: str
    metric: str
    current_value: float
    threshold: float
    trend_per_tick: float
    eta_seconds: float
    confidence: float
    message: str
    timestamp: float = Field(default_factory=time.time)


# ---------------------------------------------------------------------------
# Typed generic operational concepts. These are what a World State is made of.
# The vocabulary here is deliberately industry-neutral so any domain can be
# expressed in it: a warehouse has resources (pallets) and workflows (picking);
# a hospital has resources (beds) and workflows (discharge); a cloud platform
# has resources (instances) and workflows (deploy pipelines).
# ---------------------------------------------------------------------------


class Resource(BaseModel):
    """A countable asset with a stock level and optional capacity.

    Inventory items use ``reorder_threshold``; pools like a delivery fleet use
    ``capacity`` (so availability = level / capacity).
    """

    id: str
    name: str
    unit: str
    level: float = 0.0
    capacity: Optional[float] = None
    reorder_threshold: float = 0.0
    status: str = "ok"  # ok | low | critical
    meta: dict = Field(default_factory=dict)


class Workflow(BaseModel):
    """A throughput unit with a queue, a cycle time, and utilization."""

    id: str
    name: str
    queue_length: int = 0
    cycle_time_min: float = 0.0
    baseline_cycle_time_min: float = 0.0
    utilization_pct: float = 0.0
    capacity_ok: bool = True  # equipment / health flag


class Workforce(BaseModel):
    on_duty: int = 0
    required_for_load: int = 0
    avg_utilization_pct: float = 0.0
    overtime_hours: float = 0.0


class BusinessMetrics(BaseModel):
    volume: int = 0  # orders / transactions today
    revenue_total: float = 0.0
    revenue_rate: float = 0.0
    baseline_revenue_rate: float = 0.0
    avg_order_value: float = 0.0
    baseline_order_value: float = 0.0
    promo_volume: int = 0


class CustomerState(BaseModel):
    satisfaction_score: float = 0.0
    baseline_satisfaction: float = 0.0
    complaints: int = 0
    refunds: int = 0
    recent_feedback: List[dict] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Adapter <-> core contracts. These are the declaration points that let a new
# domain plug in without touching the framework.
# ---------------------------------------------------------------------------


class MetricSpec(BaseModel):
    """Declares how to watch one operational metric.

    The core engine owns *how* to watch (threshold comparison + emission
    gating); the adapter declares *what* to watch through these specs, so a new
    industry is a new set of specs rather than new watcher code.
    """

    key: str  # stable id, also the trend-history key
    capability: str  # Workflow | Resource | Workforce | Business | Customer | Quality | ...
    watcher: str  # display label carried on Observations ("Kitchen", "Inventory", ...)
    label: str  # human label for reasons/messages ("average prep time")
    unit: str = ""
    direction: Literal["up", "down"] = "up"
    scope: Literal["scalar", "resource_absolute", "resource_ratio"] = "scalar"

    # scalar specs: getters over a state snapshot
    value: Optional[Callable] = None
    threshold: Optional[Callable] = None

    # resource-scoped specs (scope != "scalar"):
    resource_ids: Optional[List[str]] = None  # None -> all resources
    ratio_threshold: float = 0.5  # used by resource_ratio scope

    confidence: float = 0.85
    severity: Callable  # (value, threshold) -> "low" | "medium" | "high"


class IncidentTemplate(BaseModel):
    """Deterministic-fallback correlation data: given which watchers fired,
    what should the incident look like? Matched by longest watcher set."""

    trigger: Set[str]  # watcher labels that must be present
    incident_type: str
    root_cause: str
    recommendations: List[str]
    departments: List[str]


class DepartmentSpec(BaseModel):
    name: str  # API filter key (matches incident.affected_departments)
    label: str  # UI label

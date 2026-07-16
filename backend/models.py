import time
import uuid
from typing import List, Optional
from pydantic import BaseModel, Field


class Observation(BaseModel):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:8])
    watcher: str                 # "Inventory" | "Kitchen"
    severity: str                # "low" | "medium" | "high"
    metric: str
    value: float
    expected: float
    confidence: float
    reason: str
    timestamp: float = Field(default_factory=time.time)


class Incident(BaseModel):
    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:8])
    incident_type: str
    severity: str                # "LOW" | "MEDIUM" | "HIGH"
    confidence: float
    root_cause: str
    affected_departments: List[str]
    recommendations: List[str]
    source_observation_ids: List[str] = Field(default_factory=list)
    status: str = "OPEN"         # "OPEN" | "ACKNOWLEDGED" | "RESOLVED"
    created_at: float = Field(default_factory=time.time)
    updated_at: float = Field(default_factory=time.time)


class Prediction(BaseModel):
    """A leading-indicator early warning: a metric is trending toward a
    watcher's threshold but hasn't crossed it yet. Distinct from an Incident,
    which only exists once a threshold has actually been breached."""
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

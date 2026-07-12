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

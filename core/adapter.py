from abc import ABC, abstractmethod
from typing import Any, Callable, Dict, List

from core.models import DepartmentSpec, Event, IncidentTemplate, MetricSpec


class DomainAdapter(ABC):
    """The extension contract for a new operational domain.

    A new industry is a new subclass of this plus a ``tick``/ingestion source —
    no core changes. The framework supplies everything else (world state,
    watcher engine, supervisor, incident manager, routing).
    """

    name: str = "domain"  # registry key, e.g. "restaurant"
    display_name: str = "Domain"  # human label, e.g. "Restaurant Operations"

    @abstractmethod
    def initial_state(self) -> Dict[str, Any]:
        """Seed the OperationalWorldState generic sections (resources,
        workflows, workforce, business, customer)."""
        ...

    @property
    @abstractmethod
    def event_handlers(self) -> Dict[str, Callable]:
        """Map normalized event type -> handler(state, event)."""
        ...

    @abstractmethod
    def tick(self, world_state) -> List[Event]:
        """Generate this tick's events from a simulator (or return [] for
        ingestion-only adapters)."""
        ...

    @abstractmethod
    def clock(self) -> Dict[str, Any]:
        """Return {"label", "period", "multiplier"} for the dashboard header."""
        ...

    @property
    @abstractmethod
    def metric_specs(self) -> List[MetricSpec]:
        """Declare what to watch: the config that drives the generic watchers."""
        ...

    @property
    @abstractmethod
    def incident_templates(self) -> List[IncidentTemplate]:
        """Deterministic-fallback correlation data keyed by watcher sets."""
        ...

    @property
    @abstractmethod
    def departments(self) -> List[DepartmentSpec]:
        """The departments incidents can be routed to."""
        ...

    @property
    def correlation_groups(self) -> List[List[str]]:
        """Watcher labels whose observations should be correlated into one
        incident when they co-occur (e.g. Kitchen + Inventory)."""
        return []

    def augment_snapshot(self, snapshot: Dict[str, Any]) -> Dict[str, Any]:
        """Attach derived, domain-friendly views (rosters, etc.) for the
        frontend. Optional; the snapshot is passed through untouched by default."""
        return snapshot

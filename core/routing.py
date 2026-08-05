import logging
import time
from typing import Dict, List, Optional, Protocol

from core.models import Incident

logger = logging.getLogger("watchtower.routing")

_SEVERITY_RANK = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}


class Notifier(Protocol):
    """Anything that wants to be told about incidents as they flow through."""

    def notify_incident(self, incident: Incident) -> None: ...
    def notify_escalated(self, incident: Incident) -> None: ...
    def notify_resolved(self, incident: Incident) -> None: ...


class ConsoleNotifier:
    """Phase-1 notifier: writes to the module logger. (Slack arrives in Phase 2.)"""

    def notify_incident(self, incident: Incident) -> None:
        logger.info("INCIDENT [%s] %s — %s", incident.severity, incident.incident_type,
                    incident.root_cause)

    def notify_escalated(self, incident: Incident) -> None:
        logger.warning("ESCALATED [%s] %s — %s", incident.severity, incident.incident_type,
                       incident.root_cause)

    def notify_resolved(self, incident: Incident) -> None:
        logger.info("RESOLVED %s", incident.incident_type)


class IncidentManager:
    """Deterministic incident lifecycle: dedup, routing, escalation, notification.

    Deliberately does NO reasoning — the Supervisor produces the incident, and
    this manager decides what to do with it: merge duplicates into an OPEN
    incident of the same type within a dedup window, bump severity/escalate when
    a fresh correlation is worse, track ACKNOWLEDGED/RESOLVED transitions, and
    notify via the registered notifier.
    """

    def __init__(self, dedup_window_seconds: float = 45.0, max_incidents: int = 200,
                 notifier: Optional[Notifier] = None):
        self._incidents: Dict[str, Incident] = {}
        self._dedup_window = dedup_window_seconds
        self._max_incidents = max_incidents
        self._notifier: Notifier = notifier or ConsoleNotifier()

    def route(self, incident: Incident) -> Incident:
        """Store a new incident, or merge it into an open duplicate of the same type."""
        now = time.time()
        for existing in self._incidents.values():
            if (existing.incident_type == incident.incident_type
                    and existing.status == "OPEN"
                    and now - existing.created_at <= self._dedup_window):
                escalated = (_SEVERITY_RANK.get(incident.severity, 0)
                             > _SEVERITY_RANK.get(existing.severity, 0))
                existing.confidence = max(existing.confidence, incident.confidence)
                if escalated:
                    existing.severity = incident.severity
                    existing.recommendations = incident.recommendations or existing.recommendations
                existing.source_observation_ids = sorted(
                    set(existing.source_observation_ids) | set(incident.source_observation_ids))
                existing.updated_at = now
                if escalated:
                    self._notifier.notify_escalated(existing)
                return existing

        self._incidents[incident.id] = incident
        if len(self._incidents) > self._max_incidents:
            oldest_id = min(self._incidents, key=lambda k: self._incidents[k].created_at)
            del self._incidents[oldest_id]
        self._notifier.notify_incident(incident)
        return incident

    def acknowledge(self, incident_id: str) -> Optional[Incident]:
        inc = self._incidents.get(incident_id)
        if inc is not None and inc.status == "OPEN":
            inc.status = "ACKNOWLEDGED"
            inc.updated_at = time.time()
        return inc

    def resolve(self, incident_id: str) -> Optional[Incident]:
        inc = self._incidents.get(incident_id)
        if inc is not None and inc.status != "RESOLVED":
            inc.status = "RESOLVED"
            inc.updated_at = time.time()
            self._notifier.notify_resolved(inc)
        return inc

    def get(self, incident_id: str) -> Optional[Incident]:
        return self._incidents.get(incident_id)

    def list_incidents(self, limit: int = 50) -> List[Incident]:
        items = sorted(self._incidents.values(), key=lambda i: i.updated_at, reverse=True)
        return items[:limit]

"""Incident Manager: dedup, lifecycle, escalation, bounded store."""

import time

from core.models import Incident
from core.routing import IncidentManager


def _incident(incident_type="Kitchen Slowdown", severity="MEDIUM", confidence=0.8):
    return Incident(incident_type=incident_type, severity=severity, confidence=confidence,
                    root_cause="test", affected_departments=["Kitchen"])


def test_route_stores_new_incident(incident_manager):
    inc = incident_manager.route(_incident())
    assert incident_manager.get(inc.id) is inc
    assert inc.status == "OPEN"


def test_dedup_merges_within_window(incident_manager):
    first_inc = _incident()
    second_inc = _incident()
    first = incident_manager.route(first_inc)
    merged = incident_manager.route(second_inc)
    # merged into the existing open incident of the same type, not stored anew
    assert merged.id == first.id
    assert incident_manager.get(second_inc.id) is None
    assert len(incident_manager.list_incidents(limit=100)) == 1
    assert incident_manager.get(first.id).source_observation_ids == first_inc.source_observation_ids


def test_dedup_expires_after_window():
    mgr = IncidentManager(dedup_window_seconds=0.05)
    first = mgr.route(_incident())
    time.sleep(0.1)
    second = mgr.route(_incident())
    assert mgr.get(second.id) is second
    assert first.status == "OPEN"


def test_acknowledge_then_resolve(incident_manager):
    inc = incident_manager.route(_incident())
    assert incident_manager.acknowledge(inc.id).status == "ACKNOWLEDGED"
    assert incident_manager.resolve(inc.id).status == "RESOLVED"


def test_resolved_incident_is_not_dedup_target(incident_manager):
    first = incident_manager.route(_incident())
    incident_manager.resolve(first.id)
    second = incident_manager.route(_incident())
    assert incident_manager.get(second.id) is second


def test_escalation_on_higher_severity(incident_manager):
    low_inc = _incident(severity="LOW", confidence=0.5)
    high_inc = _incident(severity="HIGH", confidence=0.9)
    low = incident_manager.route(low_inc)
    incident_manager.route(high_inc)
    # merged into the existing open incident, which is now escalated
    assert incident_manager.get(high_inc.id) is None
    assert incident_manager.get(low.id).severity == "HIGH"
    assert incident_manager.get(low.id).confidence == 0.9


def test_bounded_store_evicts_oldest():
    mgr = IncidentManager(max_incidents=5, notifier=None)
    routed = [mgr.route(_incident(incident_type=f"T{i}")) for i in range(7)]
    remaining = mgr.list_incidents(limit=100)
    assert len(remaining) == 5
    # the two oldest were evicted
    assert all(inc.id not in {routed[0].id, routed[1].id} for inc in remaining)


def test_unknown_id_returns_none(incident_manager):
    assert incident_manager.acknowledge("nope") is None
    assert incident_manager.resolve("nope") is None

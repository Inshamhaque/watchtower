"""Supervisor deterministic fallback: template matching, severity/confidence."""

from core.models import Observation


def _obs(watcher, severity="medium", confidence=0.8):
    return Observation(watcher=watcher, severity=severity, metric="m",
                       value=1.0, expected=0.0, confidence=confidence, reason="test")


def test_empty_observations_produce_no_incident(supervisor):
    assert supervisor.correlate([]) is None


def test_no_active_issues_fallback(supervisor):
    # The fallback is exercised directly (as it would be on an empty/parse-fail path).
    result = supervisor._fallback_incident([])
    assert result["incident_type"] == "No Active Issues"
    assert result["severity"] == "LOW"


def test_kitchen_only_template(supervisor):
    result = supervisor._fallback_incident([_obs("Kitchen").model_dump()])
    assert result["incident_type"] == "Kitchen Slowdown"
    assert "Kitchen" in result["affected_departments"]


def test_kitchen_plus_inventory_merges_to_bottleneck(supervisor):
    obs = [_obs("Kitchen").model_dump(), _obs("Inventory").model_dump()]
    result = supervisor._fallback_incident(obs)
    assert result["incident_type"] == "Kitchen Bottleneck"
    assert set(result["affected_departments"]) == {"Kitchen", "Inventory"}


def test_severity_reflects_worst_observation(supervisor):
    obs = [_obs("Delivery", severity="low").model_dump(),
           _obs("Delivery", severity="high").model_dump()]
    result = supervisor._fallback_incident(obs)
    assert result["severity"] == "HIGH"


def test_high_severity_adds_manager_department(supervisor):
    obs = [_obs("Staffing", severity="high").model_dump()]
    result = supervisor._fallback_incident(obs)
    assert "Manager" in result["affected_departments"]


def test_unknown_combination_falls_back_to_anomaly(supervisor):
    obs = [_obs("Infrastructure", severity="medium").model_dump()]
    result = supervisor._fallback_incident(obs)
    assert result["incident_type"] == "Operational Anomaly"
    assert result["affected_departments"] == ["Infrastructure"]


def test_correlate_wraps_observation_ids(supervisor):
    o = _obs("Kitchen")
    incident = supervisor.correlate([o])
    assert incident is not None
    assert incident.source_observation_ids == [o.id]
    assert incident.incident_type == "Kitchen Slowdown"

"""Spec-driven watcher engine: breach, cooldown, escalation, recovery."""

from core.watchers import WatcherEngine, severity_above


def _spec_from(key="x", direction="up", threshold=10.0, watcher="Test",
               value=0.0, severity="low"):
    from core.models import MetricSpec
    return MetricSpec(
        key=key, capability="Workflow", watcher=watcher, label="test metric",
        direction=direction,
        value=lambda s, v=value: v,
        threshold=lambda s, t=threshold: t,
        confidence=0.9,
        severity=lambda v, t, sev=severity: sev,
    )


def test_breach_emits_observation(engine):
    engine = WatcherEngine([_spec_from(value=12.0, threshold=10.0)])
    obs = engine.check({})
    assert len(obs) == 1
    assert obs[0].watcher == "Test"
    assert obs[0].value == 12.0
    assert obs[0].expected == 10.0
    assert obs[0].severity == "low"


def test_no_breach_no_emission(engine):
    engine = WatcherEngine([_spec_from(value=5.0, threshold=10.0)])
    assert engine.check({}) == []


def test_cooldown_suppresses_repeat(engine):
    engine = WatcherEngine([_spec_from(value=12.0)], cooldown_seconds=25.0)
    assert len(engine.check({})) == 1
    assert engine.check({}) == []  # within cooldown window


def test_severity_escalation_reemits_within_cooldown(engine):
    low = _spec_from(value=12.0, severity="low")
    engine = WatcherEngine([low], cooldown_seconds=25.0)
    assert len(engine.check({})) == 1
    # now the severity function reports "high" -> must re-emit despite cooldown
    low.severity = lambda v, t: "high"
    obs = engine.check({})
    assert len(obs) == 1
    assert obs[0].severity == "high"


def test_recovery_clears_gate(engine):
    spec = _spec_from(value=12.0)
    engine = WatcherEngine([spec], cooldown_seconds=25.0)
    engine.check({})
    spec.value = lambda s: 5.0  # recovered
    assert engine.check({}) == []
    spec.value = lambda s: 12.0  # re-breaches -> fires immediately
    assert len(engine.check({})) == 1


def test_resource_absolute_scope_iterates_resources(runtime, engine):
    runtime.world_state.seed(runtime.adapter.initial_state())
    snap = runtime.world_state.snapshot()
    snap["resources"]["chicken_breast"].level = 5  # below threshold 10
    obs = engine.check(snap)
    assert any(o.metric == "resources.stock_level:chicken_breast" for o in obs)


def test_resource_ratio_scope_guards_zero_capacity(runtime, engine):
    runtime.world_state.seed(runtime.adapter.initial_state())
    snap = runtime.world_state.snapshot()
    snap["resources"]["drivers"].capacity = 0  # must not divide by zero
    obs = engine.check(snap)
    assert not any(o.metric.startswith("resources.drivers") for o in obs)


def test_severity_above_helper():
    assert severity_above(20, 10, high_mult=1.5, medium_mult=1.2) == "high"
    assert severity_above(13, 10, high_mult=1.5, medium_mult=1.2) == "medium"
    assert severity_above(11, 10, high_mult=1.5, medium_mult=1.2) == "low"

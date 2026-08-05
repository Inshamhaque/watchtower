"""PredictiveAgent: ETA math, already-breached skip, cooldown."""

import time

from core.models import MetricSpec
from core.predictions import PredictiveAgent
from core.world_state import OperationalWorldState


def _spec(direction="up"):
    return MetricSpec(
        key=f"m.{direction}", capability="Business", watcher="Sales",
        label="metric", direction=direction,
        value=lambda s: s["business"].revenue_rate,
        threshold=lambda s: 10.0, confidence=0.9,
        severity=lambda v, t: "low",
    )


def _agent(spec):
    ws = OperationalWorldState()
    # seed so the trend getter and threshold read real state
    ws.seed({"business": {"revenue_rate": 0.0}})
    ws.register_trends([spec])
    return PredictiveAgent([spec], ws, cooldown_seconds=30.0), ws


def _drive_trend(ws, spec, to_value):
    """Append trend samples moving value toward `to_value` from current, spaced
    at the real tick cadence (~4s) so slope/ETA are production-realistic."""
    state = ws.snapshot()
    cur = state["business"]["revenue_rate"]
    n = 6
    step = (to_value - cur) / n
    for i in range(1, n + 1):
        state["business"]["revenue_rate"] = cur + step * i
        with ws._lock:
            hist = ws._history.setdefault(spec.key, [])
            hist.append((time.time() + i * 4, cur + step * i))
            if len(hist) > 20:
                del hist[:-20]


def test_predicts_upward_crossing():
    agent, ws = _agent(_spec())
    _drive_trend(ws, agent._specs[0], to_value=6.0)  # heading toward 10 from below
    preds = agent.check()
    assert len(preds) == 1
    assert preds[0].threshold == 10.0
    assert preds[0].eta_seconds > 0
    assert preds[0].watcher == "Sales"


def test_already_breached_is_skipped():
    agent, ws = _agent(_spec())
    _drive_trend(ws, agent._specs[0], to_value=12.0)  # already over 10
    assert agent.check() == []


def test_trending_away_is_skipped():
    agent, ws = _agent(_spec())
    state = ws.snapshot()
    cur = state["business"]["revenue_rate"]
    # slope moving away from threshold (down), so no prediction for an "up" spec
    for i in range(1, 7):
        state["business"]["revenue_rate"] = cur - i * 0.5
        with ws._lock:
            ws._history.setdefault(agent._specs[0].key, []).append(
                (time.time() + i, cur - i * 0.5))
    assert agent.check() == []


def test_cooldown_suppresses_repeat_predictions():
    agent, ws = _agent(_spec())
    _drive_trend(ws, agent._specs[0], to_value=6.0)
    assert len(agent.check()) == 1
    # same trend, still heading up, but inside cooldown
    assert agent.check() == []


def test_eta_outside_window_is_skipped():
    agent, ws = _agent(_spec())
    state = ws.snapshot()
    cur = state["business"]["revenue_rate"]
    for i in range(1, 7):  # tiny step -> huge ETA (>90s)
        state["business"]["revenue_rate"] = cur + 0.0001 * i
        with ws._lock:
            ws._history.setdefault(agent._specs[0].key, []).append(
                (time.time() + i, cur + 0.0001 * i))
    assert agent.check() == []

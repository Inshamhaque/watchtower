"""API smoke tests via FastAPI TestClient (background loop disabled)."""

import pytest
from fastapi.testclient import TestClient

from core.api import create_app


@pytest.fixture(scope="module")
def client():
    app = create_app(start_background_loop=False, llm_enabled=False)
    with TestClient(app) as c:
        yield c


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["adapter"] == "restaurant"
    assert body["llm_enabled"] is False


def test_world_state_shape(client):
    body = client.get("/world-state").json()
    assert {"resources", "workflows", "workforce", "business", "customer", "clock"} <= set(body)
    assert body["clock"]["rush_multiplier"] >= 0


def test_departments(client):
    depts = client.get("/departments").json()
    assert {"name", "label"} <= set(depts[0])
    assert {d["name"] for d in depts} == {
        "Kitchen", "Inventory", "Delivery", "Customer Experience", "Sales", "Staffing",
    }


def test_initial_empty_feeds(client):
    assert client.get("/observations").json() == []
    assert client.get("/incidents").json() == []
    assert client.get("/predictions").json() == []


def test_ingest_event_via_post(client):
    r = client.post("/events", json={
        "type": "order_created",
        "payload": {"item": "Caesar Salad", "consumes": {"tomatoes": 0.15},
                    "price": 9.0, "is_promo": False, "orders_this_tick": 1},
    })
    assert r.status_code == 200
    assert r.json()["status"] == "accepted"
    state = client.get("/world-state").json()
    assert state["business"]["volume"] == 1


def test_ingest_unknown_event_returns_400(client):
    r = client.post("/events", json={"type": "not_a_real_event", "payload": {}})
    assert r.status_code == 400


def test_ack_and_resolve_lifecycle(client):
    # Drive one observation+incident via a direct tick on the runtime
    runtime = client.app.state.runtime
    # Force a kitchen observation to produce an incident deterministically
    snapshot = runtime.world_state.snapshot()
    snapshot["workflows"]["kitchen"].queue_length = 12
    runtime.world_state._state["workflows"]["kitchen"].queue_length = 12
    runtime.world_state.record_tick_history()
    obs = runtime.watcher_engine.check(runtime.world_state.snapshot())
    for group in runtime._group_observations(obs):
        inc = runtime.supervisor.correlate(group)
        if inc:
            runtime.incident_manager.route(inc)

    incidents = client.get("/incidents").json()
    assert incidents, "expected at least one incident after a forced queue breach"
    inc_id = incidents[0]["id"]
    assert client.post(f"/incidents/{inc_id}/ack").json()["status"] == "ACKNOWLEDGED"
    assert client.post(f"/incidents/{inc_id}/resolve").json()["status"] == "RESOLVED"


def test_ack_unknown_incident_404(client):
    assert client.post("/incidents/nope/ack").status_code == 404

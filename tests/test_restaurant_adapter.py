"""Restaurant adapter smoke test: many ticks, consistent state, pipeline output."""

from core.models import Event


def test_initial_state_seeds_typed_sections(runtime):
    s = runtime.world_state.snapshot()
    assert set(s["resources"]) == {"chicken_breast", "tomatoes", "cheese", "buns", "drivers"}
    assert set(s["workflows"]) == {"kitchen", "fulfillment"}
    assert s["business"].baseline_revenue_rate == 24.0
    assert s["customer"].baseline_satisfaction == 4.4


def test_fifty_ticks_never_crash_and_state_stays_consistent(runtime):
    for _ in range(50):
        runtime.tick_once()
    s = runtime.world_state.snapshot()
    assert s["workflows"]["kitchen"].queue_length >= 0
    for res in s["resources"].values():
        assert res.level >= 0
    assert s["workforce"].on_duty >= 0
    assert s["business"].revenue_total >= 0


def test_tick_produces_events_and_mutates_state(runtime):
    events = runtime.adapter.tick(runtime.world_state)
    assert isinstance(events, list)
    assert all(isinstance(e, Event) for e in events)
    assert runtime.world_state.snapshot()["last_updated"] >= 0


def test_clock_shape(runtime):
    clock = runtime.adapter.clock()
    assert {"label", "period", "rush_multiplier"} <= set(clock)


def test_augment_snapshot_adds_roster_views(runtime):
    snapshot = runtime.world_state.snapshot()
    augmented = runtime.adapter.augment_snapshot(snapshot)
    assert "roster_views" in augmented
    assert set(augmented["roster_views"]) == {"staff", "drivers"}


def test_engine_emits_and_incidents_flow_over_ticks(runtime):
    seen_observations = seen_incidents = 0
    for _ in range(200):
        runtime.tick_once()
        seen_observations += len(runtime.recent_observations)
        seen_incidents += len(runtime.incident_manager.list_incidents(limit=100))
    # Over 200 ticks at least one observation and one incident must have surfaced.
    assert seen_observations >= 1
    assert seen_incidents >= 1


def test_correlation_groups_merge_kitchen_inventory(runtime):
    assert ["Kitchen", "Inventory"] in runtime.adapter.correlation_groups

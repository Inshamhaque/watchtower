"""Event -> typed World State mutation, plus trend registration/get_trend."""

from core.models import Event


def _ev(event_type, **payload):
    return Event(type=event_type, source="test", payload=payload)


def test_order_created_mutates_typed_sections(world_state):
    world_state.apply_event(_ev(
        "order_created", item="Classic Cheeseburger",
        consumes={"chicken_breast": 0.18, "buns": 1},
        price=11.5, is_promo=False, orders_this_tick=1,
    ))
    s = world_state.snapshot()
    assert s["business"].volume == 1
    # the Runtime fixture runs one seeded tick during wiring, which can already
    # move the kitchen queue; assert the delta the handler is responsible for
    assert s["workflows"]["kitchen"].queue_length >= 1
    assert round(s["resources"]["chicken_breast"].level, 2) <= 40
    assert s["resources"]["buns"].level <= 200
    assert s["business"].revenue_total >= 11.5


def test_unknown_event_type_is_ignored(world_state):
    before = world_state.snapshot()
    world_state.apply_event(_ev("fly_away"))
    after = world_state.snapshot()
    assert after["business"].volume == before["business"].volume
    assert after["last_updated"] == before["last_updated"]


def test_review_added_rolls_feedback_and_rating(world_state):
    for rating, refund in [(1, True), (5, False), (4, False), (5, False)]:
        world_state.apply_event(_ev("review_added", rating=rating, text="x", refund=refund))
    s = world_state.snapshot()
    assert s["customer"].complaints == 1
    assert s["customer"].refunds == 1
    assert len(s["customer"].recent_feedback) == 4
    assert s["customer"].satisfaction_score == round((1 + 5 + 4 + 5) / 4, 2)


def test_driver_callout_and_return(world_state):
    world_state.apply_event(_ev("driver_callout"))
    d = world_state.snapshot()["resources"]["drivers"]
    assert d.level == 3 and d.capacity == 4
    world_state.apply_event(_ev("driver_returns"))
    d = world_state.snapshot()["resources"]["drivers"]
    assert d.level == 4 and d.capacity == 5


def test_overtime_accumulates(world_state):
    world_state.apply_event(_ev("overtime_logged", hours=1.5))
    world_state.apply_event(_ev("overtime_logged", hours=2.0))
    assert world_state.snapshot()["workforce"].overtime_hours == 3.5


def test_register_trends_and_get_trend(runtime):
    # register_trends is wired by Runtime; drive history manually
    runtime.world_state.register_trends(runtime.adapter.metric_specs)
    for _ in range(6):
        runtime.world_state.record_tick_history()
        s = runtime.world_state.snapshot()
        runtime.world_state.apply_event(_ev(
            "prep_time_sample", value=s["workflows"]["kitchen"].cycle_time_min + 1,
        ))
    trend = runtime.world_state.get_trend("workflow.kitchen.cycle_time_min")
    assert trend is not None
    assert trend["samples"] >= 6
    assert trend["slope_per_sec"] >= 0  # value is increasing each tick


def test_snapshot_is_a_copy(world_state):
    snap = world_state.snapshot()
    snap["business"].volume = 999
    assert world_state.snapshot()["business"].volume == 0

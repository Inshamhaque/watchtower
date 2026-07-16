import random
import time
from typing import Dict, List

from backend.entities import MENU
from backend.sim_clock import required_staff_for_load, rush_multiplier
from backend.world_state import world_state

INVENTORY_ITEMS = ["chicken_breast", "tomatoes", "cheese", "buns"]

POSITIVE_REVIEWS = [
    "Food came out fast and hot, great experience.",
    "Loved the burger, will order again.",
    "Friendly delivery driver, right on time.",
]
NEGATIVE_REVIEWS = [
    "Waited way too long for my order.",
    "Order arrived cold and late.",
    "Missing items and no one answered support.",
]

# Occasionally the sandbox drifts into one specific operational scenario so the
# demo has something interesting to show within a couple minutes, rather than
# staying purely flat and random forever. Each scenario biases a different
# subset of departments, which is what gives the Supervisor something
# meaningfully different to correlate each time.
SCENARIOS = ["kitchen_bottleneck", "delivery_delay", "customer_complaints", "sales_dip", "staffing_shortage"]
_DRIFT = {"active": False, "ticks_left": 0, "scenario": None}


def _maybe_start_drift():
    if not _DRIFT["active"] and random.random() < 0.035:
        _DRIFT["active"] = True
        _DRIFT["ticks_left"] = random.randint(7, 12)
        pool = [s for s in SCENARIOS if s != _DRIFT["scenario"]] or SCENARIOS
        _DRIFT["scenario"] = random.choice(pool)


def generate_tick() -> List[Dict]:
    """
    Called once per background tick. Produces several realistic events across
    all restaurant domains and applies them directly to the world state.
    Returns the events for logging.
    """
    events = []
    now = time.time()

    _maybe_start_drift()
    scenario = _DRIFT["scenario"] if _DRIFT["active"] else None

    # ---- Orders / Revenue -------------------------------------------------
    mult = rush_multiplier()
    base_orders = random.uniform(1, 3) * mult
    num_orders = max(0, round(base_orders))
    if scenario == "sales_dip":
        num_orders = random.randint(0, 1)
    elif scenario == "kitchen_bottleneck":
        num_orders = max(num_orders, random.randint(2, 4))

    for _ in range(num_orders):
        item = random.choice(list(MENU.keys()))
        info = MENU[item]
        is_promo = random.random() < 0.12
        price = round(info["price"] * (0.8 if is_promo else 1.0), 2)
        if scenario == "sales_dip":
            price = round(price * random.uniform(0.5, 0.8), 2)  # smaller baskets
        ev = {
            "type": "order_created", "timestamp": now, "item": item,
            "consumes": info["consumes"], "price": price, "is_promo": is_promo,
            "orders_this_tick": num_orders,
        }
        world_state.apply_event(ev)
        events.append(ev)

    if num_orders == 0:
        # revenue rate should visibly decay even on quiet ticks during a sales dip
        ev = {"type": "revenue_rate_sample", "timestamp": now, "value": random.uniform(0, 4)}
        world_state.apply_event(ev)
        events.append(ev)

    # ---- Kitchen ------------------------------------------------------------
    # In steady state, completions should roughly track order intake so the
    # queue oscillates around a stable equilibrium rather than growing forever.
    # Only during a kitchen_bottleneck drift should completions fall meaningfully
    # behind intake, causing a real, visible backup.
    current_queue = world_state.snapshot()["kitchen"]["queue_length"]
    if scenario == "kitchen_bottleneck":
        completions = min(current_queue, random.randint(0, 1))
    else:
        completions = min(current_queue, random.randint(2, 4))
    for _ in range(completions):
        ev = {"type": "order_completed", "timestamp": now}
        world_state.apply_event(ev)
        events.append(ev)

    baseline_prep = world_state.snapshot()["kitchen"]["baseline_prep_time_min"]
    if scenario == "kitchen_bottleneck":
        sample = baseline_prep + random.uniform(4, 9)
    else:
        sample = baseline_prep + random.uniform(-1.5, 1.5)
    ev = {"type": "prep_time_sample", "timestamp": now, "value": round(max(sample, 1), 2)}
    world_state.apply_event(ev)
    events.append(ev)

    util = random.randint(75, 95) if scenario == "kitchen_bottleneck" else random.randint(40, 70)
    ev = {"type": "utilization_sample", "timestamp": now, "value": util}
    world_state.apply_event(ev)
    events.append(ev)

    if scenario == "kitchen_bottleneck" and random.random() < 0.5:
        item = random.choice(INVENTORY_ITEMS)
        ev = {"type": "supplier_delay", "timestamp": now, "item": item, "extra_drain": random.uniform(0.5, 1.5)}
        world_state.apply_event(ev)
        events.append(ev)

    if scenario == "kitchen_bottleneck" and random.random() < 0.15:
        ev = {"type": "equipment_issue", "timestamp": now, "value": True}
        world_state.apply_event(ev)
        events.append(ev)
    elif scenario != "kitchen_bottleneck" and random.random() < 0.04:
        ev = {"type": "equipment_issue", "timestamp": now, "value": False}
        world_state.apply_event(ev)
        events.append(ev)

    if random.random() < (0.04 if scenario == "kitchen_bottleneck" else 0.14):
        item = random.choice(INVENTORY_ITEMS)
        ev = {"type": "restock", "timestamp": now, "item": item, "qty": random.randint(15, 40)}
        world_state.apply_event(ev)
        events.append(ev)

    # ---- Delivery -------------------------------------------------------------
    if random.random() < 0.4:
        ev = {"type": "delivery_dispatched", "timestamp": now}
        world_state.apply_event(ev)
        events.append(ev)
    if random.random() < (0.2 if scenario == "delivery_delay" else 0.4):
        ev = {"type": "delivery_completed", "timestamp": now}
        world_state.apply_event(ev)
        events.append(ev)

    baseline_delivery = world_state.snapshot()["deliveries"]["baseline_delivery_time_min"]
    if scenario == "delivery_delay":
        d_sample = baseline_delivery + random.uniform(10, 20)
    else:
        d_sample = baseline_delivery + random.uniform(-3, 3)
    ev = {"type": "delivery_time_sample", "timestamp": now, "value": round(max(d_sample, 5), 2)}
    world_state.apply_event(ev)
    events.append(ev)

    congestion = random.randint(65, 90) if scenario == "delivery_delay" else random.randint(15, 45)
    ev = {"type": "congestion_sample", "timestamp": now, "value": congestion}
    world_state.apply_event(ev)
    events.append(ev)

    if scenario == "delivery_delay" and random.random() < 0.3:
        ev = {"type": "driver_callout", "timestamp": now}
        world_state.apply_event(ev)
        events.append(ev)
    elif scenario != "delivery_delay" and random.random() < 0.25:
        state_snapshot = world_state.snapshot()
        if state_snapshot["deliveries"]["drivers_total"] < 5:
            ev = {"type": "driver_returns", "timestamp": now}
            world_state.apply_event(ev)
            events.append(ev)

    # ---- Customer Experience ---------------------------------------------------
    review_chance = 0.35 if scenario == "customer_complaints" else 0.15
    if random.random() < review_chance:
        if scenario == "customer_complaints":
            rating = random.choice([1, 1, 2, 2, 3])
            text = random.choice(NEGATIVE_REVIEWS)
            refund = random.random() < 0.4
        else:
            rating = random.choice([3, 4, 4, 5, 5, 5])
            text = random.choice(POSITIVE_REVIEWS) if rating >= 4 else random.choice(NEGATIVE_REVIEWS)
            refund = rating <= 2 and random.random() < 0.3
        ev = {"type": "review_added", "timestamp": now, "rating": rating, "text": text, "refund": refund}
        world_state.apply_event(ev)
        events.append(ev)

    # ---- Staffing -----------------------------------------------------------------
    state_snapshot = world_state.snapshot()
    queue = state_snapshot["kitchen"]["queue_length"]
    required = required_staff_for_load(mult) + (queue // 6)
    on_shift = state_snapshot["staff"]["on_shift"]
    if scenario == "staffing_shortage":
        on_shift = max(2, on_shift - random.choice([0, 1]))
        workload = random.randint(85, 100)
    else:
        # staffing gently self-corrects back toward a healthy level
        on_shift = min(7, on_shift + random.choice([0, 0, 1])) if on_shift < 6 else on_shift
        workload = random.randint(45, 75)
    ev = {"type": "staffing_sample", "timestamp": now, "on_shift": on_shift, "required": required, "workload_pct": workload}
    world_state.apply_event(ev)
    events.append(ev)

    if scenario == "staffing_shortage" and random.random() < 0.3:
        ev = {"type": "overtime_logged", "timestamp": now, "hours": round(random.uniform(0.5, 2.0), 2)}
        world_state.apply_event(ev)
        events.append(ev)

    if _DRIFT["active"]:
        _DRIFT["ticks_left"] -= 1
        if _DRIFT["ticks_left"] <= 0:
            _DRIFT["active"] = False
            _DRIFT["scenario"] = None

    return events

"""Restaurant event handlers.

Each handler mutates the *generic* OperationalWorldState sections
(resources / workflows / workforce / business / customer) based on a
restaurant-shaped Event payload. This file is the restaurant's only knowledge
of how its events become operational state.
"""


def _order_created(state, event):
    p = event.payload
    business = state["business"]
    kitchen = state["workflows"]["kitchen"]
    resources = state["resources"]

    business.volume += 1
    kitchen.queue_length += 1
    for item, qty in p["consumes"].items():
        if item in resources:
            resources[item].level = max(0, round(resources[item].level - qty, 2))

    price = p.get("price", 0.0)
    business.revenue_total = round(business.revenue_total + price, 2)
    if p.get("is_promo"):
        business.promo_volume += 1
    business.avg_order_value = round(business.avg_order_value * 0.85 + price * 0.15, 2)
    business.revenue_rate = round(
        business.revenue_rate * 0.7 + price * 0.3 * p.get("orders_this_tick", 1), 2
    )


def _order_completed(state, event):
    kitchen = state["workflows"]["kitchen"]
    kitchen.queue_length = max(0, kitchen.queue_length - 1)


def _prep_time_sample(state, event):
    kitchen = state["workflows"]["kitchen"]
    kitchen.cycle_time_min = round(kitchen.cycle_time_min * 0.7 + event.payload["value"] * 0.3, 2)


def _supplier_delay(state, event):
    item = event.payload["item"]
    if item in state["resources"]:
        res = state["resources"][item]
        res.meta["consumption_rate"] = round(res.meta.get("consumption_rate", 0.0)
                                             + event.payload.get("extra_drain", 0), 3)


def _equipment_issue(state, event):
    state["workflows"]["kitchen"].capacity_ok = event.payload["value"]


def _restock(state, event):
    item = event.payload["item"]
    if item in state["resources"]:
        state["resources"][item].level += event.payload["qty"]


def _utilization_sample(state, event):
    state["workflows"]["kitchen"].utilization_pct = event.payload["value"]


def _revenue_rate_sample(state, event):
    business = state["business"]
    business.revenue_rate = round(business.revenue_rate * 0.6 + event.payload["value"] * 0.4, 2)


def _delivery_dispatched(state, event):
    fulfillment = state["workflows"]["fulfillment"]
    drivers = state["resources"]["drivers"]
    fulfillment.queue_length += 1
    drivers.level = max(0, drivers.level - 1)


def _delivery_completed(state, event):
    fulfillment = state["workflows"]["fulfillment"]
    drivers = state["resources"]["drivers"]
    fulfillment.queue_length = max(0, fulfillment.queue_length - 1)
    drivers.level = min(drivers.capacity, drivers.level + 1)


def _delivery_time_sample(state, event):
    fulfillment = state["workflows"]["fulfillment"]
    fulfillment.cycle_time_min = round(fulfillment.cycle_time_min * 0.7
                                       + event.payload["value"] * 0.3, 2)


def _congestion_sample(state, event):
    state["workflows"]["fulfillment"].utilization_pct = event.payload["value"]


def _driver_callout(state, event):
    drivers = state["resources"]["drivers"]
    drivers.capacity = max(1, drivers.capacity - 1)
    drivers.level = max(0, drivers.level - 1)


def _driver_returns(state, event):
    drivers = state["resources"]["drivers"]
    drivers.capacity += 1
    drivers.level += 1


def _review_added(state, event):
    customer = state["customer"]
    p = event.payload
    customer.recent_feedback.append({
        "rating": p["rating"], "text": p["text"], "timestamp": event.timestamp,
    })
    customer.recent_feedback = customer.recent_feedback[-20:]
    ratings = [r["rating"] for r in customer.recent_feedback]
    customer.satisfaction_score = round(sum(ratings) / len(ratings), 2)
    if p["rating"] <= 2:
        customer.complaints += 1
    if p.get("refund"):
        customer.refunds += 1


def _staffing_sample(state, event):
    workforce = state["workforce"]
    p = event.payload
    workforce.on_duty = p["on_shift"]
    workforce.required_for_load = p["required"]
    workforce.avg_utilization_pct = round(workforce.avg_utilization_pct * 0.6
                                          + p["workload_pct"] * 0.4)


def _overtime_logged(state, event):
    workforce = state["workforce"]
    workforce.overtime_hours = round(workforce.overtime_hours + event.payload["hours"], 2)


EVENT_HANDLERS = {
    "order_created": _order_created,
    "order_completed": _order_completed,
    "prep_time_sample": _prep_time_sample,
    "supplier_delay": _supplier_delay,
    "equipment_issue": _equipment_issue,
    "restock": _restock,
    "utilization_sample": _utilization_sample,
    "revenue_rate_sample": _revenue_rate_sample,
    "delivery_dispatched": _delivery_dispatched,
    "delivery_completed": _delivery_completed,
    "delivery_time_sample": _delivery_time_sample,
    "congestion_sample": _congestion_sample,
    "driver_callout": _driver_callout,
    "driver_returns": _driver_returns,
    "review_added": _review_added,
    "staffing_sample": _staffing_sample,
    "overtime_logged": _overtime_logged,
}

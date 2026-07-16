import datetime
import time

# 1 real second = 150 sim seconds -> a full 24h sim day cycles in ~9.6 real minutes.
# Fast enough to see rush hours come and go in a demo session, slow enough to feel readable.
ACCELERATION = 150
_SIM_START_REAL = time.time()
_SIM_ANCHOR = datetime.datetime(2026, 7, 13, 8, 0, 0)  # Monday 8:00 AM, arbitrary but fixed anchor


def sim_now() -> datetime.datetime:
    elapsed_real = time.time() - _SIM_START_REAL
    elapsed_sim_seconds = elapsed_real * ACCELERATION
    return _SIM_ANCHOR + datetime.timedelta(seconds=elapsed_sim_seconds)


def period_label(dt: datetime.datetime = None) -> str:
    dt = dt or sim_now()
    hour = dt.hour + dt.minute / 60
    if 12 <= hour < 14:
        return "Lunch Rush"
    if 18 <= hour < 20.5:
        return "Dinner Rush"
    if 23 <= hour or hour < 7:
        return "Overnight"
    if 7 <= hour < 12 or 14 <= hour < 18 or 20.5 <= hour < 23:
        return "Steady"
    return "Off-Peak"


def rush_multiplier(dt: datetime.datetime = None) -> float:
    """How busy the restaurant is right now, relative to a normal hour. Feeds order
    volume and required staffing so the sandbox has a believable daily rhythm."""
    dt = dt or sim_now()
    hour = dt.hour + dt.minute / 60

    if 12 <= hour < 14:
        base = 1.8
    elif 18 <= hour < 20.5:
        base = 2.1
    elif 23 <= hour or hour < 7:
        base = 0.3
    elif 7 <= hour < 9:
        base = 0.8
    else:
        base = 1.0

    is_weekend = dt.weekday() >= 5  # Sat/Sun
    weekend_bonus = 1.3 if is_weekend else 1.0
    return round(base * weekend_bonus, 2)


def required_staff_for_load(multiplier: float) -> int:
    return max(3, round(4 * multiplier))

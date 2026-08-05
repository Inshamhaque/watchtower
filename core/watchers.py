import time
from typing import Dict, List, Tuple

from core.models import MetricSpec, Observation

_SEVERITY_RANK = {"low": 0, "medium": 1, "high": 2}

# Persistent anomalies don't spam a fresh Observation every tick: a metric only
# re-fires when it's new, its severity has escalated, or a cooldown window has
# elapsed since it last fired.
_COOLDOWN_SECONDS = 25.0


def severity_above(value: float, threshold: float, high_mult: float, medium_mult: float) -> str:
    """For 'up' metrics: breach at ``threshold``; 'medium' at ``threshold*medium_mult``;
    'high' at ``threshold*high_mult``."""
    if value >= threshold * high_mult:
        return "high"
    if value >= threshold * medium_mult:
        return "medium"
    return "low"


def severity_below(value: float, threshold: float, high_frac: float, medium_frac: float) -> str:
    """For 'down' metrics: breach at ``threshold``; 'medium' when <= ``threshold*medium_frac``;
    'high' when <= ``threshold*high_frac``."""
    if value <= threshold * high_frac:
        return "high"
    if value <= threshold * medium_frac:
        return "medium"
    return "low"


class WatcherEngine:
    """The single generic watcher implementation.

    Adapters declare *what* to watch via :class:`~core.models.MetricSpec`;
    this engine owns *how* to watch — evaluating each spec against a state
    snapshot, comparing value to threshold, and gating emission so the
    observation feed stays a meaningful signal rather than a firehose.
    """

    def __init__(self, specs: List[MetricSpec], cooldown_seconds: float = _COOLDOWN_SECONDS):
        self._specs = specs
        self._cooldown = cooldown_seconds
        self._last_emitted: Dict[str, Tuple[float, str]] = {}  # metric key -> (ts, severity)

    def _checks(self, spec: MetricSpec, state: Dict):
        """Expand one spec into concrete (key, value, threshold, reason, severity) checks.

        Scalar specs yield one check; resource-scoped specs yield one per resource
        (stock levels, availability ratios).
        """
        if spec.scope == "resource_ratio":
            out = []
            for rid, res in state["resources"].items():
                if spec.resource_ids is not None and rid not in spec.resource_ids:
                    continue
                capacity = res.capacity or 0
                value = (res.level / capacity) if capacity > 0 else 1.0
                threshold = spec.ratio_threshold
                reason = (f"{res.name} availability at {value:.2f} is at/below the "
                          f"{threshold:.2f} ratio threshold ({res.level}/{res.capacity}).")
                out.append((f"{spec.key}:{rid}", value, threshold, reason, spec.severity))
            return out

        if spec.scope == "resource_absolute":
            out = []
            for rid, res in state["resources"].items():
                if spec.resource_ids is not None and rid not in spec.resource_ids:
                    continue
                threshold = res.reorder_threshold
                if threshold <= 0:
                    continue
                reason = (f"{res.name} stock at {res.level}{res.unit} is at/below the "
                          f"{threshold}{res.unit} reorder threshold.")
                out.append((f"{spec.key}:{rid}", res.level, threshold, reason, spec.severity))
            return out

        value = spec.value(state) if spec.value else None
        if value is None:
            return []
        threshold = spec.threshold(state)
        word = "above" if spec.direction == "up" else "below"
        reason = (f"{spec.label.capitalize()} at {value}{spec.unit} is {word} the "
                  f"{threshold}{spec.unit} threshold.")
        return [(spec.key, value, threshold, reason, spec.severity)]

    def check(self, state: Dict) -> List[Observation]:
        observations: List[Observation] = []
        now = time.time()
        for spec in self._specs:
            for key, value, threshold, reason, severity_fn in self._checks(spec, state):
                breached = (
                    (value >= threshold) if spec.direction == "up" else (value <= threshold)
                )
                if not breached:
                    self._last_emitted.pop(key, None)
                    continue

                severity = severity_fn(value, threshold)
                last = self._last_emitted.get(key)
                should_emit = (
                    last is None
                    or _SEVERITY_RANK.get(severity, 0) > _SEVERITY_RANK.get(last[1], 0)
                    or now - last[0] >= self._cooldown
                )
                if should_emit:
                    observations.append(Observation(
                        watcher=spec.watcher,
                        severity=severity,
                        metric=key,
                        value=round(float(value), 2),
                        expected=round(float(threshold), 2),
                        confidence=spec.confidence,
                        reason=reason,
                    ))
                    self._last_emitted[key] = (now, severity)
        return observations

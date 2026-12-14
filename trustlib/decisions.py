"""Shared domains and outcome rules for archived and freshly collected evidence."""

import math

HARD_OUTCOMES = {"failed", "error", "incomplete", "duplicate", "unexpectedSuccess", "xpass"}
RATIOS = {"accuracy", "exact_match", "review_rate", "unsafe_route_rate", "precision", "recall", "f1", "f1_score"}
UNITS = {**dict.fromkeys(RATIOS, "ratio"), "tokens": "tokens", "input_tokens": "tokens",
         "output_tokens": "tokens", "latency_ms": "ms", "cost_usd": "usd"}


def metric_name(key):
    return key.lower().removeprefix("metrics.")


def metric_error(key, value):
    # Only reserved names carry an implicit unit. Custom names retain their declared unit.
    name = metric_name(key)
    return unit_error(value, UNITS.get(name.lower(), ""))


def extra_failures(required, outcomes):
    expected = set(required)
    return sorted((name, status) for name, status in outcomes.items()
                  if name not in expected and status in HARD_OUTCOMES)


def unit_error(value, unit):
    """Validate quantities independently of whether a particular gate passes."""
    if type(value) not in (int, float) or not math.isfinite(value):
        return "must be a finite number"
    unit = unit.strip().lower()
    maximum = {"ratio": 1, "percent": 100}.get(unit)
    if maximum is not None and not 0 <= value <= maximum:
        return f"outside [0, {maximum}]"
    if unit in {"attempts", "effects", "tokens", "reference_tokens"}:
        if value < 0 or value != int(value):
            return "must be a nonnegative integer"
    if unit in {"ms", "days", "usd", "usd/month"} and value < 0:
        return "must be nonnegative"
    return None

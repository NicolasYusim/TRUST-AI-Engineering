"""Shared batch accounting for production, verification and comparison."""

import math


def validate_batches(evidence, *, required=False):
    if "batches" not in evidence and not required:
        return
    rows, batches = evidence.get("cases"), evidence.get("batches")
    if not isinstance(rows, list) or not rows or not isinstance(batches, list) or not batches:
        raise ValueError("expected completed per-case observations and batch accounting")
    for row in rows:
        if not isinstance(row, dict) or not all(isinstance(row.get(k), str) for k in ("id", "expected", "predicted")):
            raise ValueError("invalid case observation")
    for batch in batches:
        if (not isinstance(batch, dict) or type(batch.get("latency_ms")) not in (int, float)
                or not math.isfinite(batch["latency_ms"]) or batch["latency_ms"] < 0
                or type(batch.get("attempts")) is not int or batch["attempts"] < 1):
            raise ValueError("invalid batch latency or attempt count")
        cost = batch.get("cost_usd")
        if cost is not None and (type(cost) not in (int, float) or not math.isfinite(cost) or cost < 0):
            raise ValueError("invalid batch cost")
        usage = batch.get("usage")
        if usage is not None and (not isinstance(usage, dict) or any(
                not key.strip() or type(value) is not int or value < 0 for key, value in usage.items())):
            raise ValueError("invalid batch usage")
    batch_ids = [batch.get("batch") for batch in batches]
    if (not all(type(i) is int and i >= 0 for i in batch_ids) or len(set(batch_ids)) != len(batch_ids)
            or any(type(row.get("batch")) is not int for row in rows)
            or set(batch_ids) != {row["batch"] for row in rows}):
        raise ValueError("batch accounting does not cover each observed batch exactly once")
    truth = {row["id"]: row["expected"] for row in rows}
    if len(truth) != len(rows):
        raise ValueError("duplicate case IDs")
    return rows, batches

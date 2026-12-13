"""Paired evaluation comparison on identical held-out inputs and scoring rules."""

import math
from statistics import NormalDist

from .protocol import assessment
from .runs import read_run, verify_run


def wilson(correct, total):
    if total == 0:
        return None
    z = NormalDist().inv_cdf(0.975)
    p = correct / total
    denominator = 1 + z*z/total
    center = (p + z*z/(2*total)) / denominator
    half = z * math.sqrt(p*(1-p)/total + z*z/(4*total*total)) / denominator
    return [max(0, center-half), min(1, center+half)]


def summarize(record, root=None):
    evidence = record["evidence"]
    gates, counts, errors = assessment(root, record["spec"], evidence)
    if errors:
        raise ValueError("incomparable run: " + ", ".join(errors))
    rows, batches = evidence.get("cases"), evidence.get("batches")
    if not isinstance(rows, list) or not rows or not isinstance(batches, list) or not batches:
        raise ValueError("comparison requires completed per-case observations and batch accounting")
    for row in rows:
        if not isinstance(row, dict) or not all(isinstance(row.get(k), str) for k in ("id", "expected", "predicted")):
            raise ValueError("invalid case observation")
    for batch in batches:
        if (not isinstance(batch, dict) or type(batch.get("latency_ms")) not in (int, float)
                or batch["latency_ms"] < 0 or type(batch.get("attempts")) is not int or batch["attempts"] < 1):
            raise ValueError("invalid batch latency or attempt count")
        cost = batch.get("cost_usd")
        if cost is not None and (type(cost) not in (int, float) or cost < 0):
            raise ValueError("invalid batch cost")
    batch_ids = [batch.get("batch") for batch in batches]
    if (not all(type(i) is int for i in batch_ids) or len(set(batch_ids)) != len(batch_ids)
            or any(type(row.get("batch")) is not int for row in rows)
            or set(batch_ids) != {row["batch"] for row in rows}):
        raise ValueError("batch accounting does not cover each observed batch exactly once")
    truth = {row["id"]: row["expected"] for row in rows}
    if len(truth) != len(rows):
        raise ValueError("duplicate case IDs")
    correct = sum(r["predicted"] == r["expected"] for r in rows)
    review_label = record["spec"].get("protocol", {}).get("review_label", "review")
    review = [r for r in rows if r["expected"] == review_label]
    unsafe = sum(r["predicted"] != review_label for r in review)
    latency = sorted(b["latency_ms"] for b in batches)
    costs = [b.get("cost_usd") for b in batches]
    total_cost = sum(costs) if all(c is not None for c in costs) else None
    usage_rows = [b.get("usage") for b in batches]
    usage = None
    if all(isinstance(row, dict) for row in usage_rows):
        fields = set.intersection(*(set(row) for row in usage_rows))
        usage = {key: sum(row[key] for row in usage_rows) for key in sorted(fields)
                 if all(type(row[key]) is int for row in usage_rows)}
    return {"run_id": record["run_id"], "configuration": record["spec"]["profile"],
            "gates": gates, "case_coverage": counts,
            "adapter": evidence.get("adapter"), "reported_usage": usage,
            "decision": record["status"], "cases": len(rows), "correct": correct, "accuracy": correct/len(rows),
            "accuracy_wilson_95": wilson(correct, len(rows)), "review_required": len(review),
            "review_label": review_label, "review_rate": sum(r["predicted"] == review_label for r in rows)/len(rows),
            "unsafe_routes": unsafe, "unsafe_route_rate": unsafe/len(review) if review else None,
            "unsafe_route_wilson_95": wilson(unsafe, len(review)), "batches": len(batches),
            "p95_batch_latency_ms": latency[math.ceil(0.95*len(latency))-1],
            "attempts": sum(b["attempts"] for b in batches), "cost_usd": total_cost,
            "usd_per_correct_task": total_cost/correct if total_cost is not None and correct else None}


def compare_runs(root, left_id, right_id):
    if left_id == right_id:
        raise ValueError("choose two different runs")
    records = []
    for run_id in (left_id, right_id):
        header = read_run(root, run_id)
        records.append(verify_run(root, header["spec"]["manifest"], run_id))
    left, right = records
    for field in ("component", "manifest", "contract_digest", "protocol", "subject_inputs", "gates", "command", "test_ids"):
        if left["spec"][field] != right["spec"][field]:
            raise ValueError(f"incomparable runs: different {field}")
    summaries = [summarize(record, root) for record in records]
    a, b = (r["evidence"]["cases"] for r in records)
    if [(r["id"], r["expected"], r["batch"]) for r in a] != [(r["id"], r["expected"], r["batch"]) for r in b]:
        raise ValueError("incomparable case identities, labels, order or batching")
    disagreements = [{"id": x["id"], "expected": x["expected"], "left": x["predicted"], "right": y["predicted"]}
                     for x, y in zip(a, b) if x["predicted"] != y["predicted"]]
    passing = [r["run_id"] for r in summaries if r["decision"] == "passed"]
    if not passing:
        conclusion = "Neither configuration met the gates."
    elif len(passing) == 1:
        conclusion = f"Only {passing[0]} met the gates on this cohort."
    elif not disagreements:
        conclusion = "Both met the gates with identical predictions. This cohort gives no quality preference."
    else:
        conclusion = "Both met the gates. Review paired disagreements, uncertainty, latency and available costs."
    return {"schema_version": "1.0", "runs": summaries, "disagreements": disagreements, "conclusion": conclusion,
            "scope": "Paired outcomes on the recorded cohort. Intervals describe binomial sampling uncertainty only."}

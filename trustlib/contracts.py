"""Validate saved evaluation declarations independently of execution."""

import unicodedata
from .decisions import metric_error, unit_error
from .protocol import COMPARATORS
from .schema import dotted_get
from pathlib import Path
from typing import Any


def _evaluation_contract_errors(manifest: dict[str, Any], check_observed: bool = True) -> list[str]:
    from .framework import _date_not_future
    errors: list[str] = []
    lifecycle = manifest.get("lifecycle", "active")
    if lifecycle == "active":
        for field in ("owner", "risk.reviewed_by", "resilience.owner"):
            if _identity(dotted_get(manifest, field)) in ("", "unassigned-owner", "unassigned-reviewer"):
                errors.append(f"$.{field}: active manifests require an assigned identity")
    if lifecycle == "draft":
        errors.append(
            "$.lifecycle: draft manifest cannot pass the repository gate; "
            "review the evidence and set lifecycle to active"
        )
    evaluation = manifest.get("evaluation", {})
    generation = evaluation.get("generation")
    if generation and generation["default"] not in generation["profiles"]:
        errors.append("$.evaluation.generation.default: select a declared profile")
    suite = evaluation.get("suite", {})
    errors.extend(_date_not_future(suite.get("evaluated_at"), "$.evaluation.suite.evaluated_at"))
    suite_path = suite.get("path", "")
    if suite_path and not suite_path.startswith(("tests/", "evals/")):
        errors.append(
            "$.evaluation.suite.path: suite must live under tests/ or evals/"
        )
    if suite_path and Path(suite_path).suffix not in {".py", ".json", ".jsonl"}:
        errors.append(
            "$.evaluation.suite.path: unsupported executable suite type"
        )
    evidence_path = suite.get("evidence", "")
    if evidence_path and (
        not evidence_path.startswith("case-studies/results/")
        or Path(evidence_path).suffix != ".json"
    ):
        errors.append(
            "$.evaluation.suite.evidence: result must be a JSON artifact under "
            "case-studies/results/"
        )
    command = suite.get("command", [])
    if command and command[:3] not in (["python3", "-m", "unittest"], ["python3", "-m", "pytest"]):
        errors.append(
            "$.evaluation.suite.command: only shell-free `python3 -m unittest` or `python3 -m pytest` "
            "commands are accepted"
        )
    if "-c" in command:
        errors.append("$.evaluation.suite.command: inline Python is not allowed")
    suite_test_ids = set(suite.get("test_ids", []))
    for test_id in sorted(suite_test_ids):
        if command[2:3] == ["pytest"] and "::" not in test_id:
            errors.append(f"$.evaluation.suite.test_ids: expected pytest node ID for {test_id!r}")
        if command[2:3] == ["unittest"] and "::" in test_id:
            errors.append(f"$.evaluation.suite.test_ids: expected unittest ID for {test_id!r}")

    metrics = evaluation.get("blocking_metrics", {})
    if not metrics and lifecycle != "draft":
        errors.append(
            "$.evaluation.blocking_metrics: active manifests require at least "
            "one measured blocking metric"
        )
    for metric_id, metric in metrics.items() if isinstance(metrics, dict) else ():
        if metric.get("basis") != "measured":
            errors.append(
                f"$.evaluation.blocking_metrics.{metric_id}.basis: blocking "
                "metrics must be measured"
            )
        if metric.get("evidence") != evidence_path:
            errors.append(
                f"$.evaluation.blocking_metrics.{metric_id}.evidence: must match "
                "$.evaluation.suite.evidence"
            )
        unknown_test_ids = set(metric.get("test_ids", [])) - suite_test_ids
        if unknown_test_ids:
            errors.append(
                f"$.evaluation.blocking_metrics.{metric_id}.test_ids: tests are "
                f"not declared by the suite: {sorted(unknown_test_ids)!r}"
            )
        comparator_name = metric.get("comparator")
        observed = metric.get("observed")
        threshold = metric.get("threshold")
        if (
            check_observed and comparator_name in COMPARATORS
            and isinstance(observed, (int, float))
            and not isinstance(observed, bool)
            and isinstance(threshold, (int, float))
            and not isinstance(threshold, bool)
            and not COMPARATORS[comparator_name](observed, threshold)
        ):
            errors.append(
                f"$.evaluation.blocking_metrics.{metric_id}: observed "
                f"{observed!r} does not satisfy {comparator_name} {threshold!r}"
            )

    for metric in [*metrics.values(), *evaluation["slices"]]:
        for field in ("observed", "threshold"):
            if problem := unit_error(metric[field], metric["unit"]) or metric_error(metric["result_key"], metric[field]):
                errors.append(f"$.evaluation: {metric['result_key']} {field} {problem}")
    populations = {_identity(suite["population"])}
    results = {m["result_key"] for m in metrics.values()}
    cohorts = set()
    for index, slice_metric in enumerate(evaluation.get("slices", [])):
        population = _identity(slice_metric["population"])
        result_key = slice_metric["result_key"]
        if population in populations or result_key in results:
            errors.append(f"$.evaluation.slices[{index}]: each slice needs a distinct population and result key")
        if "cohort" in slice_metric:
            identifier = _identity(slice_metric["cohort"]["id"])
            if identifier in cohorts:
                errors.append(f"$.evaluation.slices[{index}]: duplicate cohort ID")
            cohorts.add(identifier)
        populations.add(population)
        results.add(result_key)
        if slice_metric.get("evidence") != evidence_path:
            errors.append(
                f"$.evaluation.slices[{index}].evidence: must match "
                "$.evaluation.suite.evidence"
            )
        unknown_test_ids = set(slice_metric.get("test_ids", [])) - suite_test_ids
        if unknown_test_ids:
            errors.append(
                f"$.evaluation.slices[{index}].test_ids: tests are not declared "
                f"by the suite: {sorted(unknown_test_ids)!r}"
            )
        comparator_name = slice_metric.get("comparator")
        observed = slice_metric.get("observed")
        threshold = slice_metric.get("threshold")
        if (
            check_observed and comparator_name in COMPARATORS
            and isinstance(observed, (int, float))
            and not isinstance(observed, bool)
            and isinstance(threshold, (int, float))
            and not isinstance(threshold, bool)
            and not COMPARATORS[comparator_name](observed, threshold)
        ):
            errors.append(
                f"$.evaluation.slices[{index}]: observed {observed!r} does not "
                f"satisfy {comparator_name} {threshold!r}"
            )
    return errors


def _identity(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())

"""Compute the portable identity recorded by a component's evaluation procedure."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .reporting import Finding
from .schema import repository_file, sha256_file


def subject_paths(manifest: dict) -> set[str]:
    implementation = manifest["implementation"]
    return {
        *implementation["code"],
        *implementation["tests"],
        *implementation.get("dependencies", []),
        manifest["evaluation"]["suite"]["path"],
        *(item["cohort"]["path"] for item in manifest["evaluation"]["slices"] if "cohort" in item),
    }


def subject_fingerprint(manifest: dict, root: Path) -> dict:
    """Hash the declared paths and their bytes. Call when producing new evidence."""
    inputs = {}
    for relative in sorted(subject_paths(manifest)):
        path, error = repository_file(root, relative)
        if error:
            raise ValueError(f"{relative}: {error}")
        inputs[relative] = sha256_file(path)
    encoded = json.dumps(inputs, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return {"inputs": inputs, "sha256": hashlib.sha256(encoded).hexdigest()}


def fingerprint_errors(artifact: dict, component: str, current: dict, label: str) -> list[str]:
    records = artifact.get("subject_fingerprints")
    recorded = records.get(component) if isinstance(records, dict) else None
    if not isinstance(recorded, dict) or not isinstance(recorded.get("inputs"), dict):
        return [f"{label}: missing subject_fingerprint for {component}; rerun the evaluation"]
    inputs = recorded["inputs"]
    changes = sorted(
        path for path in inputs.keys() | current["inputs"].keys()
        if path not in inputs or path not in current["inputs"] or inputs[path] != current["inputs"][path]
    )
    if changes:
        return [Finding(f"{label}: stale subject_fingerprint for {component}; rerun the evaluation. "
                        f"Changed inputs: {', '.join(changes)}", "TRUST.StaleSubject",
                        "$.implementation", recorded.get("sha256"), current["sha256"])]
    if recorded.get("sha256") != current["sha256"]:
        return [f"{label}: invalid subject_fingerprint digest for {component}; rerun the evaluation"]
    return []


def check_measurements(manifest, seen):
    """A result can have several acceptance thresholds, but only one meaning."""
    evaluation = manifest["evaluation"]
    suite = evaluation["suite"]
    for metric in [*evaluation["blocking_metrics"].values(), *evaluation["slices"]]:
        identity = (Path(suite["evidence"]), metric["result_key"])
        definition = (metric["unit"], metric.get("method", "required_tests"),
                      metric.get("population", suite["population"]), metric["test_ids"],
                      suite["path"], metric["observed"], metric.get("cohort"))
        if seen.setdefault(identity, definition) != definition:
            raise ValueError(f"shared result_key {identity[1]} has inconsistent measurement definitions")


def measurement_contracts(manifest: dict, root: Path) -> dict:
    """Capture the meaning of each saved measurement at evaluation time."""
    from .datasets import suite_ids
    from .schema import strict_json

    evaluation = manifest["evaluation"]
    suite = evaluation["suite"]
    check_measurements(manifest, {})
    contracts = {}
    seen = set()
    universe = suite_ids(root, suite["path"]) if evaluation["slices"] else None
    metrics = [(f"blocking_metrics.{key}", item) for key, item in evaluation["blocking_metrics"].items()]
    metrics += [(f"slices.{s['result_key']}", s) for s in evaluation["slices"]]
    for key, metric in metrics:
        record = {name: metric[name] for name in ("result_key", "unit", "test_ids")}
        record.update(method=metric.get("method", "required_tests"),
                      population=metric.get("population", suite["population"]))
        if key.startswith("slices."):
            cohort = metric.get("cohort")
            if not cohort:
                raise ValueError(f"{key}: result 1.2 requires a slice cohort with id and path")
            path, error = repository_file(root, cohort["path"])
            if error:
                raise ValueError(f"{key}: cohort {error}")
            raw = path.read_bytes()
            try:
                text = raw.decode("utf-8")
                rows = ([strict_json(line) for line in text.splitlines() if line.strip()]
                        if path.suffix == ".jsonl" else strict_json(text))
            except (ValueError, RecursionError):
                raise ValueError(f"{key}: invalid JSON cohort") from None
            if not isinstance(rows, list) or not rows:
                raise ValueError(f"{key}: expected a nonempty array of case IDs or objects with id")
            ids = [row.get("id") if isinstance(row, dict) else row for row in rows]
            if not all(isinstance(i, str) and i.strip() for i in ids) or len(set(ids)) != len(ids):
                raise ValueError(f"{key}: expected unique case IDs")
            identity = frozenset(ids)
            if universe is not None and not identity < universe:
                raise ValueError(f"{key}: expected a proper subset of saved dataset IDs")
            if identity in seen:
                raise ValueError(f"{key}: multiple slices have the same case IDs")
            seen.add(identity)
            record.update(name=metric["name"], cohort={
                **cohort, "count": len(ids), "sha256": hashlib.sha256(raw).hexdigest(),
            })
        contracts[key] = record
    return contracts


def tests_for_file(suite: dict, path: str) -> list[str]:
    """Resolve an ID against its module, accounting for unittest discovery roots."""
    command = suite["command"]
    if command[2:3] == ["pytest"]:
        return [i for i in suite["test_ids"] if i.partition("::")[0] == path]
    base = "."
    for flag in ("-t", "--top-level-directory", "-s", "--start-directory"):
        value = next((arg[len(flag)+1:] for arg in command if arg.startswith(flag + "=")), None)
        if flag in command and command.index(flag) + 1 < len(command):
            value = command[command.index(flag) + 1]
        if value:
            base = value
            break
    try:
        module = ".".join(Path(path).relative_to(base).with_suffix("").parts)
    except ValueError:
        return []
    return [i for i in suite["test_ids"] if i.rsplit(".", 2)[0] == module]


def control_tests(manifest: dict, control: dict) -> tuple[list[str], list[str]]:
    """Return obligatory IDs and test artifacts with no corresponding ID."""
    suite = manifest["evaluation"]["suite"]
    explicit = control.get("test_ids")
    linked = set()
    missing = []
    for path in control["evidence"]:
        if path.startswith("tests/") and path.endswith(".py"):
            matches = tests_for_file(suite, path)
            if (path not in manifest["implementation"]["tests"] or not matches
                    or (explicit and not set(matches).intersection(explicit))):
                missing.append(path)
            linked.update(matches)
    return explicit or sorted(linked), missing

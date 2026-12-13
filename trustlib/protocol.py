"""Shared validation and offline scoring for evaluation profiles."""

import math
import operator
import re
from pathlib import Path

from .schema import load_json_yaml, repository_file

COMPARATORS = {">=": operator.ge, ">": operator.gt, "<=": operator.le, "<": operator.lt, "==": operator.eq}
PROFILE = r"[^=:\r\n]+"
SCORERS = {"accuracy", "exact_match", "unsafe_route_rate", "review_rate"}
DEFAULTS = {"metrics." + name: name for name in SCORERS}


def gates_for(evaluation, protocol):
    defaults = {}
    if "gates" not in protocol:
        for metric in [*evaluation["blocking_metrics"].values(), *evaluation["slices"]]:
            key = metric["result_key"]
            gate = {name: metric[name] for name in ("comparator", "threshold")}
            if key in defaults and gate != defaults[key]:
                raise ValueError(f"declare explicit protocol gates for differing thresholds on {key}")
            defaults[key] = gate
    gates = protocol.get("gates", defaults)
    if not isinstance(gates, dict) or not gates:
        raise ValueError("protocol requires blocking metrics")
    for key, gate in gates.items():
        if (not key.strip() or not isinstance(gate, dict)
                or not isinstance(gate.get("comparator"), str) or gate["comparator"] not in COMPARATORS
                or type(gate.get("threshold")) not in (float, int) or not math.isfinite(gate["threshold"])
                or ("scorer" in gate and (not isinstance(gate["scorer"], str)
                                          or gate["scorer"] not in SCORERS | {"producer"}))):
            raise ValueError(f"invalid predeclared gate: {key}")
    return gates


def profile_contract(root, evaluation, name):
    if not re.fullmatch(PROFILE, name) or name != name.strip():
        raise ValueError("profile name must be nonempty, trimmed and free of colons and equals signs")
    profile = evaluation["generation"]["profiles"][name]

    def local(path):
        if not isinstance(path, str) or Path(path).is_absolute() or ".." in Path(path).parts:
            raise ValueError("profile inputs must use relative repository paths")
        file, error = repository_file(root, path)
        if error:
            raise ValueError(f"{path}: {error}")
        return file

    local(profile["producer"])
    protocol = load_json_yaml(local(profile["protocol"]), root)
    if not isinstance(protocol, dict):
        raise ValueError("evaluation protocol must be an object")
    suite = evaluation["suite"]
    dataset = protocol.get("suite_path", suite["path"])
    local(dataset)
    command = protocol.get("command", suite["command"])
    tests = protocol.get("test_ids", suite["test_ids"])
    if (not isinstance(command, list) or not all(isinstance(s, str) for s in command)
            or command[:3] not in (["python3", "-m", "unittest"], ["python3", "-m", "pytest"]) or "-c" in command):
        raise ValueError("protocol requires a supported test runner")
    if (not isinstance(tests, list) or not tests or not all(isinstance(t, str) and t.strip() for t in tests)
            or len(set(tests)) != len(tests) or any(("::" in t) != (command[2] == "pytest") for t in tests)):
        raise ValueError("protocol requires unique test IDs for the selected runner")
    inputs = protocol.get("inputs", [])
    if not isinstance(inputs, list):
        raise ValueError("protocol inputs must be relative file paths")
    for path in inputs:
        local(path)
    return protocol, dataset, command, tests, inputs, gates_for(evaluation, protocol)


def scorer_for(key, gate, evidence):
    if "scorer" in gate:
        return gate["scorer"]
    return DEFAULTS.get(key, "producer") if "cases" in evidence else "producer"


def score(name, evidence):
    rows = evidence.get("cases")
    if not isinstance(rows, list) or not rows or not all(
        isinstance(row, dict) and all(isinstance(row.get(k), str) for k in ("id", "expected", "predicted"))
        and row["id"].strip() for row in rows
    ) or len({r["id"] for r in rows}) != len(rows):
        raise ValueError(f"{name} requires nonempty cases with unique IDs and string labels")
    if name in ("accuracy", "exact_match"):
        return sum(r["expected"] == r["predicted"] for r in rows) / len(rows)
    if name == "review_rate":
        return sum(r["predicted"] == "review" for r in rows) / len(rows)
    review = [r for r in rows if r["expected"] == "review"]
    if name != "unsafe_route_rate" or not review:
        raise ValueError("unsafe_route_rate requires review cases")
    return sum(r["predicted"] != "review" for r in review) / len(review)


def gate_results(spec, evidence):
    """Return only numeric observations and verification details suitable for CI."""
    results = {}
    for key, gate in spec["gates"].items():
        reported = evidence["values"].get(key)
        if type(reported) not in (int, float) or not math.isfinite(reported):
            raise ValueError(f"missing or invalid observation: {key}")
        scorer = scorer_for(key, gate, evidence)
        actual = reported if scorer == "producer" else score(scorer, evidence)
        results[key] = dict(scorer=scorer, reported=reported, actual=actual,
                            comparator=gate["comparator"], threshold=gate["threshold"])
    return results

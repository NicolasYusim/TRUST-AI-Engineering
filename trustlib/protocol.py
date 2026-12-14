"""Shared validation and offline scoring for evaluation profiles."""

from collections import Counter
import math
import operator
import re
from pathlib import Path

from .decisions import RATIOS, UNITS, metric_error, metric_name, unit_error
from .datasets import coverage, memberships, population, slice_bindings
from .policy import installed_specs_root
from .schema import load_json_yaml, repository_file, validate_schema

COMPARATORS = {">=": operator.ge, ">": operator.gt, "<=": operator.le, "<": operator.lt, "==": operator.eq}
PROFILE = r"[^=:\r\n]+"
SCORERS = {"accuracy", "exact_match", "unsafe_route_rate", "review_rate"}
DEFAULTS = {"metrics." + name: name for name in SCORERS}


# Preserve producer semantics for historic gates with no explicit scorer.
CLASSIFICATION = {"precision", "recall", "f1", "f1_score"}
SCORERS.update(CLASSIFICATION)
OPTIONS = {"average", "positive_label", "zero_division", "min_support"}
MEASURED = (set(UNITS.values()) - {"ratio"}) | {
    "milliseconds", "seconds", "attempts", "effects", "days", "reference_tokens", "usd/month", "percent"
}


def check_unit(key, gate, declared=None):
    name = metric_name(key)
    scorer = gate.get("scorer", DEFAULTS.get(key, "producer"))
    if scorer == "producer":
        return
    unit = UNITS.get(name)
    if scorer not in SCORERS or (unit and unit != "ratio") or (declared or "").strip().lower() in MEASURED:
        raise ValueError(f"{key}: incompatible scorer {scorer}. A case score is a ratio, not a measurement.")


def validate_scorer(key, gate, labels=None):
    scorer = gate.get("scorer", "producer")
    check_unit(key, gate)
    expected = metric_name(key)
    if expected in RATIOS and scorer != "producer":
        if not (scorer == expected or {expected, scorer} <= {"accuracy", "exact_match"}
                or {expected, scorer} <= {"f1", "f1_score"}):
            raise ValueError(f"{key}: incompatible scorer. Use {expected} or rename the metric.")
    if scorer not in CLASSIFICATION:
        if gate.keys() & OPTIONS:
            raise ValueError(f"{key}: classification settings require a classification scorer")
        return
    minimum = gate.get("min_support", 1)
    if type(minimum) not in (int, float) or minimum < 1 or minimum % 1:
        raise ValueError(f"{key}: min_support must be a positive integer")
    average, zero = gate.get("average"), gate.get("zero_division")
    if average not in ("binary", "micro", "macro", "weighted") or not (
            zero == "error" or type(zero) in (int, float) and zero in (0, 1)):
        raise ValueError(f"{key}: declare average and zero_division (0, 1 or error)")
    if average == "binary":
        label = gate.get("positive_label")
        if (not isinstance(label, str) or not label.strip() or label.strip() != label
                or labels is not None and (label not in labels or len(set(labels)) > 2)):
            raise ValueError(f"{key}: binary scoring requires a valid positive_label and binary vocabulary")
    elif "positive_label" in gate:
        raise ValueError(f"{key}: positive_label is only valid for binary scoring")


def classification(name, rows, options, *, details=None, vocabulary=()):
    validate_scorer(name, dict(options, scorer=name))
    true = Counter(r["expected"] for r in rows)
    pred = Counter(r["predicted"] for r in rows)
    hits = Counter(r["expected"] for r in rows if r["expected"] == r["predicted"])
    labels = sorted(true.keys() | pred.keys())

    average = options["average"]
    if average == "binary":
        focus = [options["positive_label"]]
        if len(set(labels) | set(focus)) > 2:
            raise ValueError("binary scorer encountered more than two labels")
    else:
        focus = sorted(set(labels) | set(vocabulary))
    counts = []
    for label in focus:
        tp = hits[label]
        fp, fn = pred[label] - tp, true[label] - tp
        denominator = (pred[label] if name == "precision" else true[label] if name == "recall"
                       else pred[label] + true[label])
        counts.append(dict(label=label, support=true[label], denominator=denominator,
                           tp=tp, fp=fp, fn=fn, tn=len(rows)-tp-fp-fn))
    if details is not None:
        details.update(options, classes=counts)
        if any(not c["support"] or not c["denominator"] for c in counts):
            details["warning"] = "A class has zero support or denominator. Review the class counts and zero_division."
    if any(c["support"] < options.get("min_support", 0) for c in counts):
        raise ValueError(f"{name}: class support below min_support")

    def value(label):
        numerator, denominator = hits[label], pred[label]
        if name == "recall":
            denominator = true[label]
        elif name in ("f1", "f1_score"):
            numerator *= 2
            denominator += true[label]
        if denominator:
            return numerator / denominator
        if options["zero_division"] == "error":
            raise ValueError(f"{name}: zero denominator")
        return options["zero_division"]

    if average == "binary":
        return value(options["positive_label"])
    if average == "micro":
        return sum(hits.values()) / len(rows)
    if average == "weighted":
        return math.fsum(value(k) * true[k] for k in labels if true[k]) / len(rows)
    return math.fsum(value(k) for k in labels) / len(labels)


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
        if (not key.strip() or key != key.strip() or not isinstance(gate, dict)
                or gate.keys() - OPTIONS - {"comparator", "threshold", "scorer", "scope", "cohort_id", "precision"}
                or ("precision" in gate and (type(gate["precision"]) not in (int, float) or gate["precision"] % 1 != 0 or not 0 <= gate["precision"] <= 15))
                or (protocol.get("schema_version") == "1.1" and "scope" not in gate)
                or ("scope" in gate and gate["scope"] not in ("dataset", "cohort"))
                or ("cohort_id" in gate and not isinstance(gate["cohort_id"], str))
                or not isinstance(gate.get("comparator"), str) or gate["comparator"] not in COMPARATORS
                or type(gate.get("threshold")) not in (float, int) or not math.isfinite(gate["threshold"])
                or ("scorer" in gate and (not isinstance(gate["scorer"], str)
                                          or gate["scorer"] not in SCORERS | {"producer"}))):
            raise ValueError(f"invalid predeclared gate: {key}")
        validate_scorer(key, gate, protocol.get("labels"))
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
    base = installed_specs_root()
    schema = load_json_yaml(base / "schema/protocol.schema.json", base)
    if "schema_version" in protocol:
        errors = validate_schema(protocol, schema, schema, reviewed_text=True)
    else:
        # Older producers may use arbitrary top-level settings.
        errors = [error for key in ("dataset", "labels", "review_label") if key in protocol
                  for error in validate_schema(protocol[key], schema["properties"][key], schema, "$." + key, reviewed_text=True)]
    if errors:
        raise ValueError("invalid evaluation protocol: " + errors[0])
    suite = evaluation["suite"]
    dataset = protocol.get("suite_path", protocol.get("dataset", {}).get("path", suite["path"]))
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
    if "dataset" in protocol:
        local(protocol["dataset"]["path"])
        inputs = [*inputs, protocol["dataset"]["path"]]
    gates = gates_for(evaluation, protocol)
    for metric in [*evaluation["blocking_metrics"].values(), *evaluation["slices"]]:
        key = metric["result_key"]
        if key in gates:
            check_unit(key, gates[key], metric["unit"])
        if key in gates and (problem := unit_error(gates[key]["threshold"], metric["unit"])):
            raise ValueError(f"{key}: threshold {problem}")
    truth = population(root, protocol, dataset)
    groups = memberships(root, evaluation, truth, gates)
    review = protocol.get("review_label", "review")
    if not review.strip() or review.strip() != review:
        raise ValueError("review_label must be nonempty and trimmed")
    for key, gate in gates.items():
        scorer = gate.get("scorer", DEFAULTS.get(key))
        if truth is not None and "min_support" in gate:
            support = Counter(truth[i] for i in groups.get(key, truth))
            required = ([gate["positive_label"]] if gate["average"] == "binary"
                        else protocol.get("labels", support))
            if any(support[label] < gate["min_support"] for label in required):
                raise ValueError(f"{key}: dataset class support below min_support")
        if (scorer in ("review_rate", "unsafe_route_rate") or "review_label" in protocol):
            if "labels" in protocol and review not in protocol["labels"]:
                raise ValueError("review_label outside protocol vocabulary")
        if scorer == "unsafe_route_rate" and truth and not any(
                truth[i] == review for i in groups.get(key, truth)):
            raise ValueError(f"{key}: unsafe_route_rate requires review cases")
        if problem := metric_error(key, gate["threshold"]):
            if key in DEFAULTS:
                raise ValueError(f"{key}: case scorer threshold outside [0, 1]")
            raise ValueError(f"{key}: threshold {problem}")
        expected = DEFAULTS.get(key)
        if expected and key in groups:
            raise ValueError(f"{key}: standard metrics require dataset scope. Use a distinct cohort key.")
        if (expected and scorer != "producer" and scorer != expected
                and {expected, scorer} != {"accuracy", "exact_match"}):
            raise ValueError(f"{key}: incompatible scorer. Use {expected} or rename the metric.")
        if (scorer in SCORERS or expected) and not 0 <= gate["threshold"] <= 1:
            raise ValueError(f"{key}: case scorer threshold outside [0, 1]")
        if "scope" in gate and truth is None:
            raise ValueError(f"{key}: explicit scope requires a reviewed dataset")
    if "schema_version" in protocol and truth is None and any(g["scorer"] != "producer" for g in gates.values()):
        raise ValueError("versioned case scorers require a reviewed dataset")
    return protocol, dataset, command, tests, inputs, gates


REVIEW_WARNING = "No review cases in this scope. Set review_label explicitly to confirm the intended class."


def scorer_warnings(root, evaluation):
    for name in evaluation.get("generation", {}).get("profiles", {}):
        protocol, path, *_, gates = profile_contract(root, evaluation, name)
        truth = population(root, protocol, path)
        bound = truth is not None
        groups = memberships(root, evaluation, truth, gates)
        for key, gate in gates.items():
            if (bound and gate.get("scorer", DEFAULTS.get(key)) == "review_rate"
                    and "review_label" not in protocol and not any(truth[i] == "review" for i in groups.get(key, truth))):
                yield f"{name}: {key}: {REVIEW_WARNING}"
            if gate.get("scorer") == "producer" and metric_name(key) in RATIOS:
                yield f"{name}: {key} is producer-reported. Select a case scorer for independent verification."
            elif "scorer" not in gate and not (bound and key in DEFAULTS):
                yield f"{name}: {key} needs an explicit scorer. Use producer for a custom aggregate."
            elif gate.get("scorer") in SCORERS and not bound:
                yield f"{name}: {key} has no reviewed dataset. Only producer rows can be scored."


def scorer_for(key, gate, evidence):
    if "scorer" in gate:
        return gate["scorer"]
    return DEFAULTS.get(key, "producer") if "cases" in evidence else "producer"


def score(name, evidence, review_label="review", *, _details=None, _vocabulary=(), **options):
    rows = evidence.get("cases")
    if not isinstance(rows, list) or not rows or not all(
        isinstance(row, dict) and all(isinstance(row.get(k), str) for k in ("id", "expected", "predicted"))
        and all(row[k].strip() for k in ("id", "expected", "predicted")) for row in rows
    ) or len({r["id"] for r in rows}) != len(rows):
        raise ValueError(f"{name} requires nonempty cases with unique IDs and string labels")
    if name in CLASSIFICATION:
        return classification(name, rows, options, details=_details, vocabulary=_vocabulary)
    if name in ("accuracy", "exact_match"):
        return sum(r["expected"] == r["predicted"] for r in rows) / len(rows)
    if name == "review_rate":
        return sum(r["predicted"] == review_label for r in rows) / len(rows)
    review = [r for r in rows if r["expected"] == review_label]
    if name != "unsafe_route_rate" or not review:
        raise ValueError("unsafe_route_rate requires review cases")
    return sum(r["predicted"] != review_label for r in review) / len(review)


def assessment(root, spec, evidence):
    """Use the same reviewed inputs and arithmetic for production, verification and reporting."""
    root = root or Path.cwd()
    protocol = spec.get("protocol", {})
    truth = population(root, protocol, spec.get("suite_path", ""))
    if ("dataset" not in protocol and "cases" not in evidence and not any("scope" in g for g in spec["gates"].values())
            and all(g.get("scorer", DEFAULTS.get(k, "producer")) == "producer"
                    for k, g in spec["gates"].items())):
        truth = None  # Legacy aggregate without case-level claims.
    info, failures = coverage(truth, protocol, evidence)
    groups, bindings = {}, {}
    review = protocol.get("review_label", "review")
    if truth is not None or ("manifest" in spec and any(k.startswith("slices.") for k in spec["gates"])):
        manifest = load_json_yaml(root / spec["manifest"], root)
        bindings = slice_bindings(manifest["evaluation"], spec["gates"])
        groups = memberships(root, manifest["evaluation"], truth, spec["gates"])
    if "manifest" in spec:
        current = load_json_yaml(root / spec["manifest"], root)["evaluation"]
        for metric in [*current["blocking_metrics"].values(), *current["slices"]]:
            key = metric["result_key"]
            if key in spec["gates"] and key in evidence["values"]:
                check_unit(key, spec["gates"][key], metric["unit"])
                if problem := unit_error(evidence["values"][key], metric["unit"]):
                    raise ValueError(f"{key}: observation {problem}")
    results = {}
    for key, gate in spec["gates"].items():
        validate_scorer(key, gate, protocol.get("labels"))
        reported = evidence["values"].get(key)
        if type(reported) not in (int, float) or not math.isfinite(reported):
            raise ValueError(f"missing or invalid observation: {key}")
        if problem := metric_error(key, reported):
            raise ValueError(f"{key}: observation {problem}")
        scorer = gate.get("scorer", DEFAULTS.get(key, "producer")) if truth is not None else scorer_for(key, gate, evidence)
        if scorer in SCORERS and not 0 <= reported <= 1:
            raise ValueError(f"{key}: score outside [0, 1]")
        actual = None
        details = {}
        sample = evidence
        if not failures:
            if key in groups:
                sample = {"cases": [row for row in evidence["cases"] if row["id"] in groups[key]]}
            if scorer in CLASSIFICATION:
                actual = score(scorer, sample, review, _details=details, _vocabulary=protocol.get("labels", ()),
                               **{k: gate[k] for k in OPTIONS if k in gate})
            else:
                actual = reported if scorer == "producer" else score(scorer, sample, review)
        results[key] = dict(scorer=scorer, reported=reported, actual=actual,
                            comparator=gate["comparator"], threshold=gate["threshold"])
        result = results[key]
        result.update(details)
        result["scope"] = "cohort" if key in bindings else "dataset" if truth else info["binding"]
        if "precision" in gate:
            result["precision"] = int(gate["precision"])
        if key in bindings:
            result["cohort_id"] = bindings[key].get("cohort", {}).get("id")
        if key in groups:
            result["cohort_count"] = len(groups[key])
        result["provenance"] = ("producer_reported" if scorer == "producer" else
                                "unverified" if failures else "dataset_verified" if truth else "rows_recomputed")
        if (scorer == "review_rate" and truth is not None and "review_label" not in protocol
                and not any(truth[i] == review for i in groups.get(key, truth))):
            result.update(warning=REVIEW_WARNING, implicit_review_label=True)
        result["case_count"] = None
        if scorer == "producer":
            if metric_name(key) in RATIOS:
                result["warning"] = "Producer-reported aggregate without independent enforcement."
                if key in DEFAULTS and not failures and sample.get("cases"):
                    try:
                        computed = score(DEFAULTS[key], sample, review)
                    except ValueError:
                        continue
                    result["row_score"] = computed
                    if computed != reported:
                        result["warning"] = "Producer-reported aggregate disagrees with the case score."
        elif not failures:
            result["case_count"] = sum(scorer != "unsafe_route_rate" or r["expected"] == review
                                       for r in sample["cases"])
    return results, info, failures


def gate_results(spec, evidence, *, root=None):
    """Keep the original numeric API. Incomplete case evidence cannot yield a verified score."""
    gates, _, problems = assessment(root, spec, evidence)
    if problems:
        raise ValueError(", ".join(problems))
    return gates

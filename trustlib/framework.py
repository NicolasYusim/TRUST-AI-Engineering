from __future__ import annotations

import datetime as dt
import json
import math
import os
import re
import subprocess
import unicodedata
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

from .reporting import Finding, runner_detail
from .policy import SPEC_FILES, check_config, load_policy, spec_root, validate_policy, same_setting
from .evidence import (
    check_measurements, control_tests, fingerprint_errors, measurement_contracts, subject_fingerprint, subject_paths,
    tests_for_file,
)
from .protocol import COMPARATORS, profile_contract, unit_error
from .workspace import check_inventory
from .schema import (
    check_schema_keywords,
    dotted_get,
    load_json_yaml,
    relative_label,
    repository_file,
    sha256_file,
    strict_json,
    validate_schema,
)


ROOT = Path(__file__).resolve().parents[1]
TODAY = dt.date.today

PRINCIPLE_DOCS = {
    "T1": [
        "README.md",
        "PRINCIPLES.md",
        "principles/T1-traceability.md",
        "code-review/traceability-checklist.md",
    ],
    "R": [
        "README.md",
        "PRINCIPLES.md",
        "principles/R-resilience.md",
        "code-review/resilience-checklist.md",
    ],
    "U": [
        "README.md",
        "PRINCIPLES.md",
        "principles/U-unit-economics.md",
        "code-review/unit-economics-checklist.md",
    ],
    "S": [
        "README.md",
        "PRINCIPLES.md",
        "principles/S-state-structure.md",
        "code-review/state-structure-checklist.md",
    ],
    "T2": [
        "README.md",
        "PRINCIPLES.md",
        "principles/T2-testability.md",
        "code-review/testability-checklist.md",
    ],
}

PRINCIPLE_CONTROLS = {
    "T1": (
        "traceability.prompt_versioning",
        "traceability.input_provenance",
        "traceability.source_provenance",
        "traceability.tool_event_logging",
    ),
    "R": (
        "resilience.bounded_recovery",
        "resilience.service_objective",
    ),
    "U": (
        "utility.expected_benefit",
        "utility.resource_bounds",
    ),
    "S": (
        "authority.confirmation",
        "authority.idempotency",
        "authority.transaction_or_compensation",
        "authority.independent_approval",
        "security.sandbox",
    ),
    "T2": (
        "evaluation.uncertainty_control",
        "evaluation.slice_analysis",
        "evaluation.oversight",
    ),
}

OVERLAY_CONTROLS = (
    "security.threat_model",
    "security.secrets",
    "security.audit",
    "operations.alerts",
    "operations.runbook",
)

ALL_CONTROL_PATHS = tuple(
    dict.fromkeys(
        control
        for controls in (*PRINCIPLE_CONTROLS.values(), OVERLAY_CONTROLS)
        for control in controls
    )
)

SETTING_UNITS = {
    "data.retention_days": "days",
    "authority.max_effects": "effects",
    "resilience.timeout_ms": "ms",
    "resilience.max_attempts": "attempts",
    "utility.latency_slo_ms": "ms",
    "utility.monthly_budget_usd": "USD/month",
    "utility.output_token_limit": "reference_tokens",
}

CONTROL_DOCUMENT_PREFIXES = {
    "security.threat_model": "docs/threat-models/",
    "operations.runbook": "docs/runbooks/",
}


def _load_repository_specs(
    root: Path,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    check_config(root)
    specs_root = spec_root(root)
    schema_file, exception_file, policy_file = (specs_root / name for name in SPEC_FILES)
    schema = load_json_yaml(schema_file, root)
    exception_schema = load_json_yaml(exception_file, root)
    for path, document, mandatory in (
        (schema_file, schema, {"component", "risk", "owner", "evaluation", "implementation"}),
        (exception_file, exception_schema, {"component", "control", "created", "expires", "approver", "owner"}),
    ):
        if (not isinstance(document, dict) or document.get("type") != "object"
                or not isinstance(document.get("required"), list)
                or not isinstance(document.get("properties"), dict)
                or not mandatory.issubset(document["required"])
                or not mandatory.issubset(document["properties"])):
            raise ValueError(f"{relative_label(path, root)}: invalid project schema")
    for document in (schema, exception_schema):
        check_schema_keywords(document)
    policy = load_policy(policy_file, root)
    validate_policy(policy, ALL_CONTROL_PATHS)
    return schema, policy, exception_schema


def _date_not_future(raw: str, path: str) -> list[str]:
    try:
        value = dt.date.fromisoformat(raw)
    except (TypeError, ValueError):
        return [f"{path}: expected an ISO date"]
    if value > TODAY():
        return [f"{path}: date is in the future"]
    return []


def _control_entries(
    manifest: dict[str, Any],
) -> list[tuple[str, dict[str, Any]]]:
    entries: list[tuple[str, dict[str, Any]]] = []
    for path in ALL_CONTROL_PATHS:
        try:
            value = dotted_get(manifest, path)
        except KeyError:
            continue
        if isinstance(value, dict):
            entries.append((path, value))
    return entries


def _saved_suite(path, root, manifest):
    """Extend saved tests without mutating a generation contract pinned by archived runs."""
    source = path.with_name("saved-suite.json")
    if not source.is_file():
        return
    relative = relative_label(source, root)
    file, error = repository_file(root, relative)
    if error:
        raise ValueError("invalid saved-suite.json path")
    extra = load_json_yaml(file, root)
    if (not isinstance(extra, dict) or set(extra) - {"dependencies"} != {"tests", "test_ids", "command"}
            or any(not isinstance(items, list) or not items or not all(isinstance(i, str) and i.strip()
                   for i in items) for items in extra.values())
            or any(not name.endswith(".py") or Path(name).is_absolute() or ".." in Path(name).parts
                   for name in extra["tests"] + extra.get("dependencies", []))):
        raise ValueError("invalid saved-suite.json extension")
    implementation = manifest["implementation"]
    implementation["tests"].extend(extra["tests"])
    implementation.setdefault("dependencies", []).extend([relative, *extra.get("dependencies", [])])
    suite = manifest["evaluation"]["suite"]
    suite["command"] = extra["command"]
    suite["test_ids"].extend(extra["test_ids"])
    if len(set(suite["test_ids"])) != len(suite["test_ids"]):
        raise ValueError("duplicate saved test ID")


def _bind_saved_tests(path, root, manifest):
    """Allow a reviewed mapping for a manifest pinned by archived generation runs."""
    file = path.with_name("control-tests.json")
    if not file.is_file():
        return
    source, error = repository_file(root, relative_label(file, root))
    if error:
        raise ValueError("invalid control-tests.json path")
    mapping = load_json_yaml(source, root)
    if not isinstance(mapping, dict) or not mapping:
        raise ValueError("control-tests.json requires a mapping from control paths to test IDs")
    controls = dict(_control_entries(manifest))
    for key, ids in mapping.items():
        control = controls.get(key)
        if (not control or control["status"] != "enforced" or "test_ids" in control
                or not isinstance(ids, list) or not ids or not all(isinstance(i, str) and i.strip() for i in ids)
                or len(ids) != len(set(ids))):
            raise ValueError(f"control-tests.json: invalid or conflicting binding for {key}")
        control["test_ids"] = ids


def _bindings(manifest):
    for key, control in _control_entries(manifest):
        if control["status"] == "enforced":
            ids = control_tests(manifest, control)[0]
            mode = "explicit" if "test_ids" in control else "inferred" if ids else "artifact_only"
            yield key, ids, mode


def _control_semantic_errors(manifest: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    declared_exceptions = set(manifest.get("exceptions", []))
    referenced_exceptions: set[str] = set()

    for path, control in _control_entries(manifest):
        status = control.get("status")
        evidence = control.get("evidence", [])
        exception_id = control.get("exception_id")
        if status != "enforced" and "test_ids" in control:
            errors.append(f"$.{path}: only enforced controls can claim tests")
        if status == "enforced":
            ids, missing = control_tests(manifest, control)
            if set(ids) - set(manifest["evaluation"]["suite"]["test_ids"]):
                errors.append(f"$.{path}.test_ids: control tests must be required by the suite")
            for file in missing:
                errors.append(f"$.{path}.evidence: {file} has no required test ID for this control")
            if not evidence:
                errors.append(f"$.{path}: enforced control requires evidence")
            if exception_id:
                errors.append(
                    f"$.{path}: enforced control must not declare exception_id"
                )
        elif status == "not_applicable":
            if evidence:
                errors.append(
                    f"$.{path}: not_applicable control must not claim evidence"
                )
            if exception_id:
                errors.append(
                    f"$.{path}: not_applicable control must not declare exception_id"
                )
        elif status == "unsupported":
            if evidence:
                errors.append(
                    f"$.{path}: unsupported control must not claim evidence"
                )
            if exception_id:
                errors.append(
                    f"$.{path}: unsupported control must not declare exception_id"
                )
            errors.append(
                f"$.{path}.status: unsupported control requires evidence, "
                "a permitted not_applicable rationale, or an approved exception"
            )
        elif status == "exception":
            if not exception_id:
                errors.append(f"$.{path}: exception status requires exception_id")
            else:
                referenced_exceptions.add(exception_id)
                if exception_id not in declared_exceptions:
                    errors.append(
                        f"$.{path}: exception_id {exception_id!r} is not listed in $.exceptions"
                    )

    for exception_id in sorted(declared_exceptions - referenced_exceptions):
        errors.append(
            f"$.exceptions: {exception_id!r} is not referenced by a control"
        )
    return errors


def _number_setting_errors(manifest: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for path, expected_unit in SETTING_UNITS.items():
        try:
            setting = dotted_get(manifest, path)
        except KeyError:
            continue
        if not isinstance(setting, dict):
            continue
        if setting.get("unit") != expected_unit:
            errors.append(
                f"$.{path}.unit: expected {expected_unit!r}, got {setting.get('unit')!r}"
            )

        for field in ("value", "observed"):
            if field in setting and (problem := unit_error(setting[field], expected_unit)):
                errors.append(f"$.{path}.{field}: {problem}")
        basis = setting.get("basis")
        if basis == "measured":
            for field in ("evidence", "population", "evaluated_at", "method", "result_key", "observed"):
                if field not in setting:
                    errors.append(
                        f"$.{path}: measured setting requires {field}"
                    )
            if setting.get("evaluated_at"):
                errors.extend(
                    _date_not_future(
                        setting["evaluated_at"],
                        f"$.{path}.evaluated_at",
                    )
                )
        elif basis == "recommended_default":
            for field in ("owner", "review_condition"):
                if not setting.get(field):
                    errors.append(
                        f"$.{path}: recommended_default setting requires {field}"
                    )
        elif basis == "externally_sourced":
            if not str(setting.get("source", "")).startswith("https://"):
                errors.append(
                    f"$.{path}: externally_sourced setting requires an HTTPS source"
                )
            if not setting.get("verified_at"):
                errors.append(
                    f"$.{path}: externally_sourced setting requires verified_at"
                )
            else:
                errors.extend(
                    _date_not_future(
                        setting["verified_at"],
                        f"$.{path}.verified_at",
                    )
                )

    for path in (
        "resilience.timeout_ms",
        "resilience.max_attempts",
        "utility.latency_slo_ms",
        "utility.output_token_limit",
    ):
        try:
            value = dotted_get(manifest, f"{path}.value")
        except KeyError:
            continue
        if isinstance(value, (int, float)) and value <= 0:
            errors.append(f"$.{path}.value: must be greater than zero")

    for path in ("authority.max_effects", "resilience.max_attempts"):
        try:
            value = dotted_get(manifest, f"{path}.value")
        except KeyError:
            continue
        if not isinstance(value, int) or isinstance(value, bool):
            errors.append(f"$.{path}.value: must be an integer")
    return errors


def check_required_bindings(manifest, policy, command, test_ids):
    controls = dict(_control_entries(manifest))
    names = policy_requirements(manifest, policy, "required_executable_controls")
    profile = dict(command=command, test_ids=test_ids)
    saved = manifest["evaluation"]["suite"]
    for name in sorted(names):
        ids = controls.get(name, {}).get("test_ids")
        if not ids or not set(ids).issubset(test_ids):
            raise ValueError(f"policy requires all explicit test IDs for {name} in the selected profile")
        for path in subject_paths(manifest):
            if path.endswith(".py"):
                required = set(ids).intersection(tests_for_file(saved, path))
                if not required.issubset(tests_for_file(profile, path)):
                    raise ValueError(f"policy requires the same test module for {name} in the selected profile")


def policy_requirements(manifest, policy, field):
    tier = policy["tiers"][manifest["risk"]["consequence_tier"]]
    mode = policy["authority_controls"][manifest["authority"]["mode"]]
    return set(tier.get(field, [])) | set(mode.get(field, []))


def _risk_and_authority_errors(
    manifest: dict[str, Any],
    policy: dict[str, Any],
) -> list[str]:
    errors: list[str] = []
    try:
        tier_name = dotted_get(manifest, "risk.consequence_tier")
        authority_mode = dotted_get(manifest, "authority.mode")
    except KeyError:
        return errors

    tier = policy.get("tiers", {}).get(tier_name, {})
    allowed_modes = tier.get("allowed_authority_modes", [])
    if allowed_modes and authority_mode not in allowed_modes:
        errors.append(
            f"$.authority.mode: {authority_mode!r} is not allowed for "
            f"consequence tier {tier_name!r}"
        )

    required_controls = list(policy.get("common_required_controls", []))
    required_controls.extend(tier.get("required_controls", []))
    authority_policy = policy.get("authority_controls", {}).get(authority_mode, {})
    required_controls.extend(authority_policy.get("required_controls", []))
    for control_path in sorted(set(tier.get("required_executable_controls", [])
                                   + authority_policy.get("required_executable_controls", []))):
        control = dict(_control_entries(manifest)).get(control_path, {})
        if control.get("status") != "enforced" or not control.get("test_ids"):
            errors.append(f"$.{control_path}: policy requires an enforced control with explicit test IDs")
    for control_path in dict.fromkeys(required_controls):
        try:
            status = dotted_get(manifest, f"{control_path}.status")
        except KeyError:
            errors.append(f"$.{control_path}: required control is missing")
            continue
        if status not in {"enforced", "exception"}:
            errors.append(
                f"$.{control_path}.status: tier/policy requires enforced or exception"
            )

    required_statuses = {**tier.get("required_statuses", {}), **authority_policy.get("required_statuses", {})}
    for control_path, expected in required_statuses.items():
        try:
            actual = dotted_get(manifest, f"{control_path}.status")
        except KeyError:
            errors.append(f"$.{control_path}: required control is missing")
            continue
        if actual != expected:
            errors.append(
                f"$.{control_path}.status: expected {expected!r}, got {actual!r}"
            )

    required_values = dict(tier.get("required_values", {}))
    required_values.update(authority_policy.get("required_values", {}))
    from .privacy import diagnostic_value
    for path, expected in required_values.items():
        try:
            actual = dotted_get(manifest, path)
        except KeyError:
            errors.append(f"$.{path}: policy requires {diagnostic_value(path, expected)}")
            continue
        if not same_setting(actual, expected):
            errors.append(
                f"$.{path}: policy requires {diagnostic_value(path, expected)}, got {diagnostic_value(path, actual)}"
            )

    slices = manifest.get("evaluation", {}).get("slices", [])
    minimum_slices = tier.get("minimum_slices", 0)
    if isinstance(slices, list) and len(slices) < minimum_slices:
        errors.append(
            f"$.evaluation.slices: tier {tier_name!r} requires at least "
            f"{minimum_slices} slice metric(s)"
        )

    tools = manifest.get("authority", {}).get("allowed_tools", [])
    resources = manifest.get("authority", {}).get("allowed_resources", [])
    destinations = manifest.get("authority", {}).get(
        "allowed_network_destinations", []
    )
    max_effects = (
        manifest.get("authority", {}).get("max_effects", {}).get("value")
    )
    if authority_mode == "advisory":
        if tools or resources or destinations:
            errors.append(
                "$.authority: advisory components cannot declare tools, resources, "
                "or network destinations"
            )
        if max_effects != 0:
            errors.append("$.authority.max_effects.value: advisory mode requires 0")
    elif authority_mode == "read_only":
        if not tools or not resources:
            errors.append(
                "$.authority: read_only mode requires scoped tools and resources"
            )
        if max_effects != 0:
            errors.append("$.authority.max_effects.value: read_only mode requires 0")
    else:
        if not tools or not resources:
            errors.append(
                "$.authority: write modes require scoped tools and resources"
            )
        if not isinstance(max_effects, (int, float)) or max_effects < 1:
            errors.append("$.authority.max_effects.value: write modes require >= 1")

    confirmation = manifest.get("authority", {}).get("confirmation", {})
    idempotency = manifest.get("authority", {}).get("idempotency", {})
    transaction = manifest.get("authority", {}).get(
        "transaction_or_compensation",
        {},
    )
    independent = manifest.get("authority", {}).get(
        "independent_approval",
        {},
    )
    if authority_mode in {"advisory", "read_only"}:
        expected_inactive = [
            (
                confirmation.get("identity_source"),
                "not_applicable",
                "$.authority.confirmation.identity_source",
            ),
            (
                confirmation.get("bound_to_plan"),
                False,
                "$.authority.confirmation.bound_to_plan",
            ),
            (
                idempotency.get("key_scope"),
                "not_applicable",
                "$.authority.idempotency.key_scope",
            ),
            (
                idempotency.get("payload_binding"),
                False,
                "$.authority.idempotency.payload_binding",
            ),
            (
                transaction.get("strategy"),
                "not_applicable",
                "$.authority.transaction_or_compensation.strategy",
            ),
        ]
        if tier_name != "critical":
            expected_inactive.append(
                (
                    independent.get("identity_source"),
                    "not_applicable",
                    "$.authority.independent_approval.identity_source",
                )
            )
            expected_inactive.append(
                (
                    independent.get("independent_from_owner"),
                    False,
                    "$.authority.independent_approval.independent_from_owner",
                )
            )
        for actual, expected, field in expected_inactive:
            if actual != expected:
                errors.append(f"{field}: expected {expected!r}, got {actual!r}")
    else:
        if confirmation.get("bound_to_plan") is not True:
            errors.append(
                "$.authority.confirmation.bound_to_plan: write authority "
                "requires action-bound confirmation"
            )
        if confirmation.get("identity_source") == "not_applicable":
            errors.append(
                "$.authority.confirmation.identity_source: write authority "
                "requires an authenticated approval identity"
            )
        if idempotency.get("payload_binding") is not True:
            errors.append(
                "$.authority.idempotency.payload_binding: write authority "
                "requires payload-bound keys"
            )
        if idempotency.get("key_scope") == "not_applicable":
            errors.append(
                "$.authority.idempotency.key_scope: write authority requires "
                "a concrete key scope"
            )
        if transaction.get("strategy") not in {"transaction", "compensation"}:
            errors.append(
                "$.authority.transaction_or_compensation.strategy: write "
                "authority requires transaction or compensation"
            )
    if authority_mode == "irreversible_action" or tier_name == "critical":
        if independent.get("independent_from_owner") is not True:
            errors.append(
                "$.authority.independent_approval.independent_from_owner: "
                "critical or irreversible actions require independent approval"
            )
        if independent.get("identity_source") == "not_applicable":
            errors.append(
                "$.authority.independent_approval.identity_source: critical "
                "or irreversible actions require a qualified identity source"
            )

    if tools:
        try:
            logging_status = dotted_get(
                manifest,
                "traceability.tool_event_logging.status",
            )
        except KeyError:
            logging_status = None
        if logging_status not in {"enforced", "exception"}:
            errors.append(
                "$.traceability.tool_event_logging.status: tools require enforced "
                "logging or a documented exception"
            )

    return errors


def _traceability_consistency_errors(manifest: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    pairs = (
        (
            "traceability.input_provenance",
            "traceability.input_provenance_method",
        ),
        (
            "traceability.source_provenance",
            "traceability.source_provenance_method",
        ),
    )
    for control_path, method_path in pairs:
        try:
            status = dotted_get(manifest, f"{control_path}.status")
            method = dotted_get(manifest, method_path)
        except KeyError:
            continue
        if status == "not_applicable" and method != "not_applicable":
            errors.append(
                f"$.{method_path}: not_applicable control requires not_applicable method"
            )
        if status != "not_applicable" and method == "not_applicable":
            errors.append(
                f"$.{method_path}: active control requires a concrete method"
            )
    return errors


def _evaluation_contract_errors(manifest: dict[str, Any], check_observed: bool = True) -> list[str]:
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
            if problem := unit_error(metric[field], metric["unit"]):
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


def _exception_declaration_errors(
    manifest: dict[str, Any],
    root: Path,
    exception_schema: dict[str, Any],
) -> list[str]:
    errors: list[str] = []
    component = manifest.get("component")
    controls_by_exception = {}
    for path, control in _control_entries(manifest):
        if control["status"] != "exception" or "exception_id" not in control:
            continue
        key = control["exception_id"]
        if key in controls_by_exception:
            errors.append(f"$.{path}: {key} already applies to {controls_by_exception[key]}")
        else:
            controls_by_exception[key] = path
    for exception_id in manifest.get("exceptions", []):
        path, exception_label = _exception_path(root, exception_id)
        if not path.exists():
            errors.append(
                f"$.exceptions: exception file does not exist: "
                f"{exception_label}"
            )
            continue
        try:
            exception = load_json_yaml(path, root)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        errors.extend(
            f"{exception_label}: {error}"
            for error in validate_schema(
                exception,
                exception_schema,
                exception_schema,
                reviewed_text=True,
            )
        )
        if not isinstance(exception, dict):
            continue
        for identity in ("owner", "approver"):
            if _identity(str(exception.get(identity, ""))) in ("", "unassigned-owner", "unassigned-reviewer"):
                errors.append(f"{exception_label}: $.{identity} needs an assigned identity")
        if exception.get("id") != exception_id:
            errors.append(
                f"{exception_label}: $.id must equal {exception_id!r}"
            )
        if exception.get("component") != component:
            errors.append(
                f"{exception_label}: $.component must equal "
                f"{component!r}"
            )
        expected_control = controls_by_exception.get(exception_id)
        if exception.get("control") != expected_control:
            errors.append(
                f"{exception_label}: $.control must equal "
                f"{expected_control!r}"
            )
    return errors


def lint_manifest(
    path: Path,
    schema: dict[str, Any],
    policy: dict[str, Any],
    *,
    root: Path = ROOT,
    exception_schema: dict[str, Any] | None = None,
    check_observed: bool = True,
    selected_profile: str | None = None,
    measurements: dict | None = None,
) -> list[str]:
    try:
        manifest = load_json_yaml(path, root)
    except ValueError as exc:
        return [str(exc)]

    label = relative_label(path, root)
    if schema.get("properties", {}).get("schema_version", {}).get("const") == "2.0":
        return [f"{label}: local schema is 2.0; run trust init and migrate the manifest to 2.1"]
    if isinstance(manifest, dict) and manifest.get("schema_version") == "2.0":
        return [f"{label}: migrate manifest 2.0 to 2.1: update the local schema with trust init, "
                "qualify unittest IDs, then rerun the evaluation and record its subject_fingerprint"]
    errors = [
        Finding(f"{label}: {error}", "TRUST.Schema",
                subject=error.split("missing required field ", 1)[1].strip("'") if "missing required field " in error else None)
        for error in validate_schema(manifest, schema, schema, reviewed_text=True)
    ]
    if not isinstance(manifest, dict):
        return errors
    if errors:
        return errors

    if manifest.get("component") != path.parent.name:
        errors.append(
            f"{label}: $.component must match directory name {path.parent.name!r}"
        )

    semantic_errors: list[str] = []
    tier = policy["tiers"].get(manifest["risk"]["consequence_tier"], {})
    mode = policy["authority_controls"].get(manifest["authority"]["mode"], {})
    if selected_profile is None or any(rule.get("required_executable_controls") for rule in (tier, mode)):
        try:
            if selected_profile is None:
                _saved_suite(path, root, manifest)
            _bind_saved_tests(path, root, manifest)
        except ValueError as exc:
            errors.append(Finding(f"{label}: {exc}", "TRUST.Control"))
    if selected_profile is None and manifest.get("lifecycle", "active") == "active":
        from .preflight import check_inputs
        suite = manifest["evaluation"]["suite"]
        if suite["command"][:3] in (["python3", "-m", "unittest"], ["python3", "-m", "pytest"]):
            try:
                check_inputs(root, {**suite, "subject_inputs": subject_paths(manifest)},
                             sources=manifest["implementation"]["code"])
            except ValueError as exc:
                message = str(exc).replace("protocol inputs", "implementation.tests or implementation.dependencies")
                errors.append(Finding(f"{label}: {message}", "TRUST.SavedInput", "$.implementation"))
    for name in manifest["evaluation"].get("generation", {}).get("profiles", {}):
        if selected_profile is not None and selected_profile != name:
            continue
        try:
            _, _, command, ids, _, _ = profile_contract(root, manifest["evaluation"], name)
            check_required_bindings(manifest, policy, command, ids)
        except (ValueError, OSError) as exc:
            errors.append(Finding(f"{label}: $.evaluation.generation.profiles: {exc}",
                                  "TRUST.GenerationInput", subject=name))
    for rule, problems in (
        ("TRUST.Control", _control_semantic_errors(manifest)),
        ("TRUST.NumericSetting", _number_setting_errors(manifest)),
        ("TRUST.AuthorityPolicy", _risk_and_authority_errors(manifest, policy)),
        ("TRUST.Traceability", _traceability_consistency_errors(manifest)),
        ("TRUST.EvaluationContract", _evaluation_contract_errors(manifest, check_observed)),
    ):
        errors.extend(Finding(f"{label}: {problem}", rule) for problem in problems)
    try:
        check_measurements(manifest, measurements if measurements is not None else {})
    except ValueError as exc:
        errors.append(Finding(f"{label}: {exc}", "TRUST.MeasurementContract"))
    semantic_errors.extend(
        _date_not_future(
            manifest.get("risk", {}).get("reviewed_at", ""),
            "$.risk.reviewed_at",
        )
    )
    if exception_schema is None:
        try:
            _, _, exception_schema = _load_repository_specs(root)
        except ValueError as exc:
            semantic_errors.append(str(exc))
            exception_schema = {}
    if exception_schema:
        semantic_errors.extend(
            _exception_declaration_errors(
                manifest,
                root,
                exception_schema,
            )
        )
    errors.extend(f"{label}: {error}" for error in semantic_errors)
    return errors


def manifest_paths(root: Path = ROOT) -> list[Path]:
    if (root / ".trust/config.json").is_file():
        return sorted(root.glob(".trust/components/*/trust.yaml"))
    return sorted(root.glob("components/*/trust.yaml"))


def _exception_path(root: Path, exception_id: str) -> tuple[Path, str]:
    external = root / ".trust/exceptions" / f"{exception_id}.yaml"
    repository = root / "exceptions" / f"{exception_id}.yaml"
    path = external if (root / ".trust/config.json").is_file() else repository
    return path, relative_label(path, root)


def _selected_manifest_paths(
    paths: list[str] | None,
    root: Path,
) -> tuple[list[Path], list[str]]:
    if not paths:
        files = manifest_paths(root)
        try:
            check_inventory(root, files)
        except ValueError as exc:
            return [], [str(exc)]
        return files, []
    selected: list[Path] = []
    errors: list[str] = []
    for raw in paths:
        candidate = Path(raw)
        if candidate.is_absolute() or ".." in candidate.parts:
            errors.append(f"manifest path must stay inside the repository: {raw}")
            continue
        selected.append(root / candidate)
    return selected, errors


def run_lint(
    paths: list[str] | None = None,
    *,
    root: Path = ROOT,
) -> tuple[int, list[str]]:
    try:
        schema, policy, exception_schema = _load_repository_specs(root)
    except ValueError as exc:
        return 0, [str(exc)]
    selected, errors = _selected_manifest_paths(paths, root)
    measurements = {}
    for path in selected:
        errors.extend(
            lint_manifest(
                path,
                schema,
                policy,
                root=root,
                exception_schema=exception_schema,
                measurements=measurements,
            )
        )
    if not selected:
        errors.append("no component manifests found")
    return len(selected), errors


def _path_errors(root: Path, relative: str, label: str) -> tuple[Path | None, list[str]]:
    path, error = repository_file(root, relative)
    if error:
        return None, [f"{label}: {error}: {relative}"]
    return path, []


def _artifact_result(
    artifact: dict[str, Any],
    result_key: str,
) -> tuple[Any, str | None]:
    try:
        return dotted_get(artifact, result_key), None
    except KeyError:
        return None, f"result_key {result_key!r} does not exist in evidence artifact"


def _metric_record(metric: dict) -> dict:
    return {"method": metric.get("method", "required_tests"),
            **{key: metric[key] for key in ("result_key", "observed", "threshold", "comparator",
                                            "unit", "test_ids")}, "actual": None, "decision": "not_run"}


def _verify_evaluation(
    manifest: dict[str, Any],
    root: Path,
    label: str,
    fingerprint: dict,
    record=None,
) -> tuple[list[str], tuple[str, ...] | None]:
    errors: list[str] = []
    evaluation = manifest["evaluation"]
    suite = evaluation["suite"]

    suite_path, path_errors = _path_errors(
        root,
        suite["path"],
        f"{label}: $.evaluation.suite.path",
    )
    errors.extend(path_errors)
    if suite_path is not None:
        actual_hash = sha256_file(suite_path)
        if actual_hash != suite["sha256"]:
            errors.append(Finding(
                f"{label}: $.evaluation.suite.sha256: expected {suite['sha256']}, got {actual_hash}",
                "TRUST.SuiteDigest", "$.evaluation.suite.sha256", suite["sha256"], actual_hash,
            ))

    evidence_path, evidence_errors = _path_errors(
        root,
        suite["evidence"],
        f"{label}: $.evaluation.suite.evidence",
    )
    errors.extend(evidence_errors)
    artifact: dict[str, Any] | None = None
    if evidence_path is not None:
        try:
            loaded = load_json_yaml(evidence_path, root)
        except ValueError as exc:
            errors.append(str(exc))
        else:
            if not isinstance(loaded, dict):
                errors.append(
                    f"{label}: evaluation evidence must be a JSON object"
                )
            else:
                artifact = loaded

    if artifact is not None:
        errors.extend(fingerprint_errors(artifact, manifest["component"], fingerprint,
                                         f"{label}: {suite['evidence']}"))
        version = artifact.get("schema_version")
        bound = version == "1.2"
        if record is not None:
            record["measurement_binding"] = "unverified" if bound else "legacy"
        if bound:
            try:
                expected = measurement_contracts(manifest, root)
                saved = artifact.get("measurements", {})
                if not isinstance(saved, dict) or not same_setting(saved.get(manifest["component"]), expected):
                    raise ValueError("metric or slice definition differs from saved measurements")
                if record is not None:
                    record["measurement_binding"] = "verified"
                    for item in record["slices"]:
                        item["cohort"] = expected["slices." + item["result_key"]]["cohort"]
            except ValueError as exc:
                errors.append(Finding(f"{label}: $.evaluation: {exc}", "TRUST.MeasurementContract"))
        elif (version != "1.1" or "measurements" in artifact
              or any("method" in m or "cohort" in m for m in
                     [*evaluation["blocking_metrics"].values(), *evaluation["slices"]])):
            errors.append(f"{label}: expected a 1.2 result with measurement contracts")
        expected_metadata = {
            "evaluated_at": suite["evaluated_at"],
            "population": suite["population"],
            "command": suite["command"],
        }
        for field, expected in expected_metadata.items():
            actual = artifact.get(field)
            if field == "command" and "component_commands" in artifact:
                commands = artifact["component_commands"]
                actual = commands.get(manifest["component"]) if isinstance(commands, dict) and actual is None else None
            if actual != expected:
                errors.append(
                    f"{label}: {suite['evidence']}: $.{field} must equal "
                    f"{expected!r}"
                )
        artifact_test_ids = artifact.get("test_ids")
        if (
            not isinstance(artifact_test_ids, list)
            or not all(isinstance(item, str) for item in artifact_test_ids)
            or not set(suite["test_ids"]).issubset(artifact_test_ids)
        ):
            errors.append(
                f"{label}: {suite['evidence']}: $.test_ids must contain every "
                "test declared by $.evaluation.suite.test_ids"
            )
        result_tests = artifact.get("result_tests")
        if not isinstance(result_tests, dict):
            errors.append(
                f"{label}: {suite['evidence']}: $.result_tests must map "
                "result keys to their producing tests"
            )
            result_tests = {}
        artifact_suite = artifact.get("suite")
        expected_suite = {
            "path": suite["path"],
            "sha256": suite["sha256"],
        }
        if artifact_suite != expected_suite:
            errors.append(
                f"{label}: {suite['evidence']}: $.suite must equal "
                f"{expected_suite!r}"
            )

        checks = [(f"blocking_metrics.{key}", metric, record["metrics"][key] if record else None)
                  for key, metric in evaluation["blocking_metrics"].items()]
        checks.extend((f"slices[{i}]", metric, record["slices"][i] if record else None)
                      for i, metric in enumerate(evaluation["slices"]))
        for field, metric, summary in checks:
            field = "$.evaluation." + field
            before = len(errors)
            if summary is not None:
                summary["decision"] = "failed"
            key = metric["result_key"]
            if result_tests.get(key) != metric["test_ids"]:
                errors.append(f"{label}: {field}.test_ids: must equal {suite['evidence']} "
                              f"result_tests entry for {key!r}")
            result, problem = _artifact_result(artifact, key)
            if problem:
                errors.append(f"{label}: {field}: {problem}")
                continue
            if problem := unit_error(result, metric["unit"]):
                errors.append(f"{label}: {field}: evidence result {problem}")
                continue
            if not math.isclose(result, metric["observed"], rel_tol=1e-12, abs_tol=1e-12):
                errors.append(Finding(
                    f"{label}: {field}.observed: declares {metric['observed']!r}, evidence contains {result!r}",
                    "TRUST.MetricMismatch", field + ".observed", metric["observed"], result))
            elif not COMPARATORS[metric["comparator"]](result, metric["threshold"]):
                errors.append(Finding(
                    f"{label}: {field}: evidence {result!r} does not satisfy "
                    f"{metric['comparator']} {metric['threshold']!r}",
                    "TRUST.MetricThreshold", field + ".threshold", metric["threshold"], result))
            elif not COMPARATORS[metric["comparator"]](metric["observed"], metric["threshold"]):
                errors.append(Finding(f"{label}: {field}: declared value does not satisfy threshold",
                                      "TRUST.MetricThreshold", field + ".threshold", metric["threshold"], metric["observed"]))
            if summary is not None:
                summary.update(actual=result, decision="passed" if len(errors) == before else "failed")

    return errors, tuple(suite["command"])


def _verify_control_evidence(
    manifest: dict[str, Any],
    root: Path,
    label: str,
) -> list[str]:
    errors: list[str] = []
    implementation = manifest["implementation"]
    linked_paths = set(implementation["code"])
    linked_paths.update(implementation["tests"])
    linked_paths.add(manifest["evaluation"]["suite"]["evidence"])

    for relative in implementation["code"]:
        _, path_errors = _path_errors(
            root,
            relative,
            f"{label}: $.implementation.code",
        )
        errors.extend(path_errors)
        if Path(relative).suffix != ".py":
            errors.append(
                f"{label}: $.implementation.code: expected a Python source file: "
                f"{relative}"
            )
    for relative in implementation["tests"]:
        _, path_errors = _path_errors(
            root,
            relative,
            f"{label}: $.implementation.tests",
        )
        errors.extend(path_errors)
        if not relative.startswith("tests/") or Path(relative).suffix != ".py":
            errors.append(
                f"{label}: $.implementation.tests: expected a Python file under "
                f"tests/: {relative}"
            )

    for control_path, control in _control_entries(manifest):
        if control.get("status") != "enforced":
            continue
        resolved_any = False
        for relative in control["evidence"]:
            _, path_errors = _path_errors(
                root,
                relative,
                f"{label}: $.{control_path}.evidence",
            )
            errors.extend(path_errors)
            if relative in linked_paths:
                resolved_any = True
            document_prefix = CONTROL_DOCUMENT_PREFIXES.get(control_path)
            if document_prefix and relative.startswith(document_prefix):
                resolved_any = True
        if not resolved_any:
            errors.append(
                f"{label}: $.{control_path}.evidence: at least one artifact must "
                "link to implementation.code, implementation.tests, evaluation "
                "evidence, or the control's required document"
            )
    return errors


def _verify_number_evidence(
    manifest: dict[str, Any],
    root: Path,
    label: str,
    fingerprint: dict,
) -> list[str]:
    errors: list[str] = []
    for path in SETTING_UNITS:
        setting = dotted_get(manifest, path)
        if setting.get("basis") != "measured":
            continue
        evidence = setting["evidence"]
        prefix = f"{label}: $.{path}.evidence ({evidence})"
        evidence_file, path_errors = _path_errors(root, evidence, prefix)
        errors.extend(path_errors)
        if evidence_file is None:
            continue
        try:
            artifact = load_json_yaml(evidence_file, root)
            if not isinstance(artifact, dict):
                raise ValueError("expected a JSON object")
            observation = dotted_get(artifact, setting["result_key"])
            if not isinstance(observation, dict):
                raise ValueError("expected an observation object")
        except (ValueError, KeyError) as exc:
            errors.append(f"{prefix}: cannot resolve observation {setting['result_key']!r}: {exc}")
            continue
        if evidence != manifest["evaluation"]["suite"]["evidence"]:
            errors.extend(fingerprint_errors(artifact, manifest["component"], fingerprint, prefix))
        measured = observation.get("value")
        if problem := unit_error(measured, setting["unit"]):
            # Do not stringify an untrusted observation, even in local doctor output.
            errors.append(Finding(f"{prefix}: observation {problem}", "TRUST.ObservationMismatch",
                                  f"$.{path}.observed", setting["observed"]))
        elif measured != setting["observed"]:
            errors.append(Finding(f"{prefix}: observed {setting['observed']!r}, evidence contains {measured!r}",
                                  "TRUST.ObservationMismatch", f"$.{path}.observed", setting["observed"], measured))
        for field in ("unit", "method", "population", "evaluated_at"):
            if observation.get(field) != setting[field]:
                errors.append(f"{prefix}: observation {field} must equal {setting[field]!r}")
    return errors


def _verify_exceptions(
    manifest: dict[str, Any],
    policy: dict[str, Any],
    root: Path,
    label: str,
) -> list[str]:
    errors: list[str] = []
    tier_name = manifest["risk"]["consequence_tier"]
    maximum_days = policy["tiers"][tier_name]["maximum_exception_days"]
    for exception_id in manifest["exceptions"]:
        path, _ = _exception_path(root, exception_id)
        try:
            exception = load_json_yaml(path, root)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        try:
            created = dt.date.fromisoformat(exception["created"])
            expires = dt.date.fromisoformat(exception["expires"])
        except (KeyError, TypeError, ValueError):
            continue
        if created > TODAY():
            errors.append(f"{label}: {exception_id}: creation date is in the future")
        if expires <= TODAY():
            errors.append(f"{label}: {exception_id}: exception is expired")
        if expires <= created:
            errors.append(
                f"{label}: {exception_id}: expiry must be after creation"
            )
        if (expires - created).days > maximum_days:
            errors.append(
                f"{label}: {exception_id}: tier {tier_name!r} allows at most "
                f"{maximum_days} exception days"
            )
        if _identity(exception["owner"]) == _identity(exception["approver"]):
            errors.append(
                f"{label}: {exception_id}: owner and approver must be independent"
            )
        for relative in exception.get("evidence", []):
            _, path_errors = _path_errors(
                root,
                relative,
                f"{label}: {exception_id}: $.evidence",
            )
            errors.extend(path_errors)
    return errors


def verify_manifest(
    path: Path,
    policy: dict[str, Any],
    *,
    root: Path = ROOT,
) -> tuple[list[str], tuple[str, ...] | None]:
    manifest = load_json_yaml(path, root)
    if not isinstance(manifest, dict):
        return [f"{relative_label(path, root)}: manifest must be an object"], None
    label = relative_label(path, root)
    _saved_suite(path, root, manifest)
    return _verify_contract(manifest, policy, root, label)


def _verify_contract(
    manifest: dict, policy: dict, root: Path, label: str, record=None,
) -> tuple[list[str], tuple[str, ...] | None]:
    errors: list[str] = []
    errors.extend(Finding(e, "TRUST.ControlEvidence") for e in _verify_control_evidence(manifest, root, label))
    try:
        fingerprint = subject_fingerprint(manifest, root)
    except (ValueError, OSError) as exc:
        return errors + [f"{label}: subject_fingerprint: {exc}"], None
    errors.extend(e if isinstance(e, Finding) else Finding(e, "TRUST.Observation")
                  for e in _verify_number_evidence(manifest, root, label, fingerprint))
    errors.extend(Finding(e, "TRUST.Exception") for e in _verify_exceptions(manifest, policy, root, label))
    evaluation_errors, command = _verify_evaluation(manifest, root, label, fingerprint, record)
    errors.extend(e if isinstance(e, Finding) else Finding(e, "TRUST.EvaluationEvidence") for e in evaluation_errors)
    return errors, command


def _run_unittest(command: tuple[str, ...], root: Path) -> tuple[dict, list[str]]:
    return _run_adapter(command, root)


def _run_adapter(command: tuple[str, ...], root: Path, *, collect: bool = False, env=None):
    if env is None and "TRUST_EVAL_RESULT" in os.environ:
        # Only a fresh evaluation supplies its own isolated observation file.
        env = os.environ.copy()
        del env["TRUST_EVAL_RESULT"]
    backend = command[2]
    runner = Path(__file__).with_name(f"{backend}_runner.py")
    options = ["collect" if collect else "run"]
    with tempfile.TemporaryDirectory(prefix="trust-unittest-") as directory:
        report = Path(directory) / "outcomes.json"
        try:
            result = subprocess.run(
                [command[0], str(runner), str(report), *options, *command[3:]],
                cwd=root, check=False, capture_output=True, text=True, errors="replace", timeout=60, env=env,
            )
        except subprocess.TimeoutExpired:
            return {}, ["evaluation command timed out after 60s"]
        except OSError as exc:
            runner_detail(str(exc))
            return {}, ["cannot start evaluation command"]
        errors = []
        if result.returncode:
            runner_detail(result.stderr or result.stdout)
            errors.append(f"evaluation command failed ({result.returncode})")
        try:
            outcomes = strict_json(report.read_text(encoding="utf-8"))
            if not isinstance(outcomes, list if collect else dict):
                raise ValueError("unexpected test report format")
        except (OSError, ValueError) as exc:
            runner_detail(str(exc))
            return {}, errors + [f"evaluation command produced no valid {backend} report"]
        return outcomes, errors


def _saved_paths(manifest: dict) -> set[str]:
    artifacts = {manifest["evaluation"]["suite"]["evidence"]}
    for _, control in _control_entries(manifest):
        if control["status"] == "enforced":
            artifacts.update(control["evidence"])
    for key in SETTING_UNITS:
        setting = dotted_get(manifest, key)
        if setting["basis"] == "measured":
            artifacts.add(setting["evidence"])
    return artifacts


def _file_digest(root: Path, relative: str) -> str:
    path, error = repository_file(root, relative)
    if error:
        raise ValueError(f"{error}: {relative}")
    return sha256_file(path)


def verify_components(
    selected: list[Path], root: Path, *, execute_commands: bool = True,
    skip_lint: bool = False, allow_partial: bool = False, records=None,
) -> tuple[int, dict[Path, list[str]]]:
    """Validate contracts, execute each shared suite once and attribute its outcomes."""
    findings: dict[Path, list[str]] = {path: [] for path in selected}
    try:
        schema, policy, exception_schema = _load_repository_specs(root)
    except ValueError as exc:
        return 0, {path: [str(exc)] for path in selected}

    inventory = manifest_paths(root)
    specs = spec_root(root)
    shared = [specs / name for name in SPEC_FILES]
    pin = root / ".trust/inventory.json"
    pinned = pin.is_file()
    if pinned:
        shared.append(pin)
    if specs != root:
        shared.append(root / ".trust/config.json")
    commands: dict[tuple[str, ...], dict[Path, list[str]]] = {}
    snapshots: dict[str, str] = {}
    owners: dict[str, set[Path]] = {}
    measurements = {}
    extensions = {p for p in selected if p.with_name("saved-suite.json").is_file()}
    mappings = {path.with_name("control-tests.json") for path in selected if path.with_name("control-tests.json").is_file()}
    for path, errors in findings.items():
        label = relative_label(path, root)
        if records is not None:
            records[label] = {"component": path.parent.name, "manifest": label, "evidence": None,
                              "subject_fingerprint": None, "required_tests": {}, "metrics": {}}
        if not skip_lint:
            errors.extend(
                lint_manifest(path, schema, policy, root=root, exception_schema=exception_schema,
                              check_observed=False, measurements=measurements)
            )
        if errors and (records is None or any(getattr(e, "rule", None) == "TRUST.Schema" for e in errors)):
            continue
        try:
            manifest = load_json_yaml(path, root)
            _saved_suite(path, root, manifest)
            _bind_saved_tests(path, root, manifest)
            if records is not None:
                bindings = list(_bindings(manifest))
                suite = manifest["evaluation"]["suite"]
                records[label] = {
                    "component": manifest["component"], "manifest": label, "evidence": suite["evidence"],
                    "required_tests": {test: "not_run" for test in suite["test_ids"]},
                    "subject_fingerprint": None,
                    "control_tests": {key: ids for key, ids, _ in bindings},
                    "control_bindings": {key: mode for key, _, mode in bindings},
                    "consequence_tier": manifest["risk"]["consequence_tier"],
                    "population": suite["population"],
                    "metrics": {key: _metric_record(m) for key, m in manifest["evaluation"]["blocking_metrics"].items()},
                    "slices": [dict(_metric_record(m), name=m["name"], population=m["population"])
                               for m in manifest["evaluation"]["slices"]],
                    "exceptions": manifest["exceptions"], "policy_version": policy["schema_version"],
                }
            if errors:
                continue
            if records is not None:
                records[label]["subject_fingerprint"] = subject_fingerprint(manifest, root)["sha256"]
            if execute_commands:
                inputs = _saved_paths(manifest) | subject_paths(manifest)
                if path.with_name("control-tests.json") in mappings:
                    inputs.add(relative_label(path.with_name("control-tests.json"), root))
                inputs.update(relative_label(file, root) for file in [path, *shared])
                for exception_id in manifest["exceptions"]:
                    file, relative = _exception_path(root, exception_id)
                    inputs.add(relative)
                    inputs.update(load_json_yaml(file, root)["evidence"])
                for relative in sorted(inputs):
                    if relative not in snapshots:
                        snapshots[relative] = _file_digest(root, relative)
                    owners.setdefault(relative, set()).add(path)
                if records is not None:
                    records[label]["evidence_sha256"] = snapshots[suite["evidence"]]
            contract_errors, command = _verify_contract(
                manifest, policy, root, label, records[label] if records is not None else None)
        except (ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
            if not errors:
                errors.append(f"{label}: {exc}" if isinstance(exc, ValueError) else f"{label}: invalid input")
            continue
        errors.extend(contract_errors)
        if command and not errors:
            commands.setdefault(command, {})[path] = manifest["evaluation"]["suite"]["test_ids"]

    if not execute_commands or (not allow_partial and any(findings.values())):
        return 0, findings
    for command, consumers in commands.items():
        runner = _run_unittest if command[2] == "unittest" else _run_adapter
        outcomes, run_errors = runner(command, root)
        for path, required in consumers.items():
            label = relative_label(path, root)
            findings[path].extend(Finding(f"{label}: {msg}", "TRUST.Runner", "$.evaluation.suite.command") for msg in run_errors)
            if run_errors:
                for test, status in outcomes.items():
                    if test not in required and status in ("failed", "error", "duplicate", "unexpectedSuccess", "incomplete"):
                        findings[path].append(Finding(f"{label}: additional suite test {test}: {status}",
                                                      "TRUST.AdditionalTest", "$.evaluation.suite.command",
                                                      actual=status, subject=test))
            for test_id in required:
                status = outcomes.get(test_id, "missing")
                if records is not None:
                    records[label]["required_tests"][test_id] = status
                if status != "passed":
                    findings[path].append(Finding(f"{label}: required test {test_id}: {status}; expected passed",
                                                  "TRUST.RequiredTest", "$.evaluation.suite.test_ids", "passed", status, test_id))

    # A later suite may touch an earlier component's saved result.
    if (manifest_paths(root) != inventory or spec_root(root) != specs or pin.is_file() != pinned
            or any(p.with_name("saved-suite.json").is_file() != (p in extensions) for p in selected)
            or any(path.with_name("control-tests.json").is_file() != (path.with_name("control-tests.json") in mappings)
                   for path in selected)):
        for path in findings:
            findings[path].append(Finding(f"{relative_label(path, root)}: component inventory changed during evaluation",
                                          "TRUST.InventoryChanged"))
    for relative, original in snapshots.items():
        try:
            if _file_digest(root, relative) == original:
                continue
            reason = "contents changed"
        except (OSError, ValueError) as exc:
            reason = str(exc)
        for path in owners[relative]:
            findings[path].append(Finding(f"{relative_label(path, root)}: {relative}: "
                                          f"saved input or evidence changed during evaluation ({reason})",
                                          "TRUST.EvidenceChanged", actual=relative, subject=relative))
    return len(commands), findings


def run_verify(
    paths: list[str] | None = None, *, root: Path = ROOT,
    execute_commands: bool = True, skip_lint: bool = False,
) -> tuple[int, int, list[str]]:
    selected, errors = _selected_manifest_paths(paths, root)
    if not selected and not errors:
        errors.append("no component manifests found")
    if errors:
        return len(selected), 0, errors
    count, findings = verify_components(
        selected, root, execute_commands=execute_commands, skip_lint=skip_lint,
    )
    return len(selected), count, [error for issues in findings.values() for error in issues]


def registry_errors(root: Path = ROOT) -> list[str]:
    path = root / "registry/models.yaml"
    try:
        registry = load_json_yaml(path, root)
    except ValueError as exc:
        return [str(exc)]
    if not isinstance(registry, dict):
        return ["registry/models.yaml: registry must be an object"]
    models = registry.get("models")
    if not isinstance(models, list) or not models:
        return ["registry/models.yaml: no model entries"]

    errors: list[str] = []
    for index, entry in enumerate(models):
        prefix = f"registry/models.yaml: $.models[{index}]"
        if not isinstance(entry, dict):
            errors.append(f"{prefix}: entry must be an object")
            continue
        for key in ("model", "provider", "verified_at", "source", "status", "owner"):
            if not entry.get(key):
                errors.append(f"{prefix}: missing {key}")
        verified_raw = entry.get("verified_at")
        try:
            verified = dt.date.fromisoformat(verified_raw)
            if verified > TODAY():
                errors.append(f"{prefix}: verified_at is in the future")
        except (TypeError, ValueError):
            errors.append(f"{prefix}: invalid verified_at date")
        if not str(entry.get("source", "")).startswith("https://"):
            errors.append(f"{prefix}: source must be HTTPS")
        if entry.get("status") not in {
            "stable",
            "preview",
            "deprecated",
            "retired",
        }:
            errors.append(f"{prefix}: invalid status")
    return errors


def docs_errors(root: Path = ROOT) -> list[str]:
    try:
        canonical = load_json_yaml(root / "framework/principles.yaml", root)
    except ValueError as exc:
        return [str(exc)]
    errors: list[str] = []
    for principle in canonical["principles"]:
        for relative in PRINCIPLE_DOCS[principle["id"]]:
            path = root / relative
            text = path.read_text(encoding="utf-8")
            if principle["name"] not in text:
                errors.append(
                    f"{relative}: missing canonical name for {principle['id']}"
                )
            if principle["statement"] not in text:
                errors.append(
                    f"{relative}: missing canonical statement for {principle['id']}"
                )
            if principle["review_question"] not in text:
                errors.append(
                    f"{relative}: missing canonical review question for "
                    f"{principle['id']}"
                )

    link_pattern = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
    for path in sorted(root.rglob("*.md")):
        if any(part.startswith(".") for part in path.relative_to(root).parts):
            continue
        for target in link_pattern.findall(path.read_text(encoding="utf-8")):
            clean = target.strip().split("#", 1)[0]
            if (
                not clean
                or clean.startswith(("http://", "https://", "mailto:", "#"))
                or clean.startswith("/")
            ):
                continue
            resolved = (path.parent / clean).resolve()
            try:
                resolved.relative_to(root.resolve())
            except ValueError:
                errors.append(
                    f"{path.relative_to(root)}: local link escapes repository "
                    f"{target!r}"
                )
                continue
            if not resolved.exists():
                errors.append(
                    f"{path.relative_to(root)}: broken local link {target!r}"
                )
    return errors


def coverage_markdown(root: Path = ROOT) -> str:
    manifests = []
    bindings = Counter()
    unique_tests = set()
    for path in manifest_paths(root):
        manifest = load_json_yaml(path, root)
        _bind_saved_tests(path, root, manifest)
        manifests.append(manifest)
        for _, ids, mode in _bindings(manifest):
            bindings[mode] += 1
            unique_tests.update(ids)
    tier_counts: Counter[str] = Counter()
    authority_counts: Counter[str] = Counter()
    exception_count = 0
    status_counts: dict[str, Counter[str]] = {
        principle: Counter()
        for principle in (*PRINCIPLE_CONTROLS, "overlay")
    }
    policy_clean_components = 0
    executable_gates = 0

    for manifest in manifests:
        tier_counts.update([manifest["risk"]["consequence_tier"]])
        authority_counts.update([manifest["authority"]["mode"]])
        exception_count += len(manifest["exceptions"])
        if not manifest["exceptions"]:
            policy_clean_components += 1
        if manifest["evaluation"]["suite"]["command"]:
            executable_gates += 1
        for principle, controls in PRINCIPLE_CONTROLS.items():
            for path in controls:
                status_counts[principle].update(
                    [dotted_get(manifest, f"{path}.status")]
                )
        for path in OVERLAY_CONTROLS:
            status_counts["overlay"].update(
                [dotted_get(manifest, f"{path}.status")]
            )

    lines = [
        "# T.R.U.S.T. verified-control coverage",
        "",
        "Generated by `./trust coverage`, which verifies the referenced artifacts,",
        "hashes, metric results, exception records, and executable suites before",
        "rendering this snapshot. `./trust check` rejects a stale checked-in copy.",
        "",
        f"- Components: {len(manifests)}",
        f"- Components without control exceptions: {policy_clean_components}",
        f"- Executable evaluation gates: {executable_gates}",
        f"- Open component exceptions: {exception_count}",
        "",
        "## Evidence for enforced controls",
        "",
        f"- Explicit test IDs: {bindings['explicit']}",
        f"- Distinct test IDs across mapped controls: {len(unique_tests)}",
        f"- Tests inferred from files: {bindings['inferred']}",
        f"- Artifact references only: {bindings['artifact_only']}",
        "",
        "## Control resolution",
        "",
        "| Area | Enforced | Not applicable | Exception |",
        "|---|---:|---:|---:|",
    ]
    for area in ("T1", "R", "U", "S", "T2", "overlay"):
        counts = status_counts[area]
        lines.append(
            f"| {area} | {counts['enforced']} | "
            f"{counts['not_applicable']} | {counts['exception']} |"
        )

    lines.extend(
        [
            "",
            "## Consequence tiers",
            "",
            "| Tier | Components |",
            "|---|---:|",
        ]
    )
    for tier in ("low", "medium", "high", "critical"):
        lines.append(f"| {tier} | {tier_counts[tier]} |")

    lines.extend(
        [
            "",
            "## Authority modes",
            "",
            "| Mode | Components |",
            "|---|---:|",
        ]
    )
    for mode in (
        "advisory",
        "read_only",
        "reversible_write",
        "irreversible_action",
    ):
        lines.append(f"| {mode} | {authority_counts[mode]} |")

    lines.extend(
        [
            "",
            "Coverage is based on explicit control status. `enforced` controls must",
            "reference verified repository artifacts; `not_applicable` requires a",
            "rationale; `exception` requires an approved, unexpired exception record.",
            "`unsupported` controls are limited to drafts and fail before coverage.",
            "Coverage still does not prove production effectiveness or compliance.",
            "",
        ]
    )
    return "\n".join(lines)

"""Generate reviewable component contracts."""

import ast
import datetime as dt
from pathlib import Path
from typing import Any


def _test_ids(path: Path, import_root: Path, component: str) -> list[str]:
    module = ".".join(path.relative_to(import_root).with_suffix("").parts)
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, SyntaxError):
        tree = ast.Module(body=[], type_ignores=[])
    found = []
    for cls in tree.body:
        if not isinstance(cls, ast.ClassDef):
            continue
        for method in cls.body:
            if isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)) and method.name.startswith("test"):
                found.append(f"{module}.{cls.name}.{method.name}")
    return found or [f"{module}.ContractTests.test_{component.replace('-', '_')}_contract"]


def _unittest_suite(root: Path, targets: list[str], component: str) -> tuple[list[str], list[str]]:
    """Keep the module prefix in required IDs aligned with unittest's import root."""
    command = ["python3", "-m", "unittest"]
    first = Path(targets[0])
    if len(targets) == 1 and first.parent == Path("tests"):
        # Preserve the discovery root and IDs of existing single-file drafts.
        command.extend(["discover", "-s", "tests", "-p", first.name, "-v"])
        import_root = root / "tests"
    else:
        # Explicit paths also handle *_test.py and duplicate basenames in subdirectories.
        command.extend(["-v", *targets])
        import_root = root
    ids = [test_id for target in targets for test_id in _test_ids(root / target, import_root, component)]
    return command, ids


def _unsupported() -> dict[str, Any]:
    return {
        "status": "unsupported",
        "rationale": "Evidence has not been reviewed for this generated draft.",
        "evidence": [],
    }


def _not_applicable(rationale: str) -> dict[str, Any]:
    return {
        "status": "not_applicable",
        "rationale": rationale,
        "evidence": [],
    }


def _draft_manifest(
    component: str,
    owner: str,
    code_paths: list[str],
    test_paths: list[str],
    command: list[str],
    suite_hash: str,
    test_ids: list[str],
) -> dict[str, Any]:
    today = str(dt.date.today())
    evidence_path = f"case-studies/results/{component}.json"
    inactive_confirmation = _not_applicable(
        "The generated draft starts in advisory mode with no external effects."
    )
    inactive_confirmation.update(
        {"identity_source": "not_applicable", "bound_to_plan": False}
    )
    inactive_idempotency = _not_applicable(
        "The generated draft starts in advisory mode with no external writes."
    )
    inactive_idempotency.update(
        {"key_scope": "not_applicable", "payload_binding": False}
    )
    inactive_transaction = _not_applicable(
        "The generated draft starts in advisory mode with no effects to reverse."
    )
    inactive_transaction.update(
        {
            "strategy": "not_applicable",
            "rollback_or_compensation": (
                "No write effects are declared in advisory mode."
            ),
        }
    )
    inactive_approval = _not_applicable(
        "The generated draft starts in advisory mode with no irreversible action."
    )
    inactive_approval.update(
        {"identity_source": "not_applicable", "independent_from_owner": False}
    )

    return {
        "schema_version": "2.1",
        "lifecycle": "draft",
        "component": component,
        "description": f"Generated assurance draft for the {component} AI component.",
        "owner": owner,
        "risk": {
            "consequence_tier": "low",
            "likelihood": "possible",
            "exposure": "internal",
            "detectability": "medium",
            "rationale": (
                "Generated default; review the real consequence and exposure "
                "before activation."
            ),
            "reviewed_by": "unassigned-reviewer",
            "reviewed_at": today,
        },
        "implementation": {"code": code_paths, "tests": test_paths},
        "data": {
            "classification": "internal",
            "pii_allowed": False,
            "retention_days": {
                "value": 0,
                "unit": "days",
                "basis": "illustrative",
                "rationale": (
                    "Generated placeholder; apply the component data-retention "
                    "policy."
                ),
            },
        },
        "authority": {
            "mode": "advisory",
            "allowed_tools": [],
            "allowed_resources": [],
            "allowed_network_destinations": [],
            "max_effects": {
                "value": 0,
                "unit": "effects",
                "basis": "illustrative",
                "rationale": (
                    "Generated advisory default; review transitive tool authority."
                ),
            },
            "confirmation": inactive_confirmation,
            "idempotency": inactive_idempotency,
            "transaction_or_compensation": inactive_transaction,
            "independent_approval": inactive_approval,
        },
        "traceability": {
            "prompt_versioning": _unsupported(),
            "input_provenance": _unsupported(),
            "input_provenance_method": "artifact_reference",
            "source_provenance": _unsupported(),
            "source_provenance_method": "artifact_reference",
            "tool_event_logging": _unsupported(),
        },
        "resilience": {
            "timeout_ms": {
                "value": 30000,
                "unit": "ms",
                "basis": "illustrative",
                "rationale": (
                    "Generated placeholder; measure the component total deadline."
                ),
            },
            "max_attempts": {
                "value": 1,
                "unit": "attempts",
                "basis": "illustrative",
                "rationale": (
                    "Generated placeholder; review retry and fallback behavior."
                ),
            },
            "failure_mode": "fail_closed",
            "fallback": (
                "Generated default; define the observable behavior when the AI "
                "path fails."
            ),
            "owner": owner,
            "bounded_recovery": _unsupported(),
            "service_objective": _unsupported(),
        },
        "utility": {
            "expected_benefit": _unsupported(),
            "latency_slo_ms": {
                "value": 30000,
                "unit": "ms",
                "basis": "illustrative",
                "rationale": (
                    "Generated placeholder; replace it with a measured objective."
                ),
            },
            "monthly_budget_usd": {
                "value": 0,
                "unit": "USD/month",
                "basis": "illustrative",
                "rationale": (
                    "Generated placeholder; define the component budget and "
                    "evidence basis."
                ),
            },
            "output_token_limit": {
                "value": 1,
                "unit": "reference_tokens",
                "basis": "illustrative",
                "rationale": (
                    "Generated placeholder; define and test the actual output bound."
                ),
            },
            "resource_bounds": _unsupported(),
        },
        "evaluation": {
            "suite": {
                "path": test_paths[0],
                "sha256": suite_hash,
                "command": command,
                "test_ids": test_ids,
                "population": (
                    "Generated draft; define the evaluated population and exclusions."
                ),
                "evaluated_at": today,
                "evidence": evidence_path,
            },
            "blocking_metrics": {},
            "slices": [],
            "uncertainty_control": _unsupported(),
            "slice_analysis": _unsupported(),
            "oversight": _unsupported(),
        },
        "security": {
            "threat_model": _unsupported(),
            "tenant_isolation": "not_applicable",
            "secrets": _unsupported(),
            "sandbox": _unsupported(),
            "audit": _unsupported(),
        },
        "operations": {
            "alerts": _unsupported(),
            "runbook": _unsupported(),
        },
        "exceptions": [],
    }

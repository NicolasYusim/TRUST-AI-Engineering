"""Command-line interface for applying T.R.U.S.T. to a repository."""

from __future__ import annotations

import argparse
import ast
import datetime as dt
import json
import re
import sys
import uuid
from collections import defaultdict
from pathlib import Path
from typing import Any

from . import __version__
from .privacy import PUBLIC, emit, sensitive
from .snapshot import assert_unchanged, protected_inputs as _protected_inputs, snapshot
from .execution import TIMEOUT, TIMINGS
from .runs import RUN_SOURCE
from .reporting import VERBOSE, Finding, as_sarif, check_output_target, issue, portable_report
from .runs import RUN_ID, enforce_scoring, generate, preflight, review, verify_run, write_json
from .protocol import PROFILE, assessment, scorer_warnings
from .tracking import TRACK, inspect_tracks, track, verify_tracks
from .workspace import TrackedInventoryError, check_inventory, doctor, inventory, placeholders
from .policy import (
    CONFIG_VERSION, POLICY_PATH, SPEC_FILES, STANDARD_20, check_config,
    installed_specs_root, load_policy, normalized_hash, spec_root,
)
from .framework import (
    ALL_CONTROL_PATHS,
    coverage_markdown,
    docs_errors,
    manifest_paths,
    registry_errors,
    run_lint,
    run_verify,
    verify_components,
    _run_adapter,
    _load_repository_specs,
    policy_requirements,
)
from .schema import dotted_get, load_json_yaml, repository_file, sha256_file


LEGACY_SCHEMA_SHA256 = "9b4d4c47060625cc06ed1520fec17788a1f3410902e140383847f48cea17a6c9"


def _plural(count: int, singular: str, plural: str | None = None) -> str:
    return singular if count == 1 else (plural or f"{singular}s")


def _framework_repository(root: Path) -> bool:
    return all(
        (root / relative).exists()
        for relative in (
            "framework/principles.yaml",
            "schema/trust.schema.json",
            "policies/risk-tiers.yaml",
            "trustlib/framework.py",
        )
    )


def _initialized(root: Path) -> bool:
    return _framework_repository(root) or (root / ".trust/config.json").is_file()


def _print_errors(errors: list[str]) -> None:
    for error in errors:
        emit(f"ERROR: {error}", file=sys.stderr)


def _init_project(root: Path, *, minimal=False) -> int:
    if not root.exists() or not root.is_dir():
        emit("Unable to initialize: project directory does not exist.")
        return 2
    if _framework_repository(root):
        emit("T.R.U.S.T. is already initialized in this project.")
        return 0

    try:
        specs_root = installed_specs_root()
    except FileNotFoundError as exc:
        emit(str(exc), file=sys.stderr)
        return 2

    check_config(root)
    upgrades: set[str] = set()
    contents = {}
    previous_schema = None
    conflicts: list[str] = []
    for relative in SPEC_FILES:
        source = specs_root / relative
        target = root / ".trust" / relative
        contents[relative] = source.read_bytes()
        if relative == POLICY_PATH:
            contents[relative] = (json.dumps(load_policy(source, specs_root), indent=2) + "\n").encode()
        if target.exists() and target.read_bytes().replace(b"\r\n", b"\n") != contents[relative].replace(b"\r\n", b"\n"):
            if normalized_hash(target) == {
                "schema/trust.schema.json": "1dc078313cfeb16a9e6c45453646688422717f9f6f1c74bec2a094f4ba19213f",
                "schema/exception.schema.json": "510e361c73172ded706711e5603ca8a04aa2310817c5fec0c6687c3dcb272787",
            }.get(relative):
                upgrades.add(relative)
            elif relative == POLICY_PATH and normalized_hash(target) == STANDARD_20:
                upgrades.add(relative)
            elif relative == "schema/trust.schema.json" and normalized_hash(target) == "136f96b079736446f7513e133b9574461852f385cfaf258eb0b8f8d9c9d9a47":
                upgrades.add(relative)
            elif relative == "schema/trust.schema.json" and normalized_hash(target) in (LEGACY_SCHEMA_SHA256, "9247bff007a499fb574b9d5775be73f5a57f995eff4f6b181f44f4bffe11884b"):
                previous_schema = "0.1.0" if sha256_file(target) == LEGACY_SCHEMA_SHA256 else "0.2.0 preview"
                upgrades.add(relative)
            else:
                conflicts.append(str(target.relative_to(root)))
    if conflicts:
        emit("Unable to initialize: these T.R.U.S.T. files contain local changes:")
        for relative in conflicts:
            emit(f"- {relative}")
        emit("Move or reconcile the files, then run trust init again.")
        emit("Check that Git ignores .trust/runs/ before creating new records.")
        return 1

    for relative, data in contents.items():
        target = root / ".trust" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists() or relative in upgrades:
            target.write_bytes(data)

    ignore = root / ".trust/.gitignore"
    previous = ignore.read_bytes() if ignore.exists() else b""
    if b"/runs/" not in previous.splitlines():
        with ignore.open("ab") as handle:
            if previous and not previous.endswith(b"\n"):
                handle.write(b"\n")
            handle.write(b"/runs/\n")

    config_path = root / ".trust/config.json"
    already_initialized = config_path.exists()
    if not already_initialized:
        config_path.write_text(
            json.dumps(
                {
                    "schema_version": CONFIG_VERSION,
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    for relative in (
        ".trust/components",
        ".trust/exceptions",
        "case-studies/results",
    ):
        (root / relative).mkdir(parents=True, exist_ok=True)

    if POLICY_PATH in upgrades:
        emit("Updated the standard 2.0 policy to 2.1. Re-evaluate policy inputs and required profiles.")
    if previous_schema:
        emit(f"Updated the unmodified {previous_schema} component schema; use manifest format 2.1.")
    if already_initialized:
        emit("T.R.U.S.T. is already initialized in this project.")
    else:
        emit("✓ Initialized T.R.U.S.T. in .trust/")
        if not minimal:
            emit("Next: trust add path/to/ai-component")
    return 0


def _component_id(raw: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "-", raw.lower()).strip("-")
    if not normalized or not normalized[0].isalpha():
        normalized = f"ai-{normalized or 'component'}"
    if len(normalized) == 1:
        normalized = f"{normalized}-component"
    return normalized


def _repository_path(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def _source_files(source: Path, root: Path) -> list[Path]:
    if source.is_file():
        candidates = [source] if source.suffix == ".py" else []
    else:
        candidates = sorted(source.rglob("*.py"))
    selected: list[Path] = []
    for path in candidates:
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        if any(part.startswith(".") for part in path.relative_to(root).parts):
            continue
        try:
            path.resolve().relative_to(root)
        except ValueError:
            continue
        selected.append(path)
    return selected


def _matching_tests(root: Path, component: str, sources: list[Path]) -> list[Path]:
    tests_root = root / "tests"
    if not tests_root.is_dir():
        return []
    tokens = {component.replace("-", "_")}
    tokens.update(path.stem.lower() for path in sources)
    matches: list[Path] = []
    for path in sorted(tests_root.rglob("*.py")):
        if not (path.name.startswith("test") or path.name.endswith("_test.py")):
            continue
        try:
            path.resolve().relative_to(root)
        except ValueError:
            continue
        try:
            content = path.read_text(encoding="utf-8").lower()
        except (OSError, UnicodeDecodeError):
            continue
        if any(token and (token in content or path.stem.lower() in {f"test_{token}", f"{token}_test"})
               for token in tokens):
            matches.append(path)
    return matches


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


def _add_component(
    root: Path,
    raw_path: str,
    requested_name: str | None,
    owner: str,
    runner: str = "unittest",
    dependencies: tuple[str, ...] = (),
    collect_unittest: bool = False,
    test_files: tuple[str, ...] = (),
) -> int:
    if not _initialized(root):
        emit("No T.R.U.S.T. project found in this directory.")
        emit("Run: trust init")
        return 2
    source = (root / raw_path).resolve()
    try:
        source.relative_to(root)
    except ValueError:
        emit("Unable to add component: source path must stay inside the project.")
        return 2
    if not source.exists():
        emit(f"Unable to add component: source path does not exist: {raw_path}")
        return 2
    if len(owner.strip()) < 8 or owner.strip().lower() in {
        "none",
        "n/a",
        "todo",
        "tbd",
    }:
        emit("Unable to add component: --owner must name an accountable team.")
        emit("Use at least 8 characters, for example: --owner agent-platform")
        return 2

    sources = _source_files(source, root)
    if not sources:
        emit(f"No Python source files found under {raw_path}.")
        emit("Pass a Python file or a directory containing Python source files.")
        return 1

    default_name = source.stem if source.is_file() else source.name
    component = _component_id(requested_name or default_name)
    manifest_path = root / ".trust/components" / component / "trust.yaml"
    if manifest_path.exists():
        emit(f"Component already exists: .trust/components/{component}/trust.yaml")
        emit("Choose another name with --name or edit the existing manifest.")
        return 1

    tests = []
    for name in dict.fromkeys(test_files):
        if (not re.fullmatch(r"tests/[A-Za-z0-9_./-]+\.py", name) or ".." in Path(name).parts
                or repository_file(root, name)[1]):
            emit("Each --tests argument must be an existing Python file under tests/.")
            return 2
        tests.append(root / name)
    if not tests:
        tests = _matching_tests(root, component, sources)
    expected_test = root / "tests" / f"test_{component.replace('-', '_')}.py"
    paths = tests or [expected_test]
    targets = [_repository_path(path, root) for path in paths]
    suite_hash = sha256_file(paths[0]) if paths[0].is_file() else "0" * 64
    files = set()
    for name in dependencies:
        if (not re.fullmatch(r"[A-Za-z0-9._/-]+", name) or Path(name).is_absolute()
                or ".." in Path(name).parts or repository_file(root, name)[1]):
            emit("Each --dependency must name an existing project-relative file.")
            return 2
        files.add(Path(name).as_posix())
    if collect_unittest and runner != "unittest":
        emit("--collect-unittest requires the unittest runner.")
        return 2
    if runner == "pytest":
        command = ["python3", "-m", "pytest", *targets]
        if tests:
            ids, problems = _run_adapter(tuple([*command, "--collect-only", "-q"]), root, collect=True)
            if problems or not ids:
                _print_errors(problems or ["pytest collected no tests"])
                return 1
        else:
            ids = [f"{targets[0]}::test_{component.replace('-', '_')}_contract"]
    else:
        command, ids = _unittest_suite(root, targets, component)
        if collect_unittest and tests:
            ids, problems = _run_adapter(tuple(command), root, collect=True)
            if problems or not ids or len(ids) != len(set(ids)):
                _print_errors(problems or ["unittest needs a nonempty set of distinct test IDs"])
                return 1
    manifest = _draft_manifest(
        component, owner, [_repository_path(path, root) for path in sources],
        targets, command, suite_hash, ids,
    )
    if files:
        manifest["implementation"]["dependencies"] = sorted(files)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(manifest, indent=2) + "\n",
        encoding="utf-8",
    )

    emit(f"✓ Added component draft: {component}")
    emit(f"  Manifest: .trust/components/{component}/trust.yaml")
    emit(f"  Source: {len(sources)} {_plural(len(sources), 'Python file')}")
    if tests:
        emit(f"  Tests: {len(tests)} matching {_plural(len(tests), 'file')} found")
    else:
        emit(f"  Tests: none found; expected {_repository_path(expected_test, root)}")
    suite = manifest["evaluation"]["suite"]
    if tests:
        if sensitive(suite["test_ids"]):
            emit("Warning: sensitive test IDs are stored verbatim in this local draft. "
                 "Set neutral pytest ids= and regenerate before sharing.")
        emit(f"  Review test IDs: {', '.join(suite['test_ids'])}")
        if runner == "unittest" and not collect_unittest:
            emit("  IDs are inferred. For inherited tests, use --collect-unittest when adding a trusted project.")
    if dependencies:
        emit(f"  Dependencies: {', '.join(manifest['implementation']['dependencies'])}")
    else:
        emit("  Add model, prompt or data files to implementation.dependencies if applicable.")
    emit("Next: trust check shows the remaining steps. Drafts block CI.")
    return 0


def _manifest_value(path: Path, root: Path) -> dict[str, Any] | None:
    try:
        value = load_json_yaml(path, root)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def _unsupported_controls(manifest: dict[str, Any]) -> list[str]:
    controls: list[str] = []
    for path in ALL_CONTROL_PATHS:
        try:
            if dotted_get(manifest, f"{path}.status") == "unsupported":
                controls.append(path)
        except KeyError:
            continue
    return controls


def _verified_control_count(manifest: dict[str, Any]) -> int:
    count = 0
    for path in ALL_CONTROL_PATHS:
        try:
            count += dotted_get(manifest, f"{path}.status") == "enforced"
        except KeyError:
            continue
    return count


def _actionable_error(error: str, label: str) -> str:
    detail = error.removeprefix(f"{label}: ").replace("$.", "")
    if "changed during evaluation" in detail:
        return detail
    if "evaluation.suite.sha256" in detail:
        return "evaluation suite hash is stale; update the hash and result artifact"
    if "exception is expired" in detail:
        return (
            "control exception has expired; enforce the control or renew "
            "independent approval"
        )
    if "path does not exist" in detail:
        missing = detail.rsplit(": ", 1)[-1]
        return f"referenced evidence is missing: {missing}"
    if "evaluation command failed" in detail:
        return (
            "evaluation suite failed; run its declared command locally and fix "
            "the test"
        )
    if "evidence contains" in detail and ".observed" in detail:
        return (
            f"declared metric differs from the result artifact: {detail}"
        )
    if "tier/policy requires enforced or exception" in detail:
        control = detail.split(".status", 1)[0]
        return f"{control}: add evidence or reference an approved exception"
    return detail


def _print_component_failure(
    component: str,
    relative: str,
    manifest: dict[str, Any] | None,
    errors: list[str],
    root: Path,
    details: bool,
) -> None:
    unsupported = _unsupported_controls(manifest) if manifest else []
    draft = manifest and manifest.get("lifecycle") == "draft"
    if draft:
        emit(f"✗ {component}: manifest is still a draft")
        emit(f"  Edit {relative}")
        if manifest.get("owner") == "unassigned-owner":
            emit("  Set owner to the accountable team.")
        if isinstance(manifest.get("risk"), dict) and manifest["risk"].get("reviewed_by") == "unassigned-reviewer":
            emit("  Set risk.reviewed_by to the reviewer.")
        emit("  Review risk, authority and data scope before activating the component.")
    if unsupported:
        emit(
            f"✗ {component}: {len(unsupported)} "
            f"{_plural(len(unsupported), 'control')} need evidence decisions"
        )
        if draft and not details:
            emit(f"  Start with {unsupported[0]}. See all controls with trust check --details.")
        else:
            by_area: dict[str, list[str]] = defaultdict(list)
            for control in unsupported:
                area, name = control.split(".", 1)
                by_area[area].append(name)
            for area, names in by_area.items():
                emit(f"  - {area}: {', '.join(names)}")
            emit(
                "  Add evidence, use a permitted N/A rationale, or link an approved "
                "exception."
            )

    if manifest:
        implementation = manifest.get("implementation")
        if not isinstance(implementation, dict):
            implementation = {}
        tests = implementation.get("tests", [])
        if not isinstance(tests, list):
            tests = []
        for test_path in tests:
            if not isinstance(test_path, str):
                continue
            if not (root / test_path).is_file():
                emit(f"✗ {component}: test evidence is missing: {test_path}")
        evaluation = manifest.get("evaluation")
        if not isinstance(evaluation, dict):
            evaluation = {}
        if draft and not evaluation.get("blocking_metrics"):
            emit("  Define evaluation.blocking_metrics and its required test IDs.")
        suite = evaluation.get("suite")
        if not isinstance(suite, dict):
            suite = {}
        evidence_path = suite.get("evidence")
        if isinstance(evidence_path, str) and not (root / evidence_path).is_file():
            emit(f"✗ {component}: evaluation result is missing: {evidence_path}")

    filtered: list[str] = []
    for error in errors:
        if "unsupported control requires" in error:
            continue
        if "$.lifecycle: draft manifest cannot pass" in error:
            continue
        if unsupported and "tier/policy requires enforced or exception" in error:
            continue
        action = _actionable_error(error, relative)
        if action not in filtered:
            filtered.append(action)
    for action in filtered:
        emit(f"✗ {component}: {action}")


def _check_project(root: Path, report: dict, details: bool = False) -> int:
    paths = manifest_paths(root)
    if not paths:
        report["findings"].append(issue(root, None, None, "No AI components found", "TRUST.Inventory"))
        emit("✗ No AI components found")
        emit("Run: trust add path/to/ai-component")
        return 1

    emit(f"✓ {len(paths)} AI {_plural(len(paths), 'component')} found")
    verified_controls = 0
    suites, findings = verify_components(paths, root, allow_partial=True, records=report["components"])
    report["commands_run"] = suites
    failed = False
    for path, errors in findings.items():
        relative = _repository_path(path, root)
        component = path.parent.name
        manifest = _manifest_value(path, root)
        if errors:
            problems = [issue(root, relative, component, e, "TRUST.Contract") for e in errors]
            report["findings"].extend(problems)
            failed = True
            _print_component_failure(
                component,
                relative,
                manifest,
                [item["message"] for item in problems],
                root,
                details,
            )
        elif manifest is not None:
            verified_controls += _verified_control_count(manifest)

    if verified_controls:
        emit(
            f"✓ {verified_controls} verified "
            f"{_plural(verified_controls, 'control')}"
        )
    if suites and not failed:
        emit(f"✓ {suites} evaluation {_plural(suites, 'suite')} passed")
    return 1 if failed else 0


def _coverage_matches(path, current):
    if not path.is_file():
        return False
    snapshot = path.read_text(encoding="utf-8")
    # Versions through 0.2.5 publish exactly the same tables without the binding summary.
    before, _, rest = current.partition("## Evidence for enforced controls")
    _, heading, after = rest.partition("## Control resolution")
    previous = re.sub(r"(?m)^- Distinct test IDs across mapped controls: [0-9]+\n", "", current)
    return snapshot in (current, previous) or bool(heading and snapshot == before + heading + after)


def _check_framework(root: Path, report: dict) -> int:
    paths = manifest_paths(root)
    commands, grouped = verify_components(paths, root, records=report["components"])
    report["commands_run"] = commands
    errors = []
    for path, problems in grouped.items():
        for problem in problems:
            finding = issue(root, _repository_path(path, root), path.parent.name, problem, "TRUST.Contract")
            report["findings"].append(finding)
            errors.append(finding["message"])
    extra = [(e, "TRUST.Registry", "registry/models.yaml") for e in registry_errors(root)]
    extra.extend((e, "TRUST.Documentation", None) for e in docs_errors(root))
    if not paths:
        extra.append(("no component manifests found", "TRUST.Inventory", None))
    if paths and not errors:
        snapshot = root / "reports/coverage.md"
        if not _coverage_matches(snapshot, coverage_markdown(root)):
            extra.append(("reports/coverage.md: snapshot differs from trust coverage", "TRUST.Coverage", "reports/coverage.md"))
    for message, rule, file in extra:
        first = message.split(": ", 1)[0]
        if not file and (root / first).is_file():
            file = first
        errors.append(message)
        report["findings"].append(issue(root, file, None, message, rule))
    if errors:
        _print_errors(errors)
        return 1
    return 0


def _required_run(value):
    key, separator, run_id = value.partition("=")
    if not separator or not re.fullmatch(r"[a-z][a-z0-9-]+:" + PROFILE, key) or key.split(":", 1)[1].strip() != key.split(":", 1)[1]:
        raise argparse.ArgumentTypeError("expected COMPONENT:PROFILE=RUN_ID")
    if not RUN_ID.fullmatch(run_id):
        raise argparse.ArgumentTypeError("expected a lowercase UUID for RUN_ID")
    return (*key.split(":"), run_id)


def _check_runs(root, requirements, report, args):
    """Verify explicitly selected records against the same inventory as the gate."""
    for component, profile, run_id in requirements:
        matches = [path for path, item in report["components"].items() if item["component"] == component]
        path = matches[0] if len(matches) == 1 else None
        result = {"component": component, "profile": profile, "run_id": run_id, "decision": "failed"}
        checks = set()
        if args.require_dataset:
            checks.add("dataset")
        if args.require_independent_scoring:
            checks.add("independent_scoring")
        if args.require_signature or args.signature_mode != "exact-commit":
            checks.add("signature")
        verification = {}
        result.update(signature_verified=False, requested_checks=sorted(checks), applied_checks=[],
                      policy_checks=[], checks=[])
        report["required_runs"].append(result)
        label = f"{component}:{profile}"
        try:
            if path is None:
                raise ValueError("expected exactly one matching component")
            record = verify_run(root, path, run_id, expected_profile=profile, allowed_signers=args.require_signature,
                                signature_mode=args.signature_mode, verification=verification)
            result.update(verification)
            if record["spec"]["component"] != component:
                raise ValueError("component identity changed during verification")
            result["gates"], result["case_coverage"], problems = assessment(root, record["spec"], record["evidence"])
            if problems:
                raise ValueError("evaluation failed: " + ", ".join(problems))
            for key, gate in result["gates"].items():
                if "warning" in gate:
                    emit(f"Warning: {label} {key}: {gate['warning']}", file=sys.stderr)
            result["checks"] = sorted(checks | set(result["policy_checks"]))
            for check in sorted(checks - set(result["applied_checks"])):
                result["applied_checks"].append(check)
                enforce_scoring(result["gates"], result["case_coverage"], {check})
            result["run_sha256"] = record["sha256"]
            result["approval_digest"] = record.get("approval_digest")
            if record["status"] != "passed":
                raise ValueError("evaluation failed")
        except (ValueError, OSError, KeyError, TypeError) as exc:
            result.update(verification)
            result["checks"] = sorted(checks | set(result["policy_checks"]))
            message = Finding(f"{label}: {exc}", "TRUST.RequiredRun", subject=profile)
            report["findings"].append(issue(root, path, component, message, message.rule))
            emit(f"✗ {message}")
        else:
            result["decision"] = "passed"
            emit(f"✓ {label}: required run passed")


class _UsageError(ValueError):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise _UsageError(message)


def _seconds(value):
    if not re.fullmatch(r"[1-9][0-9]{0,5}", value) or int(value) > 86400:
        raise argparse.ArgumentTypeError("timeout must be 1 to 86400 seconds")
    return int(value)


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="trust")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--root",
        type=Path,
        default=Path.cwd(),
        help=argparse.SUPPRESS,
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("demo", help="replay a model change in a temporary offline project")
    init = subparsers.add_parser("init", help="initialize T.R.U.S.T. in this repository")
    init.add_argument("--minimal", action="store_true", help="start with file fingerprints and tests only")
    privacy = subparsers.add_parser("privacy", help="scan metadata, selected files or staged blobs without printing values")
    privacy.add_argument("--staged", action="store_true")
    privacy.add_argument("paths", nargs="*")
    explain = subparsers.add_parser("explain", help="trace a declared file to its saved evidence")
    explain.add_argument("path")
    ingest = subparsers.add_parser("import", help="summarize an external result without certifying its provenance")
    ingest.add_argument("provider", choices=("promptfoo", "deepeval"))
    ingest.add_argument("file", type=Path)
    tracking = subparsers.add_parser("track", help="pin a file and passing tests without asserting controls")
    tracking.add_argument("path")
    tracking.add_argument("--tests", action="append", metavar="FILE")
    tracking.add_argument("--dependency", action="append", default=[], metavar="FILE")
    tracking.add_argument("--runner", choices=("unittest", "pytest"))
    tracking.add_argument("--replace-scope", action="store_true", help="replace tests and dependencies during --refresh")
    tracking.add_argument("--refresh", action="store_true", help="explicitly replace the reviewed baseline")
    add_parser = subparsers.add_parser(
        "add",
        help="create an evidence-safe draft manifest for an AI component",
    )
    add_parser.add_argument("path")
    add_parser.add_argument("--runner", choices=("unittest", "pytest"), default="unittest")
    add_parser.add_argument("--collect-unittest", action="store_true",
                            help="import trusted test modules to collect inherited and dynamic unittest IDs")
    add_parser.add_argument("--tests", action="append", default=[], metavar="FILE",
                            help="select explicit test files instead of automatic discovery (repeatable)")
    add_parser.add_argument("--dependency", action="append", default=[], metavar="FILE",
                            help="include a model, prompt or data file in the fingerprint (repeatable)")
    add_parser.add_argument("--name")
    add_parser.add_argument("--owner", default="unassigned-owner")

    diagnose = subparsers.add_parser("doctor", help="inspect evidence and project settings without running project code")
    diagnose.add_argument("--privacy", action="store_true", help="fail on sensitive project metadata or visible raw runs")
    diagnose.add_argument("--strict", action="store_true", help="also fail on recommendations")
    subparsers.add_parser("inventory", help="print component IDs and paths for .trust/inventory.json")
    lint_parser = subparsers.add_parser(
        "lint", help="validate manifest declarations and policy semantics"
    )
    lint_parser.add_argument("paths", nargs="*")
    lint_parser.add_argument("--strict", action="store_true", help="reject draft placeholders and ambiguous scoring")
    verify_parser = subparsers.add_parser(
        "verify",
        help="verify evidence, hashes, results, exceptions, and run eval suites",
    )
    verify_parser.add_argument("paths", nargs="*")
    coverage_parser = subparsers.add_parser(
        "coverage", help="report resolved control status"
    )
    coverage_parser.add_argument("--strict", action="store_true", help="also verify all tracked targets")
    coverage_parser.add_argument("--check", metavar="PATH")
    subparsers.add_parser("docs", help="check canonical docs and local links")
    registry_parser = subparsers.add_parser(
        "registry", help="validate model registry"
    )
    registry_parser.add_argument("action", choices=["lint"])
    check_parser = subparsers.add_parser(
        "check", help="verify component claims and return a repository decision"
    )
    check_parser.add_argument("--require-dataset", action="store_true", help="require reviewed cases for each required run")
    check_parser.add_argument("--require-independent-scoring", action="store_true",
                              help="require case-level recomputation for each required gate")
    check_parser.add_argument("--invocation-id", help="public CI invocation identifier")
    check_parser.add_argument("--require-explicit-controls", action="store_true",
                              help="require explicit test IDs on executable high and critical risk controls")
    check_parser.add_argument("--require-measurements", action="store_true", help="require version 1.2 measurement contracts")
    check_parser.add_argument("--require-inventory", action="store_true", help="require a checked-in .trust/inventory.json")
    check_parser.add_argument("--require-run", action="append", default=[],
                              metavar="COMPONENT:PROFILE=RUN_ID",
                              help="also require a specific passing evaluation run (repeatable)")
    check_parser.add_argument("--details", action="store_true", help="list every unresolved draft control")
    check_parser.add_argument("--json-out", type=Path)
    check_parser.add_argument("--sarif-out", type=Path)
    verify_parser.add_argument("--run-id")
    compare = subparsers.add_parser("compare", help="compare outcomes from two completed evaluation runs")
    for command in (verify_parser, check_parser, compare):
        command.add_argument("--signature-mode", choices=("exact-commit", "verified-inputs"), default="exact-commit",
                             help="verified-inputs requires a signature and the original Git commit")
        command.add_argument("--require-signature", type=Path, metavar="ALLOWED_SIGNERS",
                             help="verify a signed run against this trusted OpenSSH allowed signers file")
    evaluation = subparsers.add_parser("eval").add_subparsers(dest="operation", required=True)
    prepare = evaluation.add_parser("preflight", help="check an isolated evaluation without starting the producer")
    prepare.add_argument("manifest")
    prepare.add_argument("--profile")
    prepare.add_argument("--check-imports", action="store_true", help="probe module availability in both interpreters")
    prepare.add_argument("--collect", action="store_true", help="import trusted tests to verify collection")
    run = evaluation.add_parser("run", help="produce an immutable evaluation run")
    run.add_argument("manifest")
    run.add_argument("--profile")
    sign = evaluation.add_parser("sign", help="attest to a verified measurement on the current Git revision")
    sign.add_argument("manifest")
    sign.add_argument("--run-id", required=True)
    sign.add_argument("--key", type=Path, required=True)
    sign.add_argument("--evaluator-version", required=True)
    renew = evaluation.add_parser("review", help="accept current approvals for a verified measurement")
    renew.add_argument("manifest")
    renew.add_argument("--run-id", required=True)
    renew.add_argument("--accept-current-exceptions", action="store_true", required=True)
    runtime = subparsers.add_parser("runtime").add_subparsers(dest="operation", required=True)
    demo = runtime.add_parser("demo", help="exercise SQLite permit revocation and lost-response recovery")
    demo.add_argument("manifest")
    demo.add_argument("--profile", default="offline")
    compare.add_argument("left")
    compare.add_argument("right")
    compare.add_argument("--align-by-id", action="store_true", help="compare unique cases independent of order")
    for command in (compare, verify_parser, check_parser, sign, renew):
        command.add_argument("--run-source", choices=("auto", "local", "published"), default="auto")
    for command in (tracking, add_parser, check_parser, verify_parser, coverage_parser, run, prepare, demo):
        command.add_argument("--timeout", type=_seconds, default=60, help="seconds per test or collection command")
        command.add_argument("--timings", action="store_true", help="emit command diagnostics to stderr as JSON")
    for command in (add_parser, check_parser, compare, verify_parser, run, prepare, tracking, explain):
        command.add_argument("--public", action="store_true", help="hide parameter groups and private comparison details")
    for command in (add_parser, verify_parser, coverage_parser, run, demo, check_parser):
        command.add_argument("--verbose", action="store_true",
                             help="show raw subprocess diagnostics locally (may include private data)")
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        args = build_parser().parse_args(argv)
    except _UsageError:
        # Parse only unambiguous destinations. Never run checks on malformed arguments.
        if "check" not in argv:
            emit("Invalid arguments. See trust --help.", file=sys.stderr)
            return 2
        recovery = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
        recovery.add_argument("--root", type=Path, default=Path.cwd(), nargs="?", const=Path.cwd())
        for flag in ("--json-out", "--sarif-out"):
            recovery.add_argument(flag, type=Path, nargs="?")
        recovery.add_argument("--invocation-id", nargs="?")
        args, _ = recovery.parse_known_args(argv)
        args.command = "check"
        args.require_run = []
        args.parse_error = "Invalid arguments. See trust check --help."
    timeout = TIMEOUT.set(getattr(args, "timeout", 60))
    timings = TIMINGS.set([])
    source = RUN_SOURCE.set(getattr(args, "run_source", "auto"))
    public = PUBLIC.set(getattr(args, "public", False))
    token = VERBOSE.set(getattr(args, "verbose", False) and not PUBLIC.get())
    try:
        return _dispatch(args)
    except (ValueError, OSError, TypeError, KeyError, AttributeError, IndexError,
            OverflowError, RecursionError, re.error) as exc:
        _print_errors([str(exc) if isinstance(exc, ValueError) else "invalid configuration or unreadable project data"])
        return 1
    finally:
        if getattr(args, "timings", False):
            print(json.dumps(TIMINGS.get()), file=sys.stderr)
        TIMEOUT.reset(timeout)
        TIMINGS.reset(timings)
        RUN_SOURCE.reset(source)
        VERBOSE.reset(token)
        PUBLIC.reset(public)


def _report_destinations(root, args):
    """Keep independent safe destinations even if the other report cannot be delivered."""
    error = None
    try:
        protected = _protected_inputs(root)
        if getattr(args, "require_signature", None):
            protected.add(args.require_signature.resolve())
    except (ValueError, OSError, RuntimeError):
        args.json_out = args.sarif_out = None
        return "Cannot resolve protected report inputs"
    accepted = set()
    for kind in ("json", "sarif"):
        field = kind + "_out"
        path = getattr(args, field)
        if path is None:
            continue
        try:
            resolved = path.resolve()
            if resolved in accepted:
                raise ValueError("JSON and SARIF require different output paths")
            if path.is_symlink() or resolved in protected or any(
                    folder in resolved.parents for folder in (root / ".trust/runs", root / "case-studies/runs")):
                raise ValueError("report destination overlaps project configuration, evidence or a protected input")
            check_output_target(path, kind)
            accepted.add(resolved)
        except (OSError, ValueError, RuntimeError) as exc:
            error = str(exc) if isinstance(exc, ValueError) else "invalid report destination"
            setattr(args, field, None)
    return error


def _deliver(report, args):
    """Stage both formats before replacing either previous decision."""
    from tempfile import TemporaryDirectory
    from contextlib import ExitStack

    with ExitStack() as stack:
        staged = []
        for path, data in ((args.sarif_out, as_sarif(report) if args.sarif_out else None), (args.json_out, report)):
            if path:
                path.parent.mkdir(parents=True, exist_ok=True)
                folder = stack.enter_context(TemporaryDirectory(dir=path.parent))
                source = Path(folder) / "report"
                write_json(source, data)
                staged.append((source, path))
        for source, path in staged:
            check_output_target(path, "json" if path == args.json_out else "sarif")
            source.replace(path)


def _dispatch(args) -> int:
    root = args.root.resolve()

    if args.command == "privacy":
        from .inspection import privacy_command
        return privacy_command(root, args.paths, args.staged)
    if args.command == "explain":
        from .explain import explain
        return explain(root, args.path)
    if args.command == "import":
        from .imports import import_results
        print(json.dumps(import_results(args.provider, root / args.file), indent=2))
        return 0
    if args.command == "demo":
        from .demo import demonstrate
        return demonstrate()
    if args.command == "init":
        code = _init_project(root, minimal=args.minimal)
        if not code and args.minimal and not (root / TRACK).exists():
            write_json(root / TRACK, {"schema_version": "1.0", "targets": {}})
            emit("Track a file with trust track model.json --tests tests/test_model.py")
        return code
    if args.command == "track":
        if not _initialized(root):
            raise ValueError("run trust init --minimal first")
        _load_repository_specs(root)
        count = track(root, args)
        emit(f"Recorded a baseline with {count} passing test(s). No control claims.")
        return 0
    if args.command == "add":
        check_config(root)
        return _add_component(root, args.path, args.name, args.owner, args.runner,
                              tuple(args.dependency), args.collect_unittest, tuple(args.tests))
    if args.command != "check" and not _initialized(root):
        emit("No T.R.U.S.T. project found in this directory.")
        emit("Run: trust init")
        return 2

    if args.command == "verify" and (args.require_signature or args.signature_mode != "exact-commit") and not args.run_id:
        raise ValueError("--require-signature requires --run-id")
    initial = snapshot(root) if args.command == "verify" and not args.paths and not args.run_id else None
    if (args.command in ("lint", "verify") and not args.paths and not getattr(args, "run_id", None)
            and (root / TRACK).is_file()):
        _load_repository_specs(root)
        paths = manifest_paths(root)
        check_inventory(root, paths)
        if args.command == "lint":
            inspect_tracks(root)
        else:
            report = {"commands_run": 0, "findings": []}
            if not verify_tracks(root, report):
                return 1
            assert_unchanged(root, initial)
        emit("OK: tracked targets")
        if not paths:
            return 0
    if args.command == "doctor" and (root / TRACK).is_file():
        from .workspace import privacy_errors, run_warning
        _load_repository_specs(root)
        check_inventory(root, manifest_paths(root))
        inspect_tracks(root)
        if manifest_paths(root):
            return doctor(root, manifest_paths(root), args.strict, privacy=args.privacy)
        warnings = list(privacy_errors(root, [])) if args.privacy else []
        if args.privacy and run_warning(root):
            warnings.append(run_warning(root))
        _print_errors(warnings)
        emit("Tracked inputs inspected. Static checks only.")
        return int(bool(warnings))
    if args.command == "doctor":
        return doctor(root, manifest_paths(root), args.strict, privacy=args.privacy)
    if args.command == "inventory":
        emit(json.dumps(inventory(root, manifest_paths(root)), indent=2))
        return 0

    if args.command in ("eval", "compare", "runtime") or (args.command == "verify" and args.run_id):
        try:
            if args.command == "runtime":
                from .runtime import demonstration
                emit(json.dumps(demonstration(root, args.manifest, args.profile), indent=2))
                return 0
            if args.command == "compare":
                from .comparison import compare_runs
                comparison = compare_runs(root, args.left, args.right, allowed_signers=args.require_signature,
                                          signature_mode=args.signature_mode, align_by_id=args.align_by_id)
                print(json.dumps(portable_report(comparison, root), indent=2))
                return 0
            if args.command == "eval" and args.operation == "preflight":
                spec = preflight(root, args.manifest, args.profile, collect=args.collect, imports=args.check_imports)
                mode = "collected" if args.collect else "declared"
                emit(f"OK: {spec['profile_name']}, {len(spec['subject_inputs'])} inputs, "
                      f"{len(spec['test_ids'])} required tests {mode}. Producer not run.")
                return 0
            if args.command == "eval" and args.operation == "sign":
                from .provenance import sign_run
                sign_run(root, args.manifest, args.run_id, args.key, args.evaluator_version)
                emit(f"Signed {args.run_id} for the current Git revision.")
                return 0
            if args.command == "eval" and args.operation == "review":
                record = review(root, args.manifest, args.run_id)
            elif args.command == "eval":
                record = generate(root, args.manifest, args.profile)
            else:
                if len(args.paths) != 1:
                    raise ValueError("verify --run-id requires exactly one manifest")
                record = verify_run(root, args.paths[0], args.run_id, allowed_signers=args.require_signature,
                                    signature_mode=args.signature_mode)
            emit(f"{record['run_id']} {record['status']}")
            if record["status"] in ("passed", "failed"):
                gates, counts, problems = assessment(root, record["spec"], record["evidence"])
                for key, gate in gates.items():
                    if "warning" in gate:
                        emit(f"Warning: {key}: {gate['warning']}", file=sys.stderr)
            if record["status"] == "failed":
                _print_errors(problems or ["evaluation failed its metrics or required tests"])
                if counts["binding"] == "dataset":
                    emit(f"Cases expected {counts['expected']}, received {counts['received']}, "
                         f"missing {counts['missing']}, extra {counts['extra']}")
            elif record.get("error"):
                _print_errors([record["error"]])
            return 0 if record["status"] == "passed" else 1
        except (ValueError, OSError, KeyError) as exc:
            _print_errors([str(exc)])
            return 1
    if args.command == "lint":
        count, errors = run_lint(args.paths, root=root)
        if errors:
            _print_errors(errors)
            return 1
        paths = [root / name for name in args.paths] if args.paths else manifest_paths(root)
        warnings = [f"{_repository_path(path, root)}: {message}" for path in paths
                    for message in placeholders(load_json_yaml(path, root))]
        for path in paths:
            warnings.extend(f"{_repository_path(path, root)}: {message}" for message in
                            scorer_warnings(root, load_json_yaml(path, root)["evaluation"]))
        if warnings and args.strict:
            _print_errors(warnings)
            return 1
        for warning in warnings:
            emit(f"Warning: {warning}")
        emit(f"OK: {count} component declaration(s)")
        return 0
    if args.command == "verify":
        count, commands, errors = run_verify(args.paths, root=root)
        if initial is not None:
            assert_unchanged(root, initial)
        if errors:
            _print_errors(errors)
            return 1
        emit(
            f"OK: {count} component evidence contract(s), "
            f"{commands} unique evaluation command(s)"
        )
        return 0
    if args.command == "coverage":
        paths = manifest_paths(root)
        tracked = (root / TRACK).is_file()
        initial = snapshot(root)
        details = ""
        if tracked:
            from .tracking import load_tracks
            count = len(load_tracks(root)["targets"])
            details = f"\n## Tracked targets\n\n{count} target(s). File tracking makes no control claims. "
            if args.strict:
                check_inventory(root, paths)
                if not verify_tracks(root, {"commands_run": 0, "findings": []}):
                    return 1
                details += "Tests and fingerprints verified.\n"
            else:
                details += "Excluded from this component report. Run trust coverage --strict to verify.\n"
                emit("Component scope only. Tracked files were not verified.", file=sys.stderr)
        _, _, errors = run_verify(root=root) if paths or not tracked else (0, 0, [])
        assert_unchanged(root, initial)
        if errors:
            _print_errors(errors)
            return 1
        rendered = (coverage_markdown(root) if paths else "# Component coverage\n\nNo components.\n") + details
        if args.check:
            target = root / args.check
            if not _coverage_matches(target, rendered):
                emit(
                    f"ERROR: coverage snapshot differs: {args.check}",
                    file=sys.stderr,
                )
                return 1
            emit(f"OK: coverage snapshot matches {args.check}")
            return 0
        emit(rendered, end="")
        return 0
    if args.command == "docs":
        if not _framework_repository(root):
            emit(
                "The docs command is only available in the T.R.U.S.T. source "
                "repository."
            )
            return 2
        errors = docs_errors(root)
        if errors:
            _print_errors(errors)
            return 1
        emit("OK: canonical documentation and local links")
        return 0
    if args.command == "registry":
        if not _framework_repository(root):
            emit(
                "The registry command is only available in the T.R.U.S.T. "
                "source repository."
            )
            return 2
        errors = registry_errors(root)
        if errors:
            _print_errors(errors)
            return 1
        emit("OK: model registry")
        return 0
    if args.command == "check":
        report = {"schema_version": "1.1", "check_id": str(uuid.uuid4()), "tool": "T.R.U.S.T.",
                  "root": ".", "components": {}, "required_runs": [], "findings": [], "commands_run": 0}
        framework = _framework_repository(root)
        argument_error = getattr(args, "parse_error", None)
        try:
            requirements = [_required_run(value) for value in args.require_run]
        except argparse.ArgumentTypeError as exc:
            requirements = []
            argument_error = str(exc)
        if not argument_error and not requirements and (args.require_dataset or args.require_independent_scoring
                                                        or args.require_signature or args.signature_mode != "exact-commit"):
            argument_error = "Scoring requirements need at least one --require-run"
        if args.invocation_id is not None:
            if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}", args.invocation_id) or sensitive(args.invocation_id):
                argument_error = "Invalid public invocation ID"
            else:
                report["invocation_id"] = args.invocation_id
        if args.json_out or args.sarif_out:
            argument_error = _report_destinations(root, args) or argument_error
        try:
            if argument_error:
                raise ValueError(argument_error)
            if not _initialized(root):
                raise ValueError("No T.R.U.S.T. project found in this directory. Run: trust init")
            _, policy, _ = _load_repository_specs(root)
            if any(rule.get("required_run_checks") for group in ("tiers", "authority_controls")
                   for rule in policy[group].values()):
                for path in manifest_paths(root):
                    manifest = load_json_yaml(path, root)
                    if (policy_requirements(manifest, policy, "required_run_checks")
                            and not any(c == manifest["component"] for c, _, _ in requirements)):
                        raise ValueError(f"{path.parent.name}: policy requires a selected run. Use --require-run.")
            selected = [key for _, _, key in requirements]
            initial = snapshot(root, selected)
            check_inventory(root, manifest_paths(root), args.require_inventory)
            tracked = (root / TRACK).is_file()
            if tracked:
                tracked_digest = sha256_file(root / TRACK)
            if tracked and not manifest_paths(root) and not framework:
                if args.require_explicit_controls or args.require_measurements or requirements:
                    raise ValueError("component requirements need full manifests")
                code = 0
            else:
                code = _check_framework(root, report) if framework else _check_project(root, report, args.details)
            if tracked:
                if sha256_file(root / TRACK) != tracked_digest:
                    raise ValueError("tracking baseline changed during evaluation")
                if not verify_tracks(root, report):
                    code = 1
                emit(f"{len(report['tracked'])} tracked target(s) checked for freshness and passing tests.")
            if args.require_explicit_controls:
                for path, component in report["components"].items():
                    if component.get("consequence_tier") not in ("high", "critical"):
                        continue
                    for key, binding in component["control_bindings"].items():
                        if binding == "inferred":
                            error = Finding(f"{path}: {key} requires explicit test IDs", "TRUST.InferredControl",
                                            "$." + key, subject=key)
                            report["findings"].append(issue(root, path, component["component"], error, error.rule))
                            _print_errors([error])
                            code = 1
            if args.require_measurements:
                for path, component in report["components"].items():
                    if component.get("measurement_binding") == "legacy":
                        message = "Re-evaluate this component with result 1.2 measurement contracts"
                        report["findings"].append(issue(root, path, component["component"], message, "TRUST.LegacyEvidence"))
                        _print_errors([f"{path}: {message}"])
                        code = 1
            _check_runs(root, requirements, report, args)
            assert_unchanged(root, initial, selected)
        except TrackedInventoryError as exc:
            for name in exc.targets or [TRACK]:
                message = Finding(f"{name}: tracked inventory differs. Review trust inventory before updating the pin.",
                                  "TRUST.TrackedInventoryChanged", subject=name)
                report["findings"].append(issue(root, ".trust/inventory.json", None, message, message.rule))
                report.setdefault("tracked", {})[name] = dict(decision="failed", required_tests={}, fingerprint=None)
                _print_errors([message])
            code = 1
        except (ValueError, OSError, TypeError, KeyError, AttributeError, IndexError,
                OverflowError, RecursionError, re.error) as exc:
            message = str(exc) if isinstance(exc, ValueError) else "invalid configuration or unreadable project data"
            report["findings"].append(issue(root, None, None, message, "TRUST.Configuration"))
            _print_errors([message])
            code = 2 if argument_error else 1
        if any(run["decision"] == "failed" for run in report["required_runs"]):
            code = 1
        report["decision"] = "passed" if code == 0 else "failed"
        failed = {i["component"] for i in report["findings"]}
        for component in report["components"].values():
            for metric in [*component["metrics"].values(), *component.get("slices", [])]:
                if metric["decision"] == "passed":
                    statuses = [component["required_tests"].get(key, "not_run") for key in metric["test_ids"]]
                    if any(value != "passed" for value in statuses):
                        metric["decision"] = "not_run" if "not_run" in statuses else "failed"
            if component["component"] in failed:
                component["decision"] = "failed"
            elif component["required_tests"] and all(status == "passed" for status in component["required_tests"].values()):
                component["decision"] = "passed"
            else:
                component["decision"] = "not_run"
            component["control_outcomes"] = {
                key: {test: component["required_tests"].get(test, "not_run") for test in tests}
                for key, tests in component.get("control_tests", {}).items()
            }
        report["commands"] = TIMINGS.get()
        report = portable_report(report, root)
        try:
            _deliver(report, args)
        except (OSError, ValueError):
            message = "Could not write all requested reports. Check output directories and permissions."
            _print_errors([message])
            report["decision"] = "failed"
            report["findings"].append(issue(root, None, None, message, "TRUST.ReportWrite"))
            # Publish a consistent failure to every destination still available.
            for path, data in ((args.json_out, report), (args.sarif_out, as_sarif(report))):
                if path:
                    try:
                        check_output_target(path, "json" if path == args.json_out else "sarif")
                        write_json(path, data)
                    except (OSError, ValueError):
                        pass
            return 2
        if framework and not code:
            emit(f"OK: {len(report['components'])} manifests, evidence, {report['commands_run']} "
                  "evaluation command(s), registry, docs, links, and coverage")
        else:
            emit(f"\nTRUST check {'failed' if code else 'passed'}")
        return code
    return 2

"""Produce and verify immutable local evaluation runs against a reviewed manifest."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import uuid
from contextvars import ContextVar
from pathlib import Path

from .evidence import subject_paths
from .decisions import HARD_OUTCOMES, extra_failures
from .framework import policy_requirements
from .framework import COMPARATORS, _load_repository_specs, _run_adapter, _verify_exceptions, lint_manifest
from .privacy import match_tests
from .schema import load_json_yaml, repository_file, sha256_file, strict_json, validate_schema
from .reporting import runner_detail
from .policy import installed_specs_root, spec_root
from .protocol import assessment, profile_contract
from .preflight import check_imports, check_inputs, check_interpreter, copy_inputs
from .telemetry import validate_batches
from .workspace import run_warning


def digest(value):
    encoded = json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode()).hexdigest()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            json.dump(value, handle, indent=2, allow_nan=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        except BaseException:
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def local_file(root, name):
    if not isinstance(name, str) or Path(name).is_absolute() or ".." in Path(name).parts:
        raise ValueError(f"expected repository-relative path: {name!r}")
    path, error = repository_file(root, name)
    if error:
        raise ValueError(f"{name}: {error}")
    return path


def specification(root, manifest_path, profile_name=None):
    path = local_file(root, manifest_path)
    manifest_path = path.relative_to(root.resolve()).as_posix()
    manifest = load_json_yaml(path, root)
    schema, policy, exceptions = _load_repository_specs(root)
    # Validate the manifest as a whole, but resolve only this profile's external files.
    evaluation = manifest.get("evaluation") if isinstance(manifest, dict) else None
    generation = evaluation.get("generation") if isinstance(evaluation, dict) else None
    selected = profile_name or (generation.get("default") if isinstance(generation, dict) else None)
    problems = lint_manifest(path, schema, policy, root=root, exception_schema=exceptions,
                             check_observed=False, selected_profile=selected)
    if not problems:
        problems.extend(_verify_exceptions(manifest, policy, root, manifest_path))
    if problems:
        raise ValueError("\n".join(problems))
    if not generation:
        raise ValueError("component has no evaluation.generation declaration")
    name = profile_name or generation["default"]
    profile = generation["profiles"].get(name)
    if not profile:
        raise ValueError(f"unknown evaluation profile: {name}")
    protocol, dataset, command, tests, inputs, gates = profile_contract(root, manifest["evaluation"], name)
    files = subject_paths(manifest) | {profile["producer"], profile["protocol"], dataset, *inputs}
    policy_dir = ".trust/" if (root / ".trust/config.json").is_file() else ""
    files.add(policy_dir + "policies/risk-tiers.yaml")
    bindings = path.with_name("control-tests.json")
    if bindings.is_file() and policy_requirements(manifest, policy, "required_executable_controls"):
        files.add(bindings.relative_to(root.resolve()).as_posix())
    hashes = {f: sha256_file(local_file(root, f)) for f in sorted(files)}
    return {"component": manifest["component"], "manifest": manifest_path, "contract_digest": digest(manifest),
            "profile_name": name, "profile": profile["configuration"], "producer": profile["producer"],
            "protocol": protocol, "suite_path": dataset, "subject_inputs": hashes, "subject_fingerprint": digest(hashes),
            "command": command, "test_ids": tests, "gates": gates}


def preflight(root, manifest_path, name=None, *, collect=False, imports=False):
    spec = specification(root, manifest_path, name)
    dependencies = check_inputs(root, spec)
    with tempfile.TemporaryDirectory(prefix="trust-preflight-") as work:
        checkout = Path(work) / "inputs"
        copy_inputs(root, spec, checkout)
        check_interpreter(spec["command"], work)
        if imports:
            check_imports(dependencies, spec["command"], work)
        if collect:
            command = list(spec["command"])
            if command[2] == "pytest":
                command[3:3] = ["--collect-only", "-q"]
            ids, errors = _run_adapter(tuple(command), checkout, collect=True)
            if errors or len(set(ids)) != len(ids) or set(spec["test_ids"]) - set(match_tests(spec["test_ids"], dict.fromkeys(ids))):
                raise ValueError("isolated collection failed or omitted required test IDs. Review protocol inputs.")
    return spec


def decision(spec, evidence, outcomes, *, root=None, runner_errors=()):
    if not isinstance(outcomes, dict):
        raise ValueError("invalid test outcomes")
    if not isinstance(evidence, dict) or not isinstance(evidence.get("values"), dict):
        raise ValueError("producer did not report a metrics mapping")
    validate_batches(evidence)
    results, _, failed = assessment(root, spec, evidence)
    for key, result in results.items():
        if result["actual"] is None:
            continue
        actual = result["actual"]
        # Precision governs serialization only. Always compare the full score to the gate.
        if actual != result["reported"] and (
                "precision" not in result or round(actual, result["precision"]) != result["reported"]):
            failed.append(f"{key}: reported value differs from {result['scorer']} score")
        if not COMPARATORS[result["comparator"]](actual, result["threshold"]):
            failed.append(f"{key}: {actual} does not satisfy {result['comparator']} {result['threshold']}")
    for test in spec["test_ids"]:
        if outcomes.get(test) != "passed":
            failed.append(f"{test}: {outcomes.get(test, 'missing')}")
    # Historical runners already recorded a nonzero exit in runner_errors.
    # Keep those failure lists reproducible, including their original order.
    if not runner_errors:
        failed.extend(f"{name}: {status}" for name, status in extra_failures(spec["test_ids"], outcomes))
    return failed


def finish(record):
    record["finished_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
    record["sha256"] = digest(record)
    return record


def approval_digest(root, manifest_path):
    """Keep mutable exception approvals separate from the measured model inputs."""
    manifest = load_json_yaml(local_file(root, manifest_path), root)
    approvals = {}
    for key in manifest["exceptions"]:
        path = spec_root(root) / "exceptions" / f"{key}.yaml"
        entry = load_json_yaml(path, root)
        approvals[key] = {"record": sha256_file(path),
                          "evidence": {f: sha256_file(local_file(root, f)) for f in entry["evidence"]}}
    return digest(approvals) if approvals else None


def warn_before_saving(root):
    warning = run_warning(root)
    if warning:
        print("Warning: " + warning, file=sys.stderr)


def generate(root, manifest_path, name=None):
    spec = specification(root, manifest_path, name)
    check_inputs(root, spec)
    approval = approval_digest(root, manifest_path)
    warn_before_saving(root)
    run_id = str(uuid.uuid4())
    directory = root / ".trust/runs" / run_id
    directory.mkdir(parents=True, exist_ok=False)
    record = {"schema_version": "1.0", "run_id": run_id, "started_at": dt.datetime.now(dt.timezone.utc).isoformat(),
              "status": "incomplete", "spec": spec}
    if approval:
        record["approval_digest"] = approval
    path = directory / "run.json"
    write_json(path, record)  # Durable even after abrupt termination.
    try:
        with tempfile.TemporaryDirectory(prefix="trust-evaluation-") as work:
            checkout = Path(work) / "inputs"
            copy_inputs(root, spec, checkout)
            check_interpreter(spec["command"], work)
            producer = local_file(checkout, spec["producer"])
            request = {**spec, "run_id": run_id, "root": str(checkout)}
            proc = subprocess.run([sys.executable, str(producer)], cwd=work, input=json.dumps(request),
                                  capture_output=True, text=True, timeout=900)
            if proc.returncode:
                runner_detail(proc.stderr)
                raise ValueError(f"evaluation producer failed ({proc.returncode})")
            try:
                evidence = strict_json(proc.stdout)
            except (ValueError, RecursionError) as exc:
                runner_detail(str(exc))
                raise ValueError("evaluation producer returned invalid JSON") from exc
            decision(spec, evidence, {}, root=root)  # Validate observations before starting contract tests.
            # Published Codex evidence identifies the adapter without fingerprinting its host.
            adapter = evidence.get("adapter")
            if isinstance(adapter, str) and adapter.startswith("codex-cli "):
                evidence["adapter"] = "codex-cli"
            evidence_path = Path(work) / "observed.json"
            write_json(evidence_path, evidence)
            outcomes, errors = _run_adapter(tuple(spec["command"]), checkout,
                                            env={**os.environ, "TRUST_EVAL_RESULT": str(evidence_path)})
            outcomes = match_tests(spec["test_ids"], outcomes)
            for relative, expected in spec["subject_inputs"].items():
                if sha256_file(local_file(checkout, relative)) != expected:
                    raise ValueError(f"evaluation changed its input: {relative}")
            if load_json_yaml(evidence_path, checkout) != evidence or specification(root, manifest_path, name) != spec:
                raise ValueError("inputs or observations changed during evaluation")
            if errors and not outcomes:
                raise ValueError("evaluation runner did not complete: " + "; ".join(errors))
            if approval_digest(root, manifest_path) != approval:
                raise ValueError("exception approval changed during evaluation")
            failures = decision(spec, evidence, outcomes, root=root, runner_errors=errors) + errors
            record.update(evidence=evidence, outcomes=outcomes, runner_errors=errors, failures=failures,
                          status="failed" if failures else "passed")
    except (OSError, subprocess.SubprocessError, UnicodeError) as exc:
        runner_detail(str(exc))
        record["error"] = "evaluation process or file operation failed"
    except ValueError as exc:
        record["error"] = str(exc)
    finish(record)
    if record["status"] != "incomplete":
        try:
            _validate_completed(record)
        except ValueError as exc:
            record = {key: record[key] for key in ("schema_version", "run_id", "started_at", "spec")}
            record.update(status="incomplete", error=str(exc))
            finish(record)
    write_json(path, record)
    return record


RUN_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")


RUN_SOURCE = ContextVar("run_source", default="auto")


def run_path(root, run_id):
    if not RUN_ID.fullmatch(run_id):
        raise ValueError("invalid run ID")
    local = root / ".trust/runs" / run_id / "run.json"
    published = root / "case-studies/runs" / (run_id + ".json")
    mode = RUN_SOURCE.get()
    if mode == "auto" and local.exists() and published.exists():
        def identity(file):
            data = load_json_yaml(local_file(root, file.relative_to(root).as_posix()), root)
            return digest(data)
        if identity(local) != identity(published):
            raise ValueError("conflicting local and published records. Review both before selecting --run-source")
    path = local if mode == "local" or (mode == "auto" and local.exists()) else published
    if not path.is_file():
        raise ValueError("run not found in .trust/runs or case-studies/runs")
    return local_file(root, path.relative_to(root).as_posix())


def _validate_completed(record):
    base = installed_specs_root()
    schema = load_json_yaml(base / "schema/run.schema.json", base)
    errors = validate_schema(record, schema, schema, reviewed_text=True)
    if errors:
        # Report the field only. Values can contain producer diagnostics.
        raise ValueError("invalid completed run record at " + errors[0].partition(":")[0])
    try:
        start, finish = (dt.datetime.fromisoformat(record[k].replace("Z", "+00:00"))
                         for k in ("started_at", "finished_at"))
        if not start.tzinfo or not finish.tzinfo or finish < start or finish > dt.datetime.now(dt.timezone.utc):
            raise ValueError
        if "reviewed_from" in record or "reviewed_at" in record:
            reviewed = dt.datetime.fromisoformat(record["reviewed_at"].replace("Z", "+00:00"))
            if (not RUN_ID.fullmatch(record["reviewed_from"]) or not record.get("approval_digest")
                    or not finish <= reviewed <= dt.datetime.now(dt.timezone.utc)):
                raise ValueError
    except (TypeError, AttributeError, ValueError, KeyError):
        raise ValueError("invalid evaluation run timestamps") from None
    if record["status"] == "passed" and (record["runner_errors"] or record["failures"]
            or HARD_OUTCOMES.intersection(record["outcomes"].values())):
        raise ValueError("recorded decision differs from test outcomes")
    validate_batches(record["evidence"])
    if not all(key.strip() for key in (*record["outcomes"], *record["evidence"]["values"])):
        raise ValueError("empty test or observation name")


def read_run(root, run_id, *, verification=None):
    path = run_path(root, run_id)
    record = load_json_yaml(path, root)
    if not isinstance(record, dict) or record.get("run_id") != run_id:
        raise ValueError("run identity mismatch")
    if record.get("status") == "incomplete":
        raise ValueError(f"incomplete run {run_id}")
    checksum = record.get("sha256")
    if checksum != digest({k: v for k, v in record.items() if k != "sha256"}):
        raise ValueError("run record digest differs")
    _validate_completed(record)
    if verification is not None:
        verification.update(run_sha256=checksum, approval_digest=record.get("approval_digest"),
                            source="local" if path.is_relative_to(root / ".trust") else "published")
    return record


def _verify_measurement(root, manifest_path, run_id, expected_profile=None, verification=None):
    record = read_run(root, run_id, verification=verification)
    profile = record["spec"].get("profile_name")
    if not isinstance(profile, str) or not profile:
        raise ValueError("invalid evaluation profile")
    if expected_profile is not None and profile != expected_profile:
        raise ValueError("run belongs to a different evaluation profile")
    spec = specification(root, manifest_path, profile)
    if digest(record["spec"]) != digest(spec):
        previous = record["spec"].get("subject_inputs", {})
        changed = [name for name, value in spec["subject_inputs"].items()
                   if isinstance(previous, dict) and previous.get(name) != value]
        detail = ". Changed inputs: " + ", ".join(changed) if changed else ""
        raise ValueError("run belongs to a different or stale configuration" + detail)
    check_inputs(root, spec)
    failures = decision(spec, record["evidence"], record["outcomes"], root=root,
                        runner_errors=record["runner_errors"]) + record["runner_errors"]
    if record["status"] != ("failed" if failures else "passed") or failures != record["failures"]:
        raise ValueError("recorded decision differs from verified evidence")
    return record


def enforce_scoring(gates, coverage, checks):
    if "dataset" in checks and coverage["binding"] != "dataset":
        raise ValueError("a reviewed dataset is required")
    if "independent_scoring" in checks and any(g.get("implicit_review_label") for g in gates.values()):
        raise ValueError("set review_label explicitly for independent scoring")
    if "independent_scoring" in checks and any(
            g["provenance"] not in ("dataset_verified", "rows_recomputed") for g in gates.values()):
        raise ValueError("all gates require independent scoring")


def verify_run(root, manifest_path, run_id, *, expected_profile=None, allowed_signers=None,
               signature_mode="exact-commit", verification=None):
    record = _verify_measurement(root, manifest_path, run_id, expected_profile, verification)
    current = approval_digest(root, manifest_path)
    if current != record.get("approval_digest"):
        raise ValueError("exception approval changed or is unrecorded. Review with trust eval review")
    _, policy, _ = _load_repository_specs(root)
    manifest = load_json_yaml(local_file(root, manifest_path), root)
    checks = policy_requirements(manifest, policy, "required_run_checks")
    if verification is not None:
        verification.update(policy_checks=sorted(checks), policy_digest=digest(policy), applied_checks=[])
    if checks:
        gates, counts, _ = assessment(root, record["spec"], record["evidence"])
        for check in sorted(checks - {"signature"}):
            if verification is not None:
                verification["applied_checks"].append(check)
            enforce_scoring(gates, counts, {check})
    if allowed_signers is not None or signature_mode != "exact-commit":
        checks.add("signature")
    if verification is not None:
        verification.update(signature_verified=False, verification_mode="unsigned", checks=sorted(checks),
                            policy_digest=digest(policy))
    if "signature" in checks:
        if verification is not None:
            verification["applied_checks"].append("signature")
        from .provenance import verify_signature
        verify_signature(root, record, allowed_signers, mode=signature_mode, verification=verification)
    return record


def review(root, manifest_path, run_id):
    """Reissue a verified measurement under explicitly reviewed current approvals."""
    current = approval_digest(root, manifest_path)
    record = _verify_measurement(root, manifest_path, run_id)
    if not current or current == record.get("approval_digest") or record["status"] != "passed":
        raise ValueError("review requires a passing measurement and a changed exception approval")
    if current != approval_digest(root, manifest_path):
        raise ValueError("exception approval changed during review")
    renewed = {k: v for k, v in record.items() if k != "sha256"}
    renewed.update(run_id=str(uuid.uuid4()), approval_digest=current, reviewed_from=run_id,
                   reviewed_at=dt.datetime.now(dt.timezone.utc).isoformat())
    renewed["sha256"] = digest(renewed)
    _validate_completed(renewed)
    warn_before_saving(root)
    folder = root / ".trust/runs" / renewed["run_id"]
    folder.mkdir(parents=True, exist_ok=False)
    write_json(folder / "run.json", renewed)
    return renewed

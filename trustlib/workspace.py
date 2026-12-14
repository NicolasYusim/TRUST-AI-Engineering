"""Read-only project diagnostics and the optional component inventory."""

import subprocess
from collections import Counter
from pathlib import Path

from .policy import POLICY_PATH, STANDARD_20, normalized_hash, spec_root
from .schema import load_json_yaml, repository_file, sha256_file, strict_json
from .evidence import subject_paths, tests_for_file
from .protocol import scorer_warnings
from .privacy import emit, sensitive


class TrackedInventoryError(ValueError):
    def __init__(self, targets):
        self.targets = sorted(targets)
        super().__init__("Tracked inventory differs from .trust/inventory.json. Review trust inventory. "
                         + ", ".join(self.targets))


def inventory(root, paths):
    from .tracking import TRACK, load_tracks, scope

    result = {"schema_version": "1.0",
              "components": {p.parent.name: p.relative_to(root).as_posix() for p in paths}}
    if (root / TRACK).is_file():
        targets = load_tracks(root)["targets"]
        result.update(schema_version="1.1", tracked={name: scope(item) for name, item in targets.items()})
    return result


def check_inventory(root, paths, required=False):
    file = root / ".trust/inventory.json"
    if not file.exists():
        if required:
            raise ValueError("Missing .trust/inventory.json. Review the output of trust inventory.")
        return
    if required and any((parent / ".git").exists() for parent in [root, *root.parents]):
        try:
            committed = subprocess.check_output(["git", "show", "HEAD:./.trust/inventory.json"],
                                                cwd=root, stderr=subprocess.DEVNULL)
            subprocess.run(["git", "ls-files", "--error-unmatch", "--", ".trust/inventory.json"],
                           cwd=root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        except (OSError, subprocess.SubprocessError):
            raise ValueError("Commit .trust/inventory.json before requiring a checked-in inventory.") from None
        if strict_json(committed.decode("utf-8")) != load_json_yaml(file, root):
            raise ValueError("The inventory differs from the committed .trust/inventory.json.")
    expected = load_json_yaml(file, root)
    actual = inventory(root, paths)
    # Compare legacy cleartext pins in memory, never emit them on inventory refresh.
    if isinstance(expected, dict) and isinstance(expected.get("tracked"), dict):
        from .tracking import portable_id
        for item in expected["tracked"].values():
            if isinstance(item, dict) and isinstance(item.get("test_ids"), list):
                item["test_ids"] = [portable_id(i) if isinstance(i, str) else i for i in item["test_ids"]]
    if isinstance(expected, dict):
        if expected.get("schema_version") == "1.0" and "tracked" in actual:
            if required:
                raise TrackedInventoryError(actual["tracked"])
            actual = dict(schema_version="1.0", components=actual["components"])
        if expected.get("schema_version") == "1.1" and isinstance(expected.get("tracked"), dict):
            prior, current = expected["tracked"], actual.get("tracked", {})
            changes = [k for k in prior.keys() | current.keys() if prior.get(k) != current.get(k)]
            if changes or "tracked" not in actual:
                raise TrackedInventoryError(changes)
    if expected != actual:
        previous = expected.get("components") if isinstance(expected, dict) else None
        changes = ""
        if isinstance(previous, dict):
            changes = ", ".join(sorted(k for k in previous.keys() | actual["components"].keys()
                                       if previous.get(k) != actual["components"].get(k)))
        raise ValueError("Component inventory differs from .trust/inventory.json. Review trust inventory. " + changes)


def run_warning(root):
    """Ask Git about the effective ignore rules, including files tracked in older projects."""
    def git(*args):
        return subprocess.run(["git", *args], cwd=root, timeout=5, capture_output=True)

    try:
        if git("rev-parse", "--is-inside-work-tree").returncode == 0:
            tracked = git("ls-files", "--", ".trust/runs/")
            if tracked.returncode or tracked.stdout:
                return "Check for tracked private run records in .trust/runs/."
            visible = git("ls-files", "--others", "--exclude-standard", "--", ".trust/runs/")
            if not visible.returncode and not visible.stdout:
                if git("check-ignore", "-q", "--", ".trust/runs/example/run.json").returncode == 0:
                    return None
        else:
            ignore = root / ".trust/.gitignore"
            if ignore.is_file() and b"/runs/" in ignore.read_bytes().splitlines():
                return None
            ignore = root / ".gitignore"
            if ignore.is_file() and b".trust/runs/" in ignore.read_bytes().splitlines():
                return None
    except (OSError, subprocess.SubprocessError):
        pass
    return "Raw runs may be visible to Git. Ignore .trust/runs/ before sharing."


def placeholders(value, path="$"):
    if isinstance(value, dict):
        for name, child in value.items():
            if name != "configuration":
                yield from placeholders(child, f"{path}.{name}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from placeholders(item, f"{path}[{index}]")
    elif isinstance(value, str) and value.startswith((
            "Generated assurance draft for the ", "Generated default;", "Generated advisory default;",
            "Generated placeholder;", "Generated draft;", "Detected Python implementation for ")):
        yield f"Review generated text in {path}."


def referenced_metadata(root, paths):
    """Inventory data files without opening ignored local runs or executing code."""
    from .framework import _saved_paths

    files = set(paths)
    files.add(spec_root(root) / POLICY_PATH)
    if (root / ".trust/track.json").exists():
        files.add(root / ".trust/track.json")
    files.update(p.with_name("saved-suite.json") for p in paths if p.with_name("saved-suite.json").is_file())
    files.update(p.with_name("control-tests.json") for p in paths if p.with_name("control-tests.json").is_file())
    files.update((root / "case-studies/runs").rglob("*.json*"))
    files.update((spec_root(root) / "exceptions").glob("*.yaml"))

    def include(ref, *, structured=False):
        if not isinstance(ref, str) or (not structured and Path(ref).suffix.lower() not in (
                ".json", ".jsonl", ".yaml", ".yml", ".txt", ".csv", ".tsv", ".toml", ".ini", ".md")):
            return
        if Path(ref).is_absolute() or ".." in Path(ref).parts:
            return
        files.add(root / ref)

    if (root / ".trust/track.json").is_file():
        from .tracking import load_tracks
        try:
            targets = load_tracks(root)["targets"]
        except (OSError, ValueError):
            targets = {}  # The gate still diagnoses the malformed tracking baseline.
        for name, entry in targets.items():
            include(name, structured=True)
            if isinstance(entry, dict):
                for key in ("dependencies", "tests", "inputs"):
                    refs = entry.get(key)
                    if isinstance(refs, (list, dict)):
                        for ref in refs:
                            include(ref, structured=True)

    for path in (spec_root(root) / "exceptions").glob("*.yaml"):
        try:
            source, error = repository_file(root, path.relative_to(root).as_posix())
            if not error:
                for ref in load_json_yaml(source, root).get("evidence", []):
                    include(ref)
        except (ValueError, AttributeError, TypeError):
            continue

    for path in paths:
        if path.with_name("control-tests.json").is_file():
            files.add(path.with_name("control-tests.json"))
        try:
            data = load_json_yaml(path, root)
            evaluation = data["evaluation"]
            for ref in subject_paths(data) | _saved_paths(data):
                include(ref)
            for item in evaluation["slices"]:
                include(item.get("cohort", {}).get("path"), structured=True)
            for profile in evaluation.get("generation", {}).get("profiles", {}).values():
                include(profile["protocol"])
                source, error = repository_file(root, profile["protocol"])
                if not error:
                    files.add(source)
                    protocol = load_json_yaml(source, root)
                    include(protocol.get("suite_path"))
                    include(protocol.get("dataset", {}).get("path"), structured=True)
                    for ref in protocol.get("inputs", []):
                        include(ref)
        except (ValueError, KeyError, TypeError, AttributeError):
            continue  # Validation separately diagnoses malformed declarations.
    return files


def privacy_errors(root, paths):
    from .inspection import inspect_file

    files = referenced_metadata(root, paths)
    if (root / ".trust/inventory.json").is_file():
        files.add(root / ".trust/inventory.json")
    for file in sorted(files):
        relative = file.relative_to(root).as_posix()
        problem = inspect_file(root, relative)
        if problem:
            yield problem


def evidence_warnings(root, path, manifest):
    from .framework import _bind_saved_tests, _bindings, _control_entries

    declared = subject_paths(manifest) | {manifest["evaluation"]["suite"]["evidence"]}
    extra = {f for _, control in _control_entries(manifest) for f in control.get("evidence", [])} - declared
    for file in sorted(extra):
        if Path(file).suffix.lower() in {".py", ".json", ".jsonl", ".yaml", ".yml", ".toml", ".ini",
                                        ".txt", ".csv", ".onnx", ".pt", ".bin", ".safetensors", ".jinja", ".j2"}:
            yield f"{file} is outside the saved fingerprint. Declare model inputs in implementation.dependencies."
    _bind_saved_tests(path, root, manifest)
    counts = Counter(i for _, ids, _ in _bindings(manifest) if len(ids) == 1 for i in ids)
    for test, count in counts.items():
        if count >= 5:
            yield f"{count} controls rely solely on {test}. Review the assertions for each control."


def doctor(root, paths, strict, *, privacy=False):
    from .framework import _saved_suite, verify_components
    from .preflight import check_inputs
    from .runs import specification

    warnings = []
    private = list(privacy_errors(root, paths)) if privacy else []
    problem = run_warning(root)
    if problem:
        (private if privacy else warnings).append(problem)
    policy = spec_root(root) / POLICY_PATH
    if policy.is_file() and normalized_hash(policy) == STANDARD_20:
        emit("Info: Standard policy 2.0 resolved in memory. Review migration before trust init.")
    if policy.is_file() and normalized_hash(policy) != sha256_file(policy):
        warnings.append("CRLF policy detected. Evidence fingerprints retain the original bytes.")
    if not (root / ".trust/inventory.json").is_file():
        warnings.append("No component inventory pinned. Review trust inventory.")
    emit(f"{len(paths)} component(s) discovered. Static checks only.")
    for error in private:
        emit(f"Error: {error}")
    for warning in warnings:
        emit(f"Warning: {warning}")
    check_inventory(root, paths)
    if not paths:
        emit("No components found. Run trust add.")
        return 1
    _, problems = verify_components(paths, root, execute_commands=False)
    for path, errors in problems.items():
        if errors:
            for error in errors:
                emit(f"Error: {error}")
            continue
        manifest = load_json_yaml(path, root)
        _saved_suite(path, root, manifest)
        evaluation = manifest["evaluation"]
        suite = evaluation["suite"]
        advice = list(evidence_warnings(root, path, manifest))
        artifact = load_json_yaml(root / suite["evidence"], root)
        if artifact["schema_version"] == "1.1":
            advice.append("Legacy evidence 1.1 lacks measurement contracts. Re-evaluate for 1.2.")
        for test in manifest["implementation"]["tests"]:
            if not tests_for_file(suite, test):
                advice.append(f"{test} has no required test ID. Review --tests.")
        advice.extend(scorer_warnings(root, evaluation))
        for name in evaluation.get("generation", {}).get("profiles", {}):
            try:
                check_inputs(root, specification(root, path.relative_to(root).as_posix(), name))
            except ValueError as exc:
                advice.append(f"{name}: {exc}")
        advice.extend(placeholders(manifest))
        for item in advice:
            emit(f"Warning: {manifest['component']}: {item}")
        warnings.extend(advice)
    emit(f"{len(private) + sum(map(len, problems.values()))} error(s), {len(warnings)} recommendation(s)")
    return int(bool(private) or any(problems.values()) or (strict and bool(warnings)))

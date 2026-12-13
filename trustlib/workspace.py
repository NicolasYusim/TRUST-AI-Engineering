"""Read-only project diagnostics and the optional component inventory."""

import subprocess

from .policy import POLICY_PATH, STANDARD_20, normalized_hash, spec_root
from .schema import load_json_yaml, repository_file, sha256_file
from .evidence import tests_for_file
from .protocol import scorer_warnings
from .privacy import emit, sensitive


def inventory(root, paths):
    return {"schema_version": "1.0",
            "components": {p.parent.name: p.relative_to(root).as_posix() for p in paths}}


def check_inventory(root, paths, required=False):
    file = root / ".trust/inventory.json"
    if not file.exists():
        if required:
            raise ValueError("Missing .trust/inventory.json. Review the output of trust inventory.")
        return
    expected = load_json_yaml(file, root)
    actual = inventory(root, paths)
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


def privacy_errors(root, paths):
    files = set(paths)
    for path in paths:
        data = load_json_yaml(path, root)
        if path.with_name("control-tests.json").is_file():
            files.add(path.with_name("control-tests.json"))
        try:
            evaluation = data["evaluation"]
            references = [evaluation["suite"]["evidence"]]
            references.extend(p["protocol"] for p in evaluation.get("generation", {}).get("profiles", {}).values())
            for ref in references:
                source, error = repository_file(root, ref)
                if not error:
                    files.add(source)
        except (KeyError, TypeError, AttributeError):
            continue  # Normal validation diagnoses malformed declarations.
    for file in sorted(files):
        source, error = repository_file(root, file.relative_to(root).as_posix())
        if error:
            yield "Cannot verify privacy of a referenced metadata file."
        elif sensitive(load_json_yaml(source, root)):
            yield f"{file.relative_to(root)} contains possibly sensitive metadata. Review test IDs and settings."


def doctor(root, paths, strict, *, privacy=False):
    from .framework import verify_components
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
        evaluation = manifest["evaluation"]
        suite = evaluation["suite"]
        advice = []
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

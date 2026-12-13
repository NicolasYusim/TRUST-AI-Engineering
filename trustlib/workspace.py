"""Read-only project diagnostics and the optional component inventory."""

import subprocess

from .policy import POLICY_PATH, STANDARD_20, normalized_hash, spec_root
from .schema import load_json_yaml, sha256_file
from .evidence import tests_for_file
from .protocol import profile_contract, DEFAULTS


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
    elif isinstance(value, str) and value.startswith(("Generated ", "Detected Python implementation")):
        yield f"Review generated text in {path}."


def doctor(root, paths, strict):
    from .framework import verify_components

    warnings = []
    problem = run_warning(root)
    if problem:
        warnings.append(problem)
    policy = spec_root(root) / POLICY_PATH
    if policy.is_file() and normalized_hash(policy) == STANDARD_20:
        warnings.append("Standard policy 2.0 resolved in memory. Review migration before trust init.")
    if policy.is_file() and normalized_hash(policy) != sha256_file(policy):
        warnings.append("CRLF policy detected. Evidence fingerprints retain the original bytes.")
    if not (root / ".trust/inventory.json").is_file():
        warnings.append("No component inventory pinned. Review trust inventory.")
    print(f"{len(paths)} component(s) discovered. Static checks only.")
    for warning in warnings:
        print(f"Warning: {warning}")
    check_inventory(root, paths)
    if not paths:
        print("No components found. Run trust add.")
        return 1
    _, problems = verify_components(paths, root, execute_commands=False)
    for path, errors in problems.items():
        if errors:
            for error in errors:
                print(f"Error: {error}")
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
        for name in evaluation.get("generation", {}).get("profiles", {}):
            *_, gates = profile_contract(root, evaluation, name)
            for key, gate in gates.items():
                if gate.get("scorer", "producer") == "producer":
                    mode = "only with case rows" if key in DEFAULTS and "scorer" not in gate else "by the producer"
                    advice.append(f"{name}: {key} is scored {mode}. Review the scorer and contract tests.")
        advice.extend(placeholders(manifest))
        for item in advice:
            print(f"Warning: {manifest['component']}: {item}")
        warnings.extend(advice)
    print(f"{sum(map(len, problems.values()))} error(s), {len(warnings)} recommendation(s)")
    return int(any(problems.values()) or (strict and bool(warnings)))

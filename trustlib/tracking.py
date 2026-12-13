"""Minimal file freshness plus real tests. This mode makes no control claims."""

import hashlib
import re
from pathlib import Path

from .evidence import tests_for_file
from .framework import _run_adapter
from .preflight import check_inputs
from .privacy import emit, sensitive
from .reporting import Finding, issue
from .runs import digest, local_file, write_json
from .schema import load_json_yaml, sha256_file

TRACK = ".trust/track.json"


def load_tracks(root):
    path = root / TRACK
    if path.is_symlink():
        raise ValueError("invalid tracking path")
    data = load_json_yaml(local_file(root, TRACK), root)
    if (not isinstance(data, dict) or set(data) != {"schema_version", "targets"}
            or data["schema_version"] != "1.0" or not isinstance(data["targets"], dict)):
        raise ValueError("invalid .trust/track.json")
    return data


def _inputs(root, name, tests, dependencies):
    if (not isinstance(tests, list) or not tests or not isinstance(dependencies, list)
            or not all(isinstance(t, str) and t.endswith(".py") for t in tests)):
        raise ValueError("select Python test files with --tests")
    files = {}
    for item in [name, *tests, *dependencies]:
        if (not isinstance(item, str) or item.startswith("-") or item != Path(item).as_posix()
                or item in files or item == TRACK or sensitive(item) or "::" in item
                or any(c in item for c in "*?[") or ".git" in Path(item).parts):
            raise ValueError("expected distinct, portable repository file names")
        files[item] = sha256_file(local_file(root, item))
    return files


def _command(root, tests, runner):
    if runner == "pytest":
        return ["python3", "-m", "pytest", *tests]
    if runner == "unittest":
        from .cli import _unittest_suite
        return _unittest_suite(root, tests, "tracked")[0]
    raise ValueError("unknown tracking runner")


def portable_id(test):
    """Keep the pytest module and function, pin the full parameter group by digest."""
    name, sep, parameters = test.partition("[")
    if "::" not in name or not sep or re.fullmatch(r"sha256-[0-9a-f]{64}\]", parameters):
        return test
    return name + "[sha256-" + hashlib.sha256(parameters.encode()).hexdigest() + "]"


def stable_ids(ids, tests, runner):
    # A single tests/ file used discovery with tests/ as the implicit import root.
    if runner == "unittest" and len(tests) == 1 and Path(tests[0]).parent == Path("tests"):
        return ["tests." + i for i in ids]
    return [portable_id(i) for i in ids]


def scope(entry):
    if not isinstance(entry, dict) or set(entry) != {"tests", "dependencies", "runner", "test_ids", "inputs"}:
        raise ValueError("invalid tracked target")
    for key in ("tests", "dependencies", "test_ids"):
        items = entry[key]
        if (not isinstance(items, list) or not all(isinstance(i, str) and i for i in items)
                or len(set(items)) != len(items) or sensitive(items)):
            raise ValueError(f"invalid tracked {key}")
    if (not entry["tests"] or not entry["test_ids"] or not isinstance(entry["inputs"], dict)
            or entry["runner"] not in ("unittest", "pytest")):
        raise ValueError("invalid tracked scope")
    return dict(tests=entry["tests"], dependencies=entry["dependencies"], runner=entry["runner"],
                test_ids=[portable_id(i) for i in entry["test_ids"]])


def _prepare(root, name, entry):
    command = _command(root, entry["tests"], entry["runner"])
    ids = entry["test_ids"]
    suite = dict(command=command, test_ids=ids, subject_inputs=entry["inputs"])
    resolved = [tests_for_file(suite, test) for test in entry["tests"]]
    if not all(resolved) or {i for group in resolved for i in group} != set(ids):
        raise ValueError("each tracked test file must supply required IDs")
    try:
        check_inputs(root, suite, sources=[name])
    except ValueError as exc:
        raise ValueError(str(exc).replace("protocol inputs", "--dependency FILE")) from None
    return tuple(command)


def track(root, args):
    path = root / TRACK
    data = load_tracks(root) if path.exists() else {"schema_version": "1.0", "targets": {}}
    previous = digest(data) if path.exists() else None
    if (args.path in data["targets"]) != args.refresh:
        raise ValueError("use --refresh only to replace an existing reviewed baseline")
    if args.replace_scope and not args.refresh:
        raise ValueError("--replace-scope requires --refresh")
    old = scope(data["targets"][args.path]) if args.refresh else {}
    tests, dependencies = args.tests or [], args.dependency
    runner = args.runner or old.get("runner", "unittest")
    if args.refresh and not args.replace_scope:
        tests = list(dict.fromkeys(old["tests"] + tests))
        dependencies = list(dict.fromkeys(old["dependencies"] + dependencies))
        if runner != old["runner"]:
            raise ValueError("changing runners requires --refresh --replace-scope and explicit tests")
    files = _inputs(root, args.path, tests, dependencies)
    collect = _command(root, tests, runner)
    if runner == "pytest":
        collect[3:3] = ["--collect-only", "-q"]
    ids, errors = _run_adapter(tuple(collect), root, collect=True)
    ids = [portable_id(i) for i in ids]
    if errors or not ids or len(set(ids)) != len(ids) or sensitive(ids):
        raise ValueError("expected unique, public test IDs from successful collection")
    entry = dict(tests=tests, dependencies=dependencies, runner=runner, test_ids=ids, inputs=files)
    if old:
        previous_ids = set(stable_ids(old["test_ids"], old["tests"], old["runner"]))
        current_ids = set(stable_ids(ids, tests, runner))
        for key, items in scope(entry).items():
            before, after = old[key], items
            if key == "test_ids":
                before, after = previous_ids, current_ids
            if key == "runner":
                before, after = [before], [after]
            for sign, change in (("-", set(before) - set(after)), ("+", set(after) - set(before))):
                for item in sorted(change):
                    emit(f"{sign} {key} {item}")
        if not args.replace_scope and previous_ids - current_ids:
            raise ValueError("removing test IDs requires --refresh --replace-scope and explicit tests")
    command = _prepare(root, args.path, entry)
    outcomes, errors = _run_adapter(command, root)
    if errors or len(outcomes) != len(ids) or {portable_id(i): s for i, s in outcomes.items()} != dict.fromkeys(ids, "passed"):
        raise ValueError("tracked tests failed, changed or did not all pass")
    if (files != _inputs(root, args.path, tests, dependencies)
            or (digest(load_tracks(root)) if path.exists() else None) != previous):
        raise ValueError("tracked files changed during evaluation")
    data["targets"][args.path] = entry
    write_json(path, data)
    return len(ids)


def inspect_tracks(root, report=None):
    """Validate every baseline independently. Only an explicit report enables execution."""
    data = load_tracks(root)
    if not data["targets"]:
        raise ValueError("no tracked targets. Use trust track FILE --tests TEST")
    if report is not None:
        report["tracked"] = {}
    errors = []
    for name, entry in data["targets"].items():
        state = dict(decision="failed", required_tests={}, fingerprint=None)
        if report is not None:
            report["tracked"][name] = state
        rule = "TrackedConfiguration"
        try:
            ids = scope(entry)["test_ids"]
            state.update(required_tests=dict.fromkeys(ids, "not_run"), fingerprint=digest(entry["inputs"]))
            rule = "TrackedInputMissing"
            files = _inputs(root, name, entry["tests"], entry["dependencies"])
            rule = "TrackedInputChanged"
            if entry["inputs"] != files:
                changed = sorted(f for f in files if files[f] != entry["inputs"].get(f))
                raise ValueError("tracked inputs changed. Review and run trust track with --refresh. "
                                 + "Changed inputs: " + ", ".join(changed))
            rule = "TrackedConfiguration"
            command = _prepare(root, name, entry)
            if report is not None:
                rule = "TrackedTestFailed"
                report["commands_run"] += 1
                outcomes, problems = _run_adapter(command, root)
                outcomes = {portable_id(i): s for i, s in outcomes.items()}
                state["required_tests"] = {i: outcomes.get(i, "missing") for i in ids}
                if problems or outcomes != dict.fromkeys(ids, "passed"):
                    raise ValueError("tracked tests failed, changed or did not all pass")
                rule = "TrackedInputChanged"
                if _inputs(root, name, entry["tests"], entry["dependencies"]) != files:
                    raise ValueError("tracked files changed during evaluation")
            state["decision"] = "passed"
        except (ValueError, OSError, TypeError, KeyError) as exc:
            reason = str(exc) if isinstance(exc, ValueError) else "invalid tracked target or unreadable input"
            path = TRACK if sensitive(name) or Path(name).is_absolute() or ".." in Path(name).parts else name
            failure = Finding(f"{path}: {reason}", "TRUST." + rule, subject=path)
            errors.append(failure)
            if report is not None:
                report["findings"].append(issue(root, path, None, failure, failure.rule))
                emit(f"✗ {failure}")
    if report is None and errors:
        raise ValueError("\n".join(errors))
    return not errors


def verify_tracks(root, report):
    before = load_tracks(root)
    passed = inspect_tracks(root, report)
    if before != load_tracks(root):
        raise ValueError("tracking baseline changed during evaluation")
    # A later test can also change a previously checked target.
    for name, entry in before["targets"].items():
        state = report["tracked"][name]
        if state["decision"] != "passed":
            continue
        if any(sha256_file(local_file(root, path)) != expected for path, expected in entry["inputs"].items()):
            state["decision"] = "failed"
            failure = Finding(f"{name}: tracked files changed during evaluation", "TRUST.TrackedInputChanged",
                              subject=name)
            report["findings"].append(issue(root, name, None, failure, failure.rule))
            emit(f"✗ {failure}")
            passed = False
    return passed

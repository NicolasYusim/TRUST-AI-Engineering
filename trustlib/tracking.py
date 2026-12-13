"""Minimal file freshness plus real tests. This mode makes no control claims."""

from pathlib import Path

from .evidence import tests_for_file
from .framework import _run_adapter
from .preflight import check_inputs
from .privacy import sensitive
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


def _run(root, command, files, tests, ids):
    suite = dict(command=command, test_ids=ids, subject_inputs=files)
    resolved = [tests_for_file(suite, name) for name in tests]
    if not all(resolved) or {i for group in resolved for i in group} != set(ids):
        raise ValueError("each tracked test file must supply required IDs")
    try:
        check_inputs(root, suite)
    except ValueError as exc:
        raise ValueError(str(exc).replace("protocol inputs", "--dependency FILE")) from None
    outcomes, errors = _run_adapter(tuple(command), root)
    if errors or outcomes != dict.fromkeys(ids, "passed"):
        raise ValueError("tracked tests failed, changed or did not all pass")
    return outcomes


def track(root, args):
    path = root / TRACK
    data = load_tracks(root) if path.exists() else {"schema_version": "1.0", "targets": {}}
    previous = digest(data)
    if (args.path in data["targets"]) != args.refresh:
        raise ValueError("use --refresh only to replace an existing reviewed baseline")
    files = _inputs(root, args.path, args.tests, args.dependency)
    command = _command(root, args.tests, args.runner)
    collect = list(command)
    if args.runner == "pytest":
        collect[3:3] = ["--collect-only", "-q"]
    ids, errors = _run_adapter(tuple(collect), root, collect=True)
    if errors or not ids or len(set(ids)) != len(ids) or sensitive(ids):
        raise ValueError("expected unique, public test IDs from successful collection")
    _run(root, command, files, args.tests, ids)
    if (files != _inputs(root, args.path, args.tests, args.dependency)
            or (path.exists() and digest(load_tracks(root)) != previous)):
        raise ValueError("tracked files changed during evaluation")
    data["targets"][args.path] = dict(tests=args.tests, dependencies=args.dependency, runner=args.runner,
                                      test_ids=ids, inputs=files)
    write_json(path, data)
    return len(ids)


def inspect_tracks(root):
    data = load_tracks(root)
    if not data["targets"]:
        raise ValueError("no tracked targets. Use trust track FILE --tests TEST")
    for name, entry in data["targets"].items():
        if not isinstance(entry, dict) or set(entry) != {"tests", "dependencies", "runner", "test_ids", "inputs"}:
            raise ValueError("invalid tracked target")
        ids = entry["test_ids"]
        if (not isinstance(ids, list) or not ids or not all(isinstance(i, str) and i for i in ids)
                or len(set(ids)) != len(ids)):
            raise ValueError("invalid tracked test IDs")
        files = _inputs(root, name, entry["tests"], entry["dependencies"])
        if entry["inputs"] != files:
            raise ValueError(f"{name}: tracked inputs changed. Review and run trust track with --refresh")
        command = _command(root, entry["tests"], entry["runner"])
        check_inputs(root, dict(command=command, test_ids=ids, subject_inputs=files))
    return data


def verify_tracks(root, report):
    data = inspect_tracks(root)
    report["tracked"] = {}
    for name, entry in data["targets"].items():
        files, ids = entry["inputs"], entry["test_ids"]
        command = _command(root, entry["tests"], entry["runner"])
        report["commands_run"] += 1
        tests = _run(root, command, files, entry["tests"], ids)
        report["tracked"][name] = dict(required_tests=tests, fingerprint=digest(files))
    if data != load_tracks(root) or any(
            sha256_file(local_file(root, file)) != expected
            for entry in data["targets"].values() for file, expected in entry["inputs"].items()):
        raise ValueError("tracked files changed during evaluation")

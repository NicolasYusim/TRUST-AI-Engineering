"""Replay a change to a small classifier using the actual evidence verifier."""

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .cli import _init_project
from .policy import installed_specs_root
from .framework import ROOT, _run_adapter, verify_components
from .runs import write_json


def _prepare(root):
    # Reuse the external example's reviewed controls, measurements and two tests.
    fixture = installed_specs_root() / "case-studies/external/micrograd"
    with contextlib.redirect_stdout(io.StringIO()):
        if _init_project(root):
            raise ValueError("could not initialize the example")
    for name in ("evaluation.py", "cases.json", "model.json", "tests/test_classifier.py",
                 "docs/runbooks/classifier.md", "docs/threat-models/classifier.md"):
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(fixture / "overlay" / name, target)
    shutil.copyfile(Path(__file__).with_name("demo_classifier.py"), root / "classifier.py")
    manifest = json.loads((fixture / "trust.yaml").read_text(encoding="utf-8"))
    manifest["description"] = "Offline linear classifier with four synthetic input pairs."
    manifest["implementation"]["dependencies"] = ["model.json", "cases.json", "evaluation.py", ".trust/policies/risk-tiers.yaml"]
    del manifest["evaluation"]["generation"]
    path = root / ".trust/components/classifier/trust.yaml"
    write_json(path, manifest)
    return path, manifest["evaluation"]["suite"]


def _measure(root, save, env):
    # Run in a separate interpreter so the example never imports the caller's modules.
    program = """
import json, sys
sys.path[:0] = ['.', sys.argv[1]]
from evaluation import CASES, measure, record
if sys.argv[2] == 'save':
    record()
accuracy, _ = measure()
print(json.dumps([round(accuracy * len(CASES)), len(CASES)]))
"""
    output = subprocess.check_output(
        [sys.executable, "-I", "-B", "-c", program, str(ROOT), "save" if save else "measure"],
        cwd=root, text=True, env=env, stderr=subprocess.PIPE, timeout=30,
    )
    return json.loads(output)


def _replay(root):
    path, suite = _prepare(root)
    env = dict(os.environ)
    env.pop("TRUST_EVAL_RESULT", None)
    env.pop("PYTHONPATH", None)
    stages = ("Evaluate the original model", "Double the weights", "Re-evaluate the model")
    for step, title in enumerate(stages, start=1):
        changed = step == 2
        if changed:
            model = root / "model.json"
            config = json.loads(model.read_text())
            config["weights"] = [2 * w for w in config["weights"]]
            write_json(model, config)
        correct, total = _measure(root, not changed, env)
        records = {}
        _, problems = verify_components([path], root, records=records)
        issues = problems[path]
        if changed:
            # The gate stops before running tests on stale evidence. Run them separately.
            if not issues or any(getattr(error, "rule", "") != "TRUST.StaleSubject"
                                 or "Changed inputs: model.json" not in error for error in issues):
                raise ValueError("the gate did not isolate the changed model")
            outcomes, errors = _run_adapter(tuple(suite["command"]), root, env=env)
            if errors:
                raise ValueError("the independent test suite failed")
        else:
            if issues:
                raise ValueError("the current evaluation did not pass")
            outcomes = records[path.relative_to(root).as_posix()]["required_tests"]
        passed = sum(outcomes.get(test) == "passed" for test in suite["test_ids"])
        required = len(suite["test_ids"])
        if correct != total or passed != required:
            raise ValueError("unexpected predictions or test outcomes")
        print(f"{step}. {title}")
        print(f"   Accuracy {correct}/{total}   Unit tests {passed}/{required}   Evidence {'FAIL' if issues else 'PASS'}")
        if changed:
            print("   Changed inputs: model.json")


def demonstrate():
    print("T.R.U.S.T. — Model evaluation demo")
    try:
        with tempfile.TemporaryDirectory(prefix="trust-demo-") as directory:
            _replay(Path(directory).resolve())
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        message = str(exc) if isinstance(exc, ValueError) else "check the installation and Python interpreter"
        print(f"Demo failed: {message}", file=sys.stderr)
        return 1
    return 0

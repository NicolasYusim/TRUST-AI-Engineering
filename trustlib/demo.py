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
from .schema import sha256_file


def _prepare(root, *, full=False):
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
    if full:
        for name in ("evaluate_run.py", "run-protocol.json"):
            shutil.copyfile(fixture / "overlay" / name, root / name)
        manifest["evaluation"]["generation"]["profiles"]["offline"]["configuration"]["model"] = "linear-classifier"
    else:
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


def quickstart(root, *, full=False):
    if not root.is_dir() or any(root.iterdir()):
        raise ValueError("Choose an existing empty directory for trust quickstart.")
    path, _ = _prepare(root, full=full)
    if full:
        from .workspace import inventory
        write_json(root / ".trust/inventory.json", inventory(root, [path]))
        (root / ".gitignore").write_text(".trust/runs/\n.venv/\n__pycache__/\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k not in ("TRUST_EVAL_RESULT", "PYTHONPATH")}
    _measure(root, True, env)
    _, problems = verify_components([path], root)
    if problems[path]:
        raise ValueError("The example did not pass verification")
    if full:
        print("Review .trust/inventory.json before committing. Keep .trust/runs/ private.")
        print("trust eval preflight .trust/components/classifier/trust.yaml --profile offline")
        print("trust eval run .trust/components/classifier/trust.yaml --profile offline")
    print("Created one verified classifier. Run trust check, then edit model.json and check again.")
    print("Review .trust/components/classifier/trust.yaml before adapting the example.")
    return 0


def _replay(root, *, fifth=False, machine=False):
    path, suite = _prepare(root)
    env = dict(os.environ)
    env.pop("TRUST_EVAL_RESULT", None)
    env.pop("PYTHONPATH", None)
    stages = ("Evaluate the original model", "Double the weights", "Re-evaluate the model")
    if fifth:
        stages = (stages[0], "Change the decision boundary", stages[2], "Add the fifth case and evaluate")
    frames = []
    model = root / "model.json"
    for step, title in enumerate(stages, start=1):
        changed = step == 2
        if changed:
            config = json.loads(model.read_text())
            config["weights"] = [2 * w for w in config["weights"]]
            if fifth:
                config.update(weights=[3, -2], bias=-1)
            write_json(model, config)
        if step == 4:
            cases = root / "cases.json"
            write_json(cases, [*json.loads(cases.read_text()),
                               dict(id="pair-5", features=[-2, -3], expected="positive")])
            for target in (path, root / "evaluation.py"):
                target.write_text(target.read_text().replace("Four synthetic", "Five synthetic")
                                  .replace("four ", "five "))
        config = json.loads(model.read_text())
        digest = sha256_file(model)
        if not changed:
            bound = digest
        correct, total = _measure(root, not changed, env)
        records = {}
        _, problems = verify_components([path], root, records=records)
        issues = problems[path]
        if step == 4:
            if not any("evidence 0.8 does not satisfy" in problem for problem in issues):
                raise ValueError("expected the accuracy threshold to block the fifth case")
            outcomes, errors = _run_adapter(tuple(suite["command"]), root, env=env)
        elif changed:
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
        score = sum(x * w for x, w in zip([-2, -3], config["weights"])) + config["bias"]
        frames.append(dict(step=step, title=title, model=config, sha256=digest, bound_sha256=bound,
                           correct=correct, total=total, passed=passed, required=required,
                           decision="stale" if changed else "failed" if issues else "passed",
                           fifth_score=score if fifth else None))
        if step == 4 and (correct, total, passed, required) != (4, 5, 1, 2):
            raise ValueError("unexpected fifth case outcome")
        if step != 4 and (correct != total or passed != required):
            raise ValueError("unexpected predictions or test outcomes")
        if machine:
            continue
        print(f"{step}. {title}")
        print(f"   Accuracy {correct}/{total}   Unit tests {passed}/{required}   Evidence {'FAIL' if issues else 'PASS'}")
        if changed:
            print("   Changed inputs: model.json")

        if step == 4:
            print("   [-2, -3] expected positive, predicted negative. Accuracy 80% < 100%.")
            print("   We supplied this case. A fresh report cannot establish untested behavior.")
    if machine:
        print(json.dumps(frames, indent=2))


def demonstrate(*, fifth=False, machine=False):
    if not machine:
        print("T.R.U.S.T. — Model evaluation demo")
    try:
        with tempfile.TemporaryDirectory(prefix="trust-demo-") as directory:
            _replay(Path(directory).resolve(), fifth=fifth, machine=machine)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        message = str(exc) if isinstance(exc, ValueError) else "check the installation and Python interpreter"
        print(f"Demo failed: {message}", file=sys.stderr)
        return 1
    return 0

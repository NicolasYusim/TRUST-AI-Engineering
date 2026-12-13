"""Evaluate the local classifier and, on explicit invocation, record a fresh result."""

import datetime
import json
from pathlib import Path

from classifier import load_model, predict

POPULATION = "Four synthetic two-feature inputs, including a tie."
ATTEMPT_METHOD = "Maximum forward calls counted per labeled input."
CASES = json.loads(Path(__file__).with_name("cases.json").read_text())


def measure(rows=None):
    model = load_model()
    calls = 0

    def forward(features):
        nonlocal calls
        calls += 1
        return model(features)

    attempts = []
    correct = 0
    for case in CASES:
        before = calls
        prediction = predict(case["features"], forward)
        correct += prediction == case["expected"]
        if rows is not None:
            rows.append(dict(id=case["id"], expected=case["expected"], predicted=prediction))
        attempts.append(calls - before)
    return correct / len(CASES), max(attempts)


def record():
    from trustlib.evidence import measurement_contracts, subject_fingerprint
    from trustlib.schema import sha256_file

    root = Path.cwd()
    path = root / ".trust/components/classifier/trust.yaml"
    manifest = json.loads(path.read_text())
    suite = manifest["evaluation"]["suite"]
    accuracy, attempts = measure()
    today = datetime.date.today().isoformat()
    suite.update(evaluated_at=today, sha256=sha256_file(root / suite["path"]))
    metric = manifest["evaluation"]["blocking_metrics"]["accuracy"]
    metric["observed"] = accuracy
    setting = manifest["resilience"]["max_attempts"]
    setting.update(observed=attempts, evaluated_at=today)
    observation = {
        "value": attempts, "unit": "attempts", "method": ATTEMPT_METHOD,
        "population": POPULATION, "evaluated_at": today,
    }
    result = {
        "schema_version": "1.2",
        "measurements": {"classifier": measurement_contracts(manifest, root)},
        "suite": {key: suite[key] for key in ("path", "sha256")},
        **{key: suite[key] for key in ("command", "evaluated_at", "test_ids")},
        "population": POPULATION,
        "metrics": {"accuracy": accuracy},
        "observations": {"attempts": observation},
        "result_tests": {metric["result_key"]: metric["test_ids"]},
        "subject_fingerprints": {"classifier": subject_fingerprint(manifest, root)},
    }
    (root / suite["evidence"]).write_text(json.dumps(result, indent=2) + "\n")
    path.write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    record()

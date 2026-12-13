"""Compare two local classifiers against a frozen synthetic dataset in a temporary project."""

import json
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

from trustlib.comparison import compare_runs
from trustlib.evidence import subject_paths
from trustlib.runs import generate

MANIFEST = "components/support-ticket-triage/trust.yaml"


def replay(root):
    manifest = json.loads((ROOT / MANIFEST).read_text())
    for folder in ("schema", "policies"):
        shutil.copytree(ROOT / folder, root / folder)
    inputs = subject_paths(manifest) | {MANIFEST, ".gitignore"}
    for file in ("cases.json", "test_predictions.py", "produce.py", "protocol.json"):
        inputs.add("case-studies/stratified/" + file)
    for name in inputs:
        (root / name).parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(ROOT / name, root / name)
    profiles = {name: dict(producer="case-studies/stratified/produce.py",
                           protocol="case-studies/stratified/protocol.json", configuration={"model": model})
                for name, model in (("baseline", "BaselineClassifier"), ("candidate", "CandidateClassifier"))}
    manifest["evaluation"]["generation"] = dict(default="baseline", profiles=profiles)
    (root / MANIFEST).write_text(json.dumps(manifest))
    cases = json.loads((root / "case-studies/stratified/cases.json").read_text())
    counts = Counter((c["stratum"], c["expected"]) for c in cases)
    if len(counts) != 15 or set(counts.values()) != {8}:
        raise ValueError("unbalanced strata")
    records = [generate(root, MANIFEST, name) for name in profiles]
    comparison = compare_runs(root, *(record["run_id"] for record in records))
    result = {"disagreements": len(comparison["disagreements"])}
    for name, record, summary in zip(profiles, records, comparison["runs"]):
        if set(record["outcomes"].values()) != {"passed"} or record["runner_errors"]:
            raise ValueError("contract tests failed")
        values = {k: summary[k] for k in ("cases", "correct", "review_required", "unsafe_routes", "decision")}
        for key in ("accuracy_wilson_95", "unsafe_route_wilson_95"):
            values[key] = [round(x, 5) for x in summary[key]]
        values["correct_by_stratum"] = dict.fromkeys(sorted({c["stratum"] for c in cases}), 0)
        for case, row in zip(cases, record["evidence"]["cases"]):
            values["correct_by_stratum"][case["stratum"]] += int(row["predicted"] == row["expected"])
        result[name] = values
    return result


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        observed = replay(Path(tmp).resolve())
    print(json.dumps(observed, indent=2))
    if "--check" in sys.argv and json.loads((HERE / "summary.json").read_text()) != observed:
        raise SystemExit("comparison differs from the published summary")

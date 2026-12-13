"""Fresh evaluation of the offline reference classifier."""
import json
import runpy
import sys
from pathlib import Path

request = json.load(sys.stdin)
root = Path(request["root"])
module = runpy.run_path(str(root / "examples/testability/correct.py"))
cases = module["load_cases"](root / request["suite_path"])
classifier = module["CandidateClassifier"]()
ids = [json.loads(line)["id"] for line in (root / request["suite_path"]).read_text().splitlines()]
rows = [dict(id=i, predicted=classifier.classify(case.text).queue, expected=case.expected_queue)
        for i, case in zip(ids, cases)]
accuracy = sum(row["expected"] == row["predicted"] for row in rows) / len(rows)
print(json.dumps({"values": {"metrics.candidate.accuracy": accuracy}, "cases": rows}))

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
scores = [classifier.classify(case.text).queue == case.expected_queue for case in cases]
print(json.dumps({"values": {"metrics.candidate.accuracy": sum(scores) / len(scores)}}))

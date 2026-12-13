from __future__ import annotations

import json
import os
import unittest
from pathlib import Path

from helpers import ROOT, load_module


class FreshTriageTests(unittest.TestCase):
    def test_accuracy_matches_predictions(self):
        classifier = load_module("examples/testability/correct.py", "fresh_triage")
        cases = classifier.load_cases(ROOT / "evals/support-triage-v1.jsonl")
        model = classifier.CandidateClassifier()
        correct = sum(model.classify(case.text).queue == case.expected_queue for case in cases)
        incoming = os.environ.get("TRUST_EVAL_RESULT")
        if incoming:
            evidence = json.loads(Path(incoming).read_text())
            observed = evidence["values"]["metrics.candidate.accuracy"]
            reviewed = [json.loads(line) for line in (ROOT / "evals/triage-reviewed.jsonl").read_text().splitlines()]
            self.assertEqual([vars(case) for case in cases],
                             [{k: v for k, v in row.items() if k != "id"} for row in reviewed])
            self.assertEqual(evidence["cases"], [
                dict(id=row["id"], expected=row["expected_queue"], predicted=model.classify(row["text"]).queue)
                for row in reviewed])
        else:
            saved = json.loads((ROOT / "case-studies/results/support-triage.json").read_text())
            observed = saved["metrics"]["candidate"]["accuracy"]
        self.assertEqual(correct / len(cases), observed)

    def test_triage_review_and_recorded_rows(self):
        module = load_module("examples/testability/correct.py", "review_triage")
        model = module.CandidateClassifier()
        result = module.route_ticket(model, "refund for a login error")
        self.assertEqual({"status": "manual_review", "queue": None}, result)
        cases = module.load_cases(ROOT / "evals/support-triage-v1.jsonl")
        observed = module.run_offline_eval(model, cases, blocking_accuracy=.9)
        self.assertEqual("support-triage:candidate-v2", observed["classifier_version"])
        self.assertEqual(len(cases), len(observed["rows"]))
        for case, row in zip(cases, observed["rows"]):
            self.assertEqual((case.expected_queue, case.review_required), (row["expected"], row["review_expected"]))
            self.assertEqual(row["review_expected"], row["review_predicted"])

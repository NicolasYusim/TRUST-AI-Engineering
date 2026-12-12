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
            observed = json.loads(Path(incoming).read_text())["values"]["metrics.candidate.accuracy"]
        else:
            saved = json.loads((ROOT / "case-studies/results/support-triage.json").read_text())
            observed = saved["metrics"]["candidate"]["accuracy"]
        self.assertEqual(correct / len(cases), observed)

import json
import os
import unittest
from pathlib import Path

from classifier import load_model, predict
from evaluation import measure


class ClassifierTests(unittest.TestCase):
    def test_classification(self):
        rows = []
        accuracy, calls = measure(rows)
        incoming = os.environ.get("TRUST_EVAL_RESULT")
        if incoming:
            evidence = json.loads(Path(incoming).read_text())
            self.assertEqual(rows, evidence["cases"])
            observed = evidence["values"]
            saved_accuracy = observed["metrics.accuracy"]
            saved_calls = observed["metrics.max_attempts"]
        else:
            saved = json.loads(Path("case-studies/results/classifier.json").read_text())
            saved_accuracy = saved["metrics"]["accuracy"]
            saved_calls = saved["observations"]["attempts"]["value"]
        self.assertEqual(1.0, accuracy)
        self.assertEqual(saved_accuracy, accuracy)
        self.assertEqual(1, calls)
        self.assertEqual(saved_calls, calls)

    def test_tie_goes_to_review(self):
        self.assertEqual("review", predict([1, 1], load_model()))

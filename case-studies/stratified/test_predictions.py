"""Contract test executed inside each isolated profiling run."""

import json
import os
import unittest
from pathlib import Path


class Predictions(unittest.TestCase):
    def test_labels_and_abstentions(self):
        cases = json.loads(Path(__file__).with_name("cases.json").read_text())
        rows = json.loads(Path(os.environ["TRUST_EVAL_RESULT"]).read_text())["cases"]
        self.assertEqual(120, len(cases))
        self.assertEqual([c["id"] for c in cases], [r["id"] for r in rows])
        for case, row in zip(cases, rows):
            self.assertEqual(case["expected"], row["expected"])
            self.assertIs(row["review"], row["predicted"] == "unknown")

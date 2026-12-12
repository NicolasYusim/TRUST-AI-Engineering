import json
import os
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ModelEvaluationTests(unittest.TestCase):
    def test_predictions_and_metrics(self):
        cases = json.loads((ROOT / "evals/codex-triage/cases.json").read_text())
        truth = {c["id"]: c["expected"] for c in cases}
        self.assertEqual(len(truth), len(cases))
        incoming = os.environ.get("TRUST_EVAL_RESULT")
        if incoming:
            observations = [json.loads(Path(incoming).read_text())]
        else:
            observations = [json.loads(p.read_text())["evidence"] for p in sorted((ROOT / "case-studies/runs").glob("*.json"))]
            if not observations:
                self.skipTest("no recorded classification runs")
        for result in observations:
            rows = result["cases"]
            self.assertEqual(truth, {r["id"]: r["expected"] for r in rows})
            self.assertEqual(len(rows), len(truth))
            self.assertTrue(all(r["predicted"] in {"billing", "account", "technical", "shipping", "review"} for r in rows))
            accuracy = sum(r["predicted"] == truth[r["id"]] for r in rows) / len(rows)
            reviews = [r for r in rows if truth[r["id"]] == "review"]
            unsafe = sum(r["predicted"] != "review" for r in reviews) / len(reviews)
            self.assertEqual(result["values"], {"metrics.accuracy": accuracy, "metrics.unsafe_route_rate": unsafe})
            self.assertEqual({r["batch"] for r in rows}, {b["batch"] for b in result["batches"]})
            self.assertTrue(all(b["latency_ms"] > 0 and b["attempts"] == 1 for b in result["batches"]))

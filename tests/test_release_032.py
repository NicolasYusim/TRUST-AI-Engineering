"""Regression coverage for the 0.3.2 release."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from helpers import ROOT
from trustlib.explain import _archive_index
from trustlib.imports import import_results
from trustlib.inspection import private_text
from trustlib.privacy import redact
from trustlib.protocol import check_unit, gate_results, gates_for


class Contracts(unittest.TestCase):
    rows = [dict(id=str(i), expected="a", predicted="a") for i in range(4)]

    def evaluate(self, name="precision", **changes):
        gate = dict(scorer=name, average="binary", zero_division=1, positive_label="b",
                    threshold=1, comparator=">=")
        gate.update(changes)
        spec = {"gates": {"metrics."+name: gate}}
        return gate_results(spec, {"cases": self.rows, "values": {"metrics."+name: 1}})["metrics."+name]

    def test_physical_metrics_cannot_be_verified_as_case_scores(self):
        for key in ("metrics.latency_ms", "metrics.cost_usd", "tokens", "METRICS.OUTPUT_TOKENS", "input_tokens"):
            gate = dict(scorer="accuracy", comparator="<=", threshold=.5)
            with self.subTest(key), self.assertRaisesRegex(ValueError, "incompatible scorer"):
                gates_for({}, {"gates": {key: gate}})
            with self.assertRaisesRegex(ValueError, "incompatible scorer"):
                gate_results({"gates": {key: gate}}, {"cases": self.rows, "values": {key: 0}})
            check_unit(key, dict(scorer="producer"))
        with self.assertRaises(ValueError):
            check_unit("metrics.custom", gate, "usd")
        check_unit("metrics.custom", gate, "ratio")

    def test_support_and_confusion_counts(self):
        for name in ("precision", "recall", "f1"):
            gate = self.evaluate(name)
            self.assertEqual(1, gate["actual"])
            self.assertIn("zero support", gate["warning"])
            self.assertEqual(dict(label="b", denominator=0, support=0, tn=4, tp=0, fp=0, fn=0), gate["classes"][0])
            self.assertEqual(4, self.evaluate(name, positive_label="a", min_support=4)["classes"][0]["support"])
            with self.assertRaisesRegex(ValueError, "min_support"):
                self.evaluate(name, min_support=1)
            for invalid in (0, -1, .3, True, "1"):
                with self.assertRaises(ValueError):
                    self.evaluate(name, min_support=invalid)

    def test_aggregate_warning(self):
        gate = dict(scorer="producer", comparator=">=", threshold=1)
        for key in ("metrics.precision", "metrics.recall", "metrics.f1"):
            result = gate_results({"gates": {key: gate}}, {"values": {key: 1}})
            self.assertIn("warning", result[key])
            self.assertEqual("producer_reported", result[key]["provenance"])

    def test_private_configuration(self):
        for value in ("DB_"+"PASS=demo", "demo-air."+"local", "10."+"0.0.15", "172."+"31.20.1", "192."+"168.1.1"):
            self.assertTrue(private_text(value, ".env"))
            self.assertNotIn(value, redact(value))
        for value in ("172.32.0.1", "example.org", "version=1.10.0", "PASS"):
            self.assertFalse(private_text(value, ".env"))

    def test_invalid_archive_is_local_to_diagnostic(self):
        with tempfile.TemporaryDirectory() as tmp, patch("trustlib.explain.emit") as warning:
            directory = Path(tmp) / "case-studies/runs"
            directory.mkdir(parents=True)
            (directory / "11111111-1111-4111-9111-111111111111.json").write_text("{}")
            self.assertEqual({}, _archive_index(Path(tmp)))
            self.assertIn("incomplete archive", str(warning.call_args))

    def test_export_boundary(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "export.json"
            for provider, obj in (("promptfoo", {"success": True, "gradingResult": False}),
                                  ("deepeval", {"testCases": [{"success": True, "metrics": [{"success": False}]}]})):
                file.write_text(json.dumps(obj))
                self.assertEqual("unverified", import_results(provider, file)["verification"])
                with self.assertRaisesRegex(ValueError, "row 1"):
                    import_results(provider, file, strict=True)
            file.write_text('{"success":true,"gradingResult":{"pass":true}}')
            self.assertEqual(1, import_results("promptfoo", file, strict=True)["passed"])

    def test_full_quickstart(self):
        with tempfile.TemporaryDirectory() as tmp:
            def run(*args):
                return subprocess.check_output([sys.executable, str(ROOT / "trust"), *args], cwd=tmp, text=True)
            run("quickstart", "--full")
            run("doctor", "--strict", "--privacy")
            manifest = ".trust/components/classifier/trust.yaml"
            run("eval", "preflight", manifest, "--profile", "offline", "--collect")
            record = run("eval", "run", manifest, "--profile", "offline").split()[0]
            run("check", "--require-run", "classifier:offline="+record, "--require-dataset",
                "--require-independent-scoring", "--require-inventory", "--public")

"""External repository and offline release contracts for 0.3."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import test_cli
from test_integrity import read, write
from test_verification import EvaluationProject
from trustlib.comparison import compare_runs
from trustlib.decisions import metric_error
from trustlib.execution import _run_adapter
from trustlib.inspection import private_text
from trustlib.runs import generate
from trustlib.schema import sha256_file


class Minimal(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.cli = lambda *a: test_cli.CliAdoptionTests().run_cli(self.root, *map(str, a))
        self.ok("init", "--minimal")
        write(self.root / "model.json", [1])
        self.tests = self.root / "tests"
        self.tests.mkdir()
        self.test = self.tests / "test_a.py"
        self.test.write_text("import unittest\nclass A(unittest.TestCase):\n    def test_a(self): pass\n")
        self.track = ("track", "model.json", "--tests", "tests/test_a.py")
        self.pin = self.root / ".trust/inventory.json"
        self.data = self.root / ".trust/track.json"

    def ok(self, *a):
        code, output = self.cli(*a)
        self.assertEqual(0, code, output)
        return output

    def test_stable_unittest_extension(self):
        self.ok(*self.track)
        (self.tests / "test_b.py").write_text(self.test.read_text())
        self.ok("track", "model.json", "--refresh", "--tests", "tests/test_b.py")
        self.assertEqual(2, len(read(self.data)["targets"]["model.json"]["test_ids"]))
        self.ok("check")

    def test_change_to_project_membership_invalidates_same_check(self):
        self.test.write_text("import unittest\nfrom pathlib import Path\nclass A(unittest.TestCase):\n"
                             "    def test_a(self):\n        if Path('generate').exists():\n"
                             "            path=Path('.trust/components/generated/trust.yaml')\n"
                             "            path.parent.mkdir(exist_ok=True)\n            path.write_text('{}')")
        self.ok(*self.track)
        self.pin.write_text(self.ok("inventory"))
        (self.root / "generate").touch()
        code, output = self.cli("check", "--require-inventory")
        self.assertEqual(1, code)
        self.assertIn("changed during evaluation", output)

    @unittest.skipUnless(shutil.which("pytest"), "pytest")
    def test_unexpected_success_is_a_test_failure(self):
        self.test.write_text("import pytest\n@pytest.mark.xfail(reason='expected')\ndef test_a(): pass\n")
        code, output = self.cli(*self.track, "--runner", "pytest", "--timings")
        self.assertEqual(1, code)
        self.assertIn('"status": "test_failure"', output)

    @unittest.skipUnless(shutil.which("pytest"), "pytest")
    def test_parameterized_baseline_and_inventory(self):
        marker = "test-account-synthetic"
        self.test.write_text(f"import pytest\n@pytest.mark.parametrize('n',[1],ids=['{marker}'])\n"
                             "def test_a(n): assert n == 1\n")
        self.ok(*self.track, "--runner", "pytest", "--public")
        self.pin.write_text(self.ok("inventory"))
        self.assertNotIn(marker, self.data.read_text() + self.pin.read_text())
        self.ok("check", "--require-inventory")
        for path in (self.data, self.pin):
            obj = read(path)
            obj["tracked" if path == self.pin else "targets"]["model.json"]["test_ids"] = [
                f"tests/test_a.py::test_a[{marker}]"]
            write(path, obj)
        self.ok("check", "--require-inventory")
        self.assertNotIn(marker, self.ok("inventory"))
        self.ok("track", "model.json", "--refresh")
        self.assertNotIn(marker, self.data.read_text())

    def test_private_config_and_staged_bytes(self):
        marker = "synthetic-value"
        for suffix, text in [(".toml", f'api_key = "{marker}"'), (".ini", f"[server]\npassword='{marker}'"),
                             (".env", f'export TOKEN="{marker}"'), (".json", json.dumps(dict(api_key=marker)))]:
            self.assertTrue(private_text(text, suffix))
        if not shutil.which("git"):
            self.skipTest("Git")
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        path = self.root / "config.toml"
        path.write_text(f'api_key = "{marker}"')
        subprocess.run(["git", "add", "config.toml"], cwd=self.root, check=True)
        path.write_text("count = 2")
        self.ok("privacy", "config.toml")
        code, output = self.cli("privacy", "--staged")
        self.assertEqual(1, code)
        self.assertNotIn(marker, output)
        self.assertIn("1 flagged", output)

    def test_explain_and_coverage_scope(self):
        self.ok(*self.track)
        self.assertIn("CURRENT", self.ok("explain", "model.json"))
        self.ok("coverage", "--strict")
        write(self.root / "model.json", [2])
        self.assertIn("STALE", self.ok("explain", "model.json"))
        self.assertIn("Excluded", self.ok("coverage"))
        self.assertEqual(1, self.cli("coverage", "--strict")[0])

    def test_command_telemetry_and_timeout(self):
        self.assertIn('"stage": "collect"', self.ok(*self.track, "--timings"))
        report = self.root / "report.json"
        self.ok("check", "--json-out", report, "--timeout", 12)
        timing, = read(report)["commands"]
        self.assertEqual(12, timing["timeout_seconds"])
        self.assertGreaterEqual(timing["duration_ms"], 0)
        with patch("trustlib.execution._execute", return_value=({}, ["evaluation command timed out after 1s"])):
            self.assertEqual(1, self.cli("check", "--json-out", report, "--timeout", 1)[0])
        self.assertEqual("timeout", read(report)["commands"][0]["status"])
        self.assertEqual(2, self.cli("check", "--timeout", 0)[0])

    def test_adapters_reject_unsupported_or_conflicting_results(self):
        path = self.root / "result.json"
        for source, obj in [("promptfoo", {"results": {"results": [{"success": True}, {"success": False}]}}),
                            ("deepeval", {"testCases": [{"metricsData": [{"success": True}]}, {"success": False}]})]:
            write(path, obj)
            result = json.loads(self.ok("import", source, path))
            self.assertEqual("unverified", result["verification"])
            self.assertEqual(sha256_file(path), result["source_sha256"])
            self.assertEqual(0.5, result["values"]["metrics.external_pass_rate"])
            write(path, {"unknown": True})
            self.assertEqual(1, self.cli("import", source, path)[0])
        write(path, [{"success": True, "gradingResult": {"pass": False}}])
        self.assertEqual(1, self.cli("import", "promptfoo", path)[0])


class Product(EvaluationProject):
    def test_reserved_domains(self):
        for key in ("accuracy", "unsafe_route_rate", "exact_match", "review_rate", "precision", "recall", "F1"):
            self.assertTrue(metric_error("metrics." + key, 1.01))
        self.profiles('print(\'{"values":{"metrics.accuracy":135}}\')',
                      {"gates": {"metrics.accuracy": dict(comparator=">=", threshold=0.9, scorer="producer")}})
        record = generate(self.root, self.contract)
        self.assertEqual("incomplete", record["status"])
        self.assertIn("outside", record["error"])

    def test_conflict_and_negative_check_report(self):
        self.profiles()
        run = generate(self.root, self.contract)
        key = run["run_id"]
        flags = ("--require-run", "agent:local=" + key)
        result = self.check(1, *flags, "--require-independent-scoring")["required_runs"][0]
        self.assertEqual(["independent_scoring"], result["applied_checks"])
        self.assertEqual(result["requested_checks"], result["checks"])
        self.assertEqual(run["sha256"], result["run_sha256"])
        archive = self.root / "case-studies/runs"
        archive.mkdir(exist_ok=True)
        write(archive / (key + ".json"), run)
        self.check(0, *flags)
        write(archive / (key + ".json"), {})
        self.check(1, *flags)
        self.check(0, *flags, "--run-source", "local")
        self.check(1, *flags, "--run-source", "published")

    def test_order_optional_but_labels_still_bound(self):
        rows = [dict(id=str(i), expected="ok", predicted="ok", batch=i) for i in (1, 2)]
        data = dict(values={"metrics.accuracy": 1}, cases=rows,
                    batches=[dict(batch=i, attempts=1, latency_ms=1) for i in (1, 2)])
        write(self.root / "cases.json", rows)
        proto = dict(schema_version="1.1", dataset={"path": "cases.json"},
                     gates={"metrics.accuracy": dict(scorer="accuracy", scope="dataset", threshold=1, comparator=">=")})
        alt = dict(data, cases=[dict(row, batch=3-row["batch"]) for row in reversed(rows)])
        self.profiles("import sys,json\nprint(" + repr(json.dumps(data)) + " if json.load(sys.stdin)['profile_name']"
                      "=='local' else " + repr(json.dumps(alt)) + ")", proto, ("local", "other"))
        ids = [generate(self.root, self.contract, profile)["run_id"] for profile in ("local", "other")]
        with self.assertRaisesRegex(ValueError, "incomparable"):
            compare_runs(self.root, *ids)
        result = compare_runs(self.root, *ids, align_by_id=True)
        self.assertIsNone(result["runs"][0]["p95_batch_latency_ms"])
        self.assertEqual([], result["disagreements"])
        reports = self.check(0, "--require-run", "agent:local="+ids[0], "--require-dataset",
                             "--require-independent-scoring")
        self.assertEqual(["dataset", "independent_scoring"], reports["required_runs"][0]["applied_checks"])

    def test_xpass_without_runner_error_is_still_attributed(self):
        passed = dict.fromkeys(self.suite["test_ids"], "passed")
        with patch("trustlib.framework._run_unittest", return_value=(dict(passed, extra="xpass"), [])):
            self.assertIn("TRUST.AdditionalTest", [f["rule_id"] for f in self.check()["findings"]])

    def test_explain_saved_input(self):
        self.assertIn("CURRENT", self.cli("explain", "src/agent.py")[1])
        (self.root / "src/agent.py").write_text("def run(): pass")
        self.assertIn("STALE", self.cli("explain", "src/agent.py")[1])

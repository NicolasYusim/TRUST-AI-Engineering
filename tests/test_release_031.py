"""New gate semantics and compatibility with 0.3.0 contracts."""

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT
from test_integrity import write
from test_verification import EvaluationProject
from trustlib.imports import import_results
from trustlib.inspection import findings, private_text
from trustlib.privacy import match_tests, portable_id
from trustlib.protocol import gates_for, score
from trustlib.runs import generate
from trustlib.schema import hash_phase, reset_hashes, sha256_file
from trustlib.workspace import check_inventory, inventory


class Classification(unittest.TestCase):
    data = dict(cases=[dict(id=str(i), expected=a, predicted=b)
                       for i, (a, b) in enumerate(zip("aaab", "aabb"))])

    def test_standard_names_are_not_interchangeable(self):
        for name in ("metrics.precision", "metrics.recall", "f1", "metrics.F1_score"):
            with self.assertRaisesRegex(ValueError, "incompatible scorer"):
                gates_for({}, dict(gates={name: dict(scorer="accuracy", threshold=.5, comparator=">=")}))

    def test_mismatched_scoring_options(self):
        gate = dict(scorer="precision", threshold=.5, comparator=">=")
        for extra in ({}, dict(average="binary", zero_division=0),
                      dict(average="micro", zero_division=True),
                      dict(average="macro", zero_division=1, positive_label="a")):
            with self.assertRaises(ValueError):
                gates_for({}, dict(gates={"metrics.precision": {**gate, **extra}}))

    def test_multiclass_and_binary(self):
        for name, expected in (("precision", (1, .75, .875)), ("recall", (2/3, 5/6, .75)),
                               ("f1", (.8, 11/15, 23/30)), ("f1_score", (.8, 11/15, 23/30))):
            self.assertAlmostEqual(expected[0], score(name, self.data, average="binary", positive_label="a",
                                                       zero_division="error"))
            for mode, result in zip(("macro", "weighted", "micro"), [*expected[1:], .75]):
                self.assertAlmostEqual(result, score(name, self.data, average=mode, zero_division=0))

    def test_undefined_precision(self):
        data = dict(cases=[dict(id="1", expected="a", predicted="b")])
        options = dict(average="binary", positive_label="a")
        with self.assertRaises(ValueError):
            score("precision", data, zero_division="error", **options)
        for zero in (1, 0):
            self.assertEqual(zero, score("precision", data, zero_division=zero, **options))

    def test_both_replays(self):
        for file, args in (("classic", []), ("replay", ["--fifth-case"])):
            result = subprocess.check_output([sys.executable, "trust", "demo", *args, "--json"], cwd=ROOT)
            self.assertEqual(json.loads((ROOT / "web" / (file + ".json")).read_text()), json.loads(result))

    def test_metadata_scanner(self):
        for ext in (".env", ".toml", ".yaml", ".json"):
            self.assertTrue(private_text('{"AWS_SECRET_ACCESS_KEY":"example"}', ext))
        self.assertEqual([(2, "credential", "high")], [x for x in findings(
            "X=abc\nAWS_SECRET_ACCESS_KEY=example", ".env") if x[0]])
        self.assertFalse(private_text("permissions:\n  id-token: write", ".yml"))
        self.assertFalse(private_text("token = state.set(False)", ".py"))

    def test_import_boundaries(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "export"
            write(path, dict(success=True))
            self.assertEqual(1, import_results("promptfoo", path)["passed"])
            for row in (dict(success=True, metricsData=[dict(success="false")]),
                        dict(success=True, metricsData=[], metrics_data=[]),
                        dict(success=False, metricsData=[dict(success=True)])):
                write(path, dict(testCases=[row]))
                with self.assertRaises(ValueError):
                    import_results("deepeval", path)

    def test_hash_cache_is_scoped(self):
        with tempfile.TemporaryDirectory() as folder, hash_phase():
            path = Path(folder) / "a"
            path.write_text("aa")
            before = sha256_file(path)
            path.write_text("bb")
            reset_hashes()
            self.assertNotEqual(before, sha256_file(path))


class Project(EvaluationProject):
    def test_untracked_pin_is_not_a_commit(self):
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        write(self.root / ".trust/inventory.json", inventory(self.root, [self.file]))
        with self.assertRaisesRegex(ValueError, "Commit"):
            check_inventory(self.root, [self.file], True)

    def test_stale_run_keeps_identity(self):
        self.profiles()
        run = generate(self.root, self.contract)
        write(self.root / "protocol.json", {"temperature": 0})
        result = self.check(1, "--require-run", "agent:local=" + run["run_id"])["required_runs"][0]
        self.assertEqual(("failed", "local", run["sha256"]),
                         (result["decision"], result["source"], result["run_sha256"]))

    @unittest.skipUnless(importlib.util.find_spec("pytest"), "install the pytest extra")
    def test_public_full_manifest(self):
        test = "tests/test_agent.py"
        marker = "non-secret-parameter"
        (self.root / test).write_text("import pytest\n@pytest.mark.parametrize('n',[1],ids=['"
                                      + marker + "'])\ndef test_value(n): assert n == 1\n")
        status, output = self.cli("add", "src/agent.py", "--name", "example", "--runner", "pytest",
                                  "--tests", test, "--public")
        self.assertEqual(0, status, output)
        draft = (self.file.parent.parent / "example/trust.yaml").read_text()
        self.assertNotIn(marker, output + draft)
        raw = test + "::test_value[" + marker + "]"
        key = portable_id(raw)
        self.assertIn(key, draft)
        self.assertEqual({key: "passed"}, match_tests([key], {raw: "passed"}))
        self.assertEqual({raw: "passed"}, match_tests([raw], {raw: "passed"}))

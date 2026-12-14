"""End-to-end checks for reviewed datasets, protocol gates and isolated discovery."""

import json
import shutil
from unittest import mock

from helpers import ROOT
from test_integrity import read, write
from test_release_features import MANIFEST, PAIR
from test_verification import EvaluationProject
from trustlib.comparison import compare_runs
from trustlib.protocol import gate_results, scorer_warnings
from trustlib.runs import decision, digest, generate, verify_run
from trustlib.runtime import Denied, TicketRuntime


class DatasetTests(EvaluationProject):
    def setUp(self):
        super().setUp()
        self.data = self.root / "cases.jsonl"
        self.rows = [dict(id=str(i), predicted=v, expected=v, batch=0) for i, v in enumerate(("a", "b", "a", "b"))]
        self.data.write_text("".join(json.dumps(dict(key=r["id"], answer=r["expected"])) + "\n" for r in self.rows))
        self.gate = dict(comparator=">=", threshold=1, scorer="exact_match")
        self.protocol = dict(schema_version="1.0", labels=["a", "b"],
                             gates={"metrics.hit_rate": self.gate},
                             dataset=dict(path="cases.jsonl", id_field="key", expected_field="answer",
                                          require_all_cases=True, allow_extra_cases=False))

    def evaluate(self, rows, values=None):
        evidence = dict(cases=rows, values=values or {"metrics.hit_rate": 1},
                        batches=[dict(batch=0, latency_ms=20, attempts=1)])
        self.profiles(f"print({json.dumps(evidence)!r})", self.protocol)
        return generate(self.root, self.contract)

    def test_incompatible_measurement_rejected_before_production(self):
        for key in ("metrics.latency_ms", "metrics.cost_usd"):
            self.protocol["gates"] = {key: dict(scorer="accuracy", comparator="<=", threshold=.5)}
            with self.assertRaisesRegex(ValueError, "incompatible scorer"):
                self.evaluate([dict(row, predicted="b" if row["expected"] == "a" else "a")
                               for row in self.rows], {key: 0})
        self.assertFalse((self.root / ".trust/runs").exists())

    def test_reviewed_support_and_public_labels(self):
        self.gate.update(scorer="f1", average="binary", zero_division=0, positive_label="b", min_support=3)
        with self.assertRaisesRegex(ValueError, "min_support"):
            self.evaluate(self.rows)
        self.gate["min_support"] = 2
        record = self.evaluate(self.rows)
        report = self.check(0, "--require-run", "agent:local=" + record["run_id"], "--public",
                            "--require-dataset", "--require-independent-scoring")
        gate = report["required_runs"][0]["gates"]["metrics.hit_rate"]
        self.assertEqual(2, gate["classes"][0]["tp"])
        self.assertEqual("redacted", gate["classes"][0]["label"])
        self.assertEqual("redacted", gate["positive_label"])

    def test_coverage_required_by_cli_and_runtime(self):
        record = self.evaluate(self.rows[:1])
        self.assertEqual("failed", record["status"])
        run_id = record["run_id"]
        result = self.check(1, "--require-run", f"agent:local={run_id}")["required_runs"][0]
        self.assertEqual(dict(binding="dataset", expected=4, received=1, missing=3, extra=0),
                         result["case_coverage"])
        self.assertIsNone(result["gates"]["metrics.hit_rate"]["actual"])
        self.assertEqual(1, self.cli("verify", self.contract, "--run-id", run_id)[0])
        runtime = TicketRuntime(self.root / "db", self.root)
        self.addCleanup(runtime.close)
        with self.assertRaises(Denied):
            runtime.register(self.contract, run_id)

    def test_valid_pair_and_reviewed_dataset_drift(self):
        pair = [self.evaluate(self.rows)["run_id"] for _ in range(2)]
        result = compare_runs(self.root, *pair)
        self.assertEqual([4, 4], [r["case_coverage"]["received"] for r in result["runs"]])
        self.data.write_text(self.data.read_text() + "\n")
        with self.assertRaisesRegex(ValueError, "cases.jsonl"):
            compare_runs(self.root, *pair)

    def test_relabelling_extras_duplicates_and_invalid_predictions(self):
        bad = [
            [dict(self.rows[0], expected="b", predicted="b"), *self.rows[1:]],
            [*self.rows, dict(self.rows[0], id="extra")],
            [*self.rows, self.rows[0]],
            [dict(self.rows[0], predicted="other"), *self.rows[1:]],
            [dict(self.rows[0], predicted=" ", expected=" "), *self.rows[1:]],
        ]
        for index, rows in enumerate(bad):
            with self.subTest(index=index):
                self.assertIn(self.evaluate(rows)["status"], ("failed", "incomplete"))

    def test_checksum_alone_cannot_confirm_changed_expected(self):
        record = self.evaluate(self.rows)
        record["evidence"]["cases"][0].update(expected="b", predicted="b")
        del record["sha256"]
        record["sha256"] = digest(record)
        write(self.root / ".trust/runs" / record["run_id"] / "run.json", record)
        with self.assertRaisesRegex(ValueError, "decision differs"):
            verify_run(self.root, self.contract, record["run_id"])

    def test_duplicate_reference_or_invalid_vocabulary_fails_before_production(self):
        for source in ('[{"key":"1","answer":"a"},{"key":"1","answer":"b"}]',
                       '[{"key":"x","answer":"unknown"}]', '[]', '[{"key":"","answer":"a"}]'):
            self.data.write_text("\n".join(json.dumps(r) for r in json.loads(source)))
            with self.assertRaisesRegex(ValueError, "dataset"):
                self.evaluate(self.rows)

    def test_slice_scores_use_only_reviewed_members(self):
        self.slice()
        write(self.root / "group.json", ["0", "1"])
        self.protocol["gates"] = {"slices.group": self.gate}
        self.rows[2]["predicted"] = "b"
        result = self.evaluate(self.rows, {"slices.group": 1})
        self.assertEqual("passed", result["status"])
        write(self.root / "group.json", ["0", "unknown"])
        self.assertIn("subset", self.cli("lint")[1])

    def test_legacy_python_call_signatures(self):
        spec = {"gates": self.protocol["gates"], "test_ids": ["example"]}
        evidence = {"values": {"metrics.hit_rate": 1}, "cases": self.rows}
        self.assertEqual(1, gate_results(spec, evidence)["metrics.hit_rate"]["actual"])
        self.assertEqual([], decision(spec, evidence, {"example": "passed"}))

    def test_legacy_structured_suite_and_opaque_aggregate(self):
        self.protocol = {"suite_path": "reference.json", "gates": {"metrics.accuracy": {
            "comparator": ">=", "threshold": 1}}}
        write(self.root / "reference.json", self.rows)
        self.assertEqual("failed", self.evaluate(self.rows[:1], {"metrics.accuracy": 1})["status"])
        self.profiles()
        record = generate(self.root, self.contract)
        report = self.check(0, "--require-run", "agent:local=" + record["run_id"])
        self.assertEqual("producer", report["required_runs"][0]["case_coverage"]["binding"])

    def test_gate_typos_and_unsupported_versions(self):
        for protocol in (dict(self.protocol, schema_version="9.0"),
                         dict(self.protocol, dataset=dict(self.protocol["dataset"], allow_extra_cases=True)),
                         dict(self.protocol, gates={"bad": dict(self.gate, score="accuracy")}),
                         {"gates": {"bad": dict(comparator=">=", threshold=.5, score="accuracy")}},
                         {"gates": {"bad": dict(self.gate, scorer="similarity")}},
                         dict(self.protocol, gates={"bad": dict(comparator=">=", threshold=.5)})):
            with self.subTest(protocol=protocol):
                self.profiles(protocol=protocol)
                self.assertEqual(1, self.cli("lint")[0])
                self.assertEqual(1, self.cli("eval", "preflight", self.contract)[0])

    def test_custom_scorer_requires_a_reviewed_choice_in_strict_mode(self):
        self.profiles(protocol={"gates": {"metrics.hit_rate": dict(comparator=">=", threshold=.5)}})
        self.assertEqual(0, self.cli("lint")[0])
        self.assertIn("explicit scorer", self.cli("lint", "--strict")[1])
        write(self.root / "protocol.json", {"gates": {"metrics.hit_rate": dict(self.gate, scorer="producer")}})
        self.assertEqual([], list(scorer_warnings(self.root, self.evaluation)))

    def test_selected_profile_independent_of_other_external_inputs(self):
        for folder in ("components", "case-studies", "evals", "schema", "policies", "examples", "tests", "docs",
                       "framework", "trustlib"):
            shutil.copytree(ROOT / folder, self.root / folder, dirs_exist_ok=True)
        # Use the source project's schema and policy for its archived runs.
        (self.root / ".trust/config.json").unlink()
        write(self.root / "evals/triage-protocol.json", {"test_ids": []})
        self.assertEqual("passed", verify_run(self.root, MANIFEST, PAIR[0])["status"])
        self.assertEqual(2, len(compare_runs(self.root, *PAIR)["runs"]))
        self.assertEqual(0, self.cli("eval", "preflight", MANIFEST, "--profile", "astra")[0])
        self.assertEqual(1, self.cli("lint", MANIFEST)[0])
        with mock.patch("trustlib.cli.docs_errors", return_value=[]), mock.patch("trustlib.cli.registry_errors", return_value=[]):
            self.assertIn("unique test IDs", self.cli("check")[1])

    def test_preflight_catches_omission_without_running_producer(self):
        command = ["python3", "-m", "unittest", "discover", "-s", "tests", "-p", "test_fresh.py"]
        protocol = dict(command=command, test_ids=["test_fresh.New.test_ok"])
        path = self.root / "tests/test_fresh.py"
        path.write_text("import unittest\nclass New(unittest.TestCase):\n    def test_ok(self): raise AssertionError()")
        self.profiles('raise AssertionError("producer started")', protocol)
        with mock.patch("trustlib.runs.subprocess.run", side_effect=AssertionError):
            for op in ("preflight", "run"):
                code, out = self.cli("eval", op, self.contract)
                self.assertEqual(1, code)
                self.assertIn("protocol inputs", out)
        self.assertFalse((self.root / ".trust/runs").exists())
        write(self.root / "protocol.json", dict(protocol, inputs=["tests/test_fresh.py"]))
        self.assertEqual(0, self.cli("eval", "preflight", self.contract, "--collect")[0])
        path.write_text('raise RuntimeError("import")')
        self.assertEqual(0, self.cli("eval", "preflight", self.contract)[0])
        self.assertEqual(1, self.cli("eval", "preflight", self.contract, "--collect")[0])
        self.assertFalse((self.root / ".trust/runs").exists())

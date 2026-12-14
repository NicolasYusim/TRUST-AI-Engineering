"""Regression tests for controls, diagnostic privacy and ticket store migration."""

import importlib.util
import json
import shutil
import sqlite3
import unittest
from unittest import mock

from helpers import ROOT
from test_integrity import read, write
from test_verification import EvaluationProject
from trustlib import framework
from trustlib.evidence import measurement_contracts
from trustlib.privacy import redact
from trustlib.runtime import SCHEMA, TicketRuntime
from trustlib.workspace import placeholders


class UpgradeTests(EvaluationProject):
    def test_one_observation_many_thresholds(self):
        second = dict(self.metric, threshold=.75)
        self.evaluation["blocking_metrics"]["second"] = second
        self.save()
        self.check(0, "--require-measurements")
        for key, value in (("unit", "seconds"), ("method", "Count visits"), ("observed", .9)):
            with self.subTest(key=key):
                self.evaluation["blocking_metrics"]["second"] = dict(second, **{key: value})
                with self.assertRaisesRegex(ValueError, "shared result_key"):
                    measurement_contracts(self.manifest, self.root)
                write(self.file, self.manifest)
                self.assertEqual("TRUST.MeasurementContract", self.check()["findings"][0]["rule_id"])

    def test_conflicting_units_in_different_components(self):
        second = read(self.file)
        second["component"] = "another"
        second["evaluation"]["blocking_metrics"]["control_readiness"]["unit"] = "seconds"
        path = self.file.parent.parent / "another/trust.yaml"
        path.parent.mkdir()
        write(path, second)
        self.assertIn("inconsistent measurement", self.cli("lint")[1])
        self.assertIn("TRUST.MeasurementContract", {f["rule_id"] for f in self.check()["findings"]})

    def test_inferred_artifact_and_explicit_bindings(self):
        key = "resilience.bounded_recovery"
        bindings = self.check(0)["components"][self.contract]["control_bindings"]
        self.assertEqual("inferred", bindings[key])
        self.assertEqual("artifact_only", bindings["operations.runbook"])
        file = self.file.with_name("control-tests.json")
        write(file, {key: self.suite["test_ids"]})
        self.assertEqual("explicit", self.check(0)["components"][self.contract]["control_bindings"][key])
        self.control["test_ids"] = self.suite["test_ids"]
        write(self.file, self.manifest)
        self.assertIn("conflicting binding", self.cli("lint")[1])

    def test_high_risk_explicit_policy(self):
        for folder in ("components", "case-studies", "evals", "schema", "policies", "examples", "tests", "docs",
                       "framework", "trustlib", "registry", "reports", "principles", "code-review"):
            shutil.copytree(ROOT / folder, self.root / folder, dirs_exist_ok=True)
        (self.root / ".trust/config.json").unlink()
        router = self.root / "components/support-ticket-router/trust.yaml"
        value = read(router)
        del value["operations"]["alerts"]["test_ids"]
        write(router, value)
        with mock.patch("trustlib.cli.docs_errors", return_value=[]), mock.patch("trustlib.cli.registry_errors", return_value=[]):
            (self.root / "reports/coverage.md").write_text(framework.coverage_markdown(self.root))
            self.check(0)
            report = self.check(1, "--require-explicit-controls")
            self.assertEqual("TRUST.InferredControl", report["findings"][0]["rule_id"])

    def test_mapping_is_pinned_while_suite_runs(self):
        file = self.file.with_name("control-tests.json")
        write(file, {"resilience.bounded_recovery": self.suite["test_ids"]})

        def mutation(*_):
            file.write_text("{}")
            return dict.fromkeys(self.suite["test_ids"], "passed"), []

        with mock.patch.object(framework, "_run_unittest", mutation):
            self.assertEqual("TRUST.EvidenceChanged", self.check()["findings"][0]["rule_id"])

    def test_prose_is_not_a_generated_rationale(self):
        self.assertEqual([], list(placeholders("Generated code is screened before release.")))
        self.assertTrue(list(placeholders(self.manifest)))

    def test_unignored_runs_block_privacy_checks(self):
        self.assertEqual(0, self.cli("doctor", "--privacy")[0])
        (self.root / ".trust/.gitignore").unlink()
        self.assertEqual(1, self.cli("doctor", "--privacy")[0])

    @unittest.skipUnless(importlib.util.find_spec("pytest"), "install the pytest extra")
    def test_private_parameters_stay_local(self):
        addresses = ["first@" + "example.invalid", "second@" + "example.invalid", "+1-" + "202-555-0142"]
        source = self.root / "tests/test_agent.py"
        source.write_text("import pytest\n@pytest.mark.parametrize('name', " + repr(addresses) +
                          ")\ndef test_names(name): assert False\n")
        code, out = self.cli("add", "src/agent.py", "--runner", "pytest", "--name", "param",
                             "--tests", "tests/test_agent.py")
        self.assertEqual(0, code, out)
        self.assertIn("neutral pytest", out)
        draft = self.file.parent.parent / "param/trust.yaml"
        self.assertNotIn(addresses[0], draft.read_text())
        self.assertIn("[sha256-", draft.read_text())
        # Check the doctor still warns about private legacy drafts.
        legacy = read(draft)
        legacy["evaluation"]["suite"]["test_ids"][0] = "tests/test_agent.py::test_names[" + addresses[0] + "]"
        write(draft, legacy)
        code, diagnosis = self.cli("doctor", "--privacy")
        self.assertEqual(1, code)
        self.assertIn("sensitive metadata", diagnosis)
        draft.unlink()
        ids = ["tests/test_agent.py::test_names[" + v + "]" for v in addresses]
        self.suite.update(command=["python3", "-m", "pytest", "tests/test_agent.py"],
                          test_ids=ids, sha256=framework.sha256_file(source))
        self.metric["test_ids"] = ids
        result = read(self.artifact)
        result.update(test_ids=ids, command=self.suite["command"])
        result["suite"]["sha256"] = self.suite["sha256"]
        result["result_tests"][self.metric["result_key"]] = ids
        write(self.artifact, result)
        self.save()
        code, text = self.cli("check", "--json-out", str(self.report), "--sarif-out", str(self.sarif))
        self.assertEqual(1, code)
        for raw in addresses:
            for output in (out, diagnosis, text, self.report.read_text(), self.sarif.read_text()):
                self.assertNotIn(raw, output)
        observed = read(self.report)["components"][self.contract]["required_tests"]
        self.assertEqual(len(addresses), len(observed))
        self.assertEqual({"failed"}, set(observed.values()))
        fingerprints = {json.dumps(r["partialFingerprints"]) for r in read(self.sarif)["runs"][0]["results"]}
        self.assertGreaterEqual(len(fingerprints), 2)

    @unittest.skipUnless(importlib.util.find_spec("pytest"), "install the pytest extra")
    def test_pytest_preflight_is_collection_only(self):
        path = self.root / "tests/test_fresh.py"
        path.write_text("def test_sample(): raise AssertionError()")
        protocol = dict(inputs=["tests/test_fresh.py"], command=["python3", "-m", "pytest", "tests/test_fresh.py"],
                        test_ids=["tests/test_fresh.py::test_sample"])
        self.profiles("raise AssertionError()", protocol)
        self.assertEqual(0, self.cli("eval", "preflight", self.contract, "--collect")[0])
        path.write_text("def test_other(): pass")
        self.assertEqual(1, self.cli("eval", "preflight", self.contract, "--collect")[0])
        self.assertFalse((self.root / ".trust/runs").exists())

    def test_detect_common_private_parameters(self):
        for value in ("/" + "Users/" + "fixture/Documents/input", "token=" + "synthetic",
                      "ghp" + "_" + "x"*30, "bearer " + "x"*22):
            self.assertNotIn(value, redact("case[" + value + "]"))

    def test_schema_upgrade_retires_only_unversioned_authority(self):
        db = self.root / "old.db"
        old = sqlite3.connect(db)
        old.executescript(SCHEMA)
        old.execute("INSERT INTO tickets VALUES('org','ticket','new')")
        old.execute("INSERT INTO claims VALUES('claim','manifest','profile','run','digest','subject',NULL)")
        for used in (0, 1):
            old.execute("INSERT INTO permits VALUES(?, 'claim','actor','org','ticket','old','grant',4102444800,?)",
                        (str(used), used))
        old.execute("INSERT INTO operations VALUES('actor','org','op','1','ticket','new')")
        old.commit()
        old.close()
        for _ in range(2):
            runtime = TicketRuntime(db, self.root)
            try:
                self.assertEqual(3, runtime.db.execute("PRAGMA user_version").fetchone()[0])
                self.assertEqual(0, runtime.db.execute("SELECT COUNT(*) FROM permits WHERE consumed=0").fetchone()[0])
                self.assertEqual(["0"], [r[0] for r in runtime.db.execute(
                    "SELECT object_id FROM events WHERE event='permit_invalidated'")])
                receipt = runtime.execute("1", "actor", "org", "ticket", "new", "op")
                self.assertEqual("new", receipt["queue"])
            finally:
                runtime.close()

    def test_unknown_database_version_is_untouched(self):
        file = self.root / "future.db"
        db = sqlite3.connect(file)
        db.execute("PRAGMA user_version=4")
        db.close()
        old = file.read_bytes()
        with self.assertRaisesRegex(ValueError, "unsupported"):
            TicketRuntime(file, self.root)
        self.assertEqual(old, file.read_bytes())

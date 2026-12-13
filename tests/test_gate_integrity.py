"""Regression coverage for saved, fresh, tracked and signed evidence."""

import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from helpers import ROOT
import test_cli
from test_integrity import read, write
from test_verification import EvaluationProject
from trustlib.framework import manifest_paths, verify_components
from trustlib.privacy import PUBLIC, sensitive
from trustlib.reporting import portable_report
from trustlib.runs import decision, digest, generate, read_run, verify_run
from trustlib.runtime import Denied, TicketRuntime
from trustlib.schema import validate_schema
from trustlib.telemetry import validate_batches


class Contracts(EvaluationProject):
    def test_ratio_meaning_bounds_and_precision(self):
        write(self.root / "data.json", [{"id": "a", "expected": "review"}])
        base = dict(threshold=.5, comparator=">=")
        for changes in (dict(threshold=-.01), dict(threshold=1.01), dict(scorer="review_rate"),
                        dict(scorer="unsafe_route_rate"), dict(precision=True), dict(precision=16)):
            self.profiles(protocol=dict(suite_path="data.json", gates={"metrics.accuracy": dict(base, **changes)}))
            self.assertEqual(1, self.cli("eval", "preflight", self.contract)[0])
        self.profiles(protocol=dict(suite_path="data.json", gates={
            "metrics.accuracy": dict(base, scorer="exact_match")}))
        self.assertEqual(0, self.cli("eval", "preflight", self.contract)[0])

    def test_rounding_never_relaxes_thresholds(self):
        rows = [dict(id=str(i), expected="a", predicted="a" if i else "b") for i in range(3)]
        evidence = dict(cases=rows, values={"metrics.accuracy": .666667})
        gate = dict(comparator=">=", threshold=.666667, scorer="accuracy", precision=6)
        spec = dict(gates={"metrics.accuracy": gate}, test_ids=[])
        self.assertIn("does not satisfy", decision(spec, evidence, {})[0])
        gate["threshold"] = .66
        self.assertEqual([], decision(spec, evidence, {}))
        gate.pop("precision")
        self.assertIn("differs", decision(spec, evidence, {})[0])

    def test_telemetry_checked_before_completion_and_on_read(self):
        batch = dict(batch=0, attempts=1, latency_ms=.01)
        evidence = dict(cases=[dict(id="one", expected="a", predicted="a", batch=0)],
                        values={"metrics.control_readiness": 1})
        for changes in (dict(batch=True), dict(batch=1), dict(attempts=0), dict(latency_ms=-1),
                        dict(cost_usd=True), dict(cost_usd=float("inf")), dict(usage={"calls": -2}),
                        dict(usage={"calls": False}), dict(usage="one")):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_batches(dict(evidence, batches=[dict(batch, **changes)]))
        with self.assertRaises(ValueError):
            validate_batches(dict(evidence, batches=[batch, batch]))
        for count in (0, 1):
            evidence["batches"] = [dict(batch, attempts=count)]
            self.profiles(f"print({json.dumps(evidence)!r})")
            run = generate(self.root, self.contract)
            self.assertEqual("passed" if count else "incomplete", run["status"])
        run["evidence"]["batches"][0]["attempts"] = 0
        run.pop("sha256")
        run["sha256"] = digest(run)
        write(self.root / ".trust/runs" / run["run_id"] / "run.json", run)
        with self.assertRaisesRegex(ValueError, "attempt"):
            read_run(self.root, run["run_id"])

    def test_unbound_metric_module_is_not_executable_evidence(self):
        source = self.root / "tests/test_measurement.py"
        source.write_text("import unittest\nclass Measurement(unittest.TestCase):\n    def test_score(self): pass\n")
        self.suite["command"][-2] = "test*.py"
        self.suite["test_ids"].append("test_measurement.Measurement.test_score")
        self.metric["test_ids"] = self.suite["test_ids"][:]
        self.save()
        self.assertIn("test_measurement", self.cli("doctor", "--strict")[1])
        self.assertEqual(0, self.check()["commands_run"])

    def test_saved_import_closure_reaches_transitive_helper(self):
        test = self.root / "tests/test_agent.py"
        test.write_text("import calibration\n" + test.read_text())
        (self.root / "tests/calibration.py").write_text("import adjustment")
        (self.root / "tests/adjustment.py").write_text("THRESHOLD = 1")
        self.manifest["implementation"].setdefault("dependencies", []).append("tests/calibration.py")
        self.save()
        self.assertIn("adjustment.py", self.cli("doctor", "--strict")[1])
        self.assertEqual(0, self.check()["commands_run"])

    def configure_policy(self, **rules):
        policy = read(self.policy)
        policy["tiers"]["low"].update(rules)
        write(self.policy, policy)

    def test_policy_binds_profile_and_invalidates_permit_on_remapping(self):
        self.configure_policy(required_executable_controls=["resilience.bounded_recovery"])
        file = self.file.with_name("control-tests.json")
        mapping = {"resilience.bounded_recovery": self.suite["test_ids"]}
        write(file, mapping)
        self.profiles(protocol={"test_ids": ["test_agent.AgentTests.test_other"]})
        with self.assertRaisesRegex(ValueError, "explicit test IDs"):
            generate(self.root, self.contract)
        self.profiles(protocol={"command": ["python3", "-m", "unittest", "discover", "-s", "other"]})
        with self.assertRaisesRegex(ValueError, "same test module"):
            generate(self.root, self.contract)
        self.profiles()
        record = generate(self.root, self.contract)
        runtime = TicketRuntime(self.root / "tickets.db", self.root)
        self.addCleanup(runtime.close)
        runtime.add_ticket("tenant", "ticket", "initial")
        runtime.grant("actor", "tenant", "queue", self.contract, "local")
        claim = runtime.register(self.contract, record["run_id"])
        request = ("actor", "tenant", "ticket", "queue")
        permit = runtime.permit(claim, *request)
        file.write_text(json.dumps(mapping))
        with self.assertRaisesRegex(ValueError, "stale"):
            verify_run(self.root, self.contract, record["run_id"])
        with self.assertRaises(Denied):
            runtime.execute(permit, *request, "request")
        self.assertIsNone(runtime.receipt("actor", "tenant", "request"))

    def test_runtime_and_ci_apply_same_optional_scoring_checks(self):
        self.profiles()
        runtime = TicketRuntime(self.root / "tickets.db", self.root)
        self.addCleanup(runtime.close)
        for flag in ("dataset", "independent_scoring"):
            self.configure_policy(required_run_checks=[flag])
            record = generate(self.root, self.contract)
            self.check(1)
            self.check(1, "--require-run", "agent:local=" + record["run_id"])
            with self.assertRaises(ValueError):
                runtime.register(self.contract, record["run_id"])
        self.configure_policy(required_run_checks=["unknown"])
        self.assertEqual(1, self.cli("lint")[0])

    def test_private_settings_never_become_free_text(self):
        self.profiles()
        field = "evaluation.generation.profiles.local.configuration"
        secret = "synthetic-private-value"
        self.evaluation["generation"]["profiles"]["local"]["configuration"] = {"openai_api_key": secret}
        write(self.file, self.manifest)
        self.configure_policy(required_values={field: {"api_token": secret + "-expected"}})
        _, standard = self.cli("check", "--public", "--json-out", str(self.report), "--sarif-out", str(self.sarif))
        status, doctor = self.cli("doctor", "--privacy")
        self.assertEqual(1, status)
        self.assertIn("sensitive", doctor)
        for text in (standard, doctor, self.report.read_text(), self.sarif.read_text()):
            self.assertNotIn(secret, text)
        for name in ("db_password", "api_token", "openai_api_key"):
            self.assertTrue(sensitive({name: secret}))
        self.assertFalse(sensitive({"input_tokens": 123}))
        gates = {key: {"actual": .5} for key in ("configuration", "adapter", "disagreements")}
        token = PUBLIC.set(True)
        try:
            self.assertEqual(gates, portable_report({"gates": gates}, self.root)["gates"])
        finally:
            PUBLIC.reset(token)

    def test_project_schema_restrictions_and_calendar(self):
        file = self.root / ".trust/schema/trust.schema.json"
        schema = read(file)
        schema["properties"]["owner"]["maxLength"] = 2
        write(file, schema)
        self.assertIn("too long", self.cli("lint")[1])
        schema["properties"]["owner"]["anyOf"] = []
        write(file, schema)
        self.assertIn("unsupported schema keyword", self.cli("lint")[1])
        for date in ("20261210", "2026-W21-2", "2026-02-29"):
            self.assertTrue(validate_schema(date, {"format": "date"}, {}))

    @unittest.skipUnless(importlib.util.find_spec("pytest"), "pytest extra")
    def test_pytest_configuration_and_missing_fixtures(self):
        (self.root / "tests/test_score.py").write_text("def test_score(score): assert score == 1")
        protocol = dict(command=["python3", "-m", "pytest", "tests/test_score.py"],
                        test_ids=["tests/test_score.py::test_score"], inputs=["tests/test_score.py"])
        self.profiles("raise AssertionError()", protocol)
        command = ("eval", "preflight", self.contract, "--collect")
        self.assertEqual(1, self.cli(*command)[0])
        for path, body in (("tests/conftest.py", "import pytest\n@pytest.fixture\ndef score(): return 1"),
                           ("pyproject.toml", "[tool.pytest.ini_options]\naddopts = '-q'")):
            (self.root / path).write_text(body)
            self.assertIn(path, self.cli(*command)[1])
            protocol["inputs"].append(path)
            self.profiles("raise AssertionError()", protocol)
        self.assertEqual(0, self.cli(*command)[0])
        self.assertFalse((self.root / ".trust/runs").exists())

    @unittest.skipUnless(shutil.which("ssh-keygen") and shutil.which("git"), "OpenSSH and Git")
    def test_signed_measurement_and_runtime(self):
        self.configure_policy(required_run_checks=["signature"])
        self.profiles()
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"GITHUB_ACTIONS": "false"}):
            key = Path(tmp) / "ephemeral"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-C", "fixture", "-N", "", "-f", str(key)],
                           check=True)
            trusted = Path(tmp) / "allowed"
            trusted.write_text("trust-evaluator " + key.with_suffix(".pub").read_text())

            def git(*args):
                subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True)

            git("init", "-q")
            git("add", ".")
            git("-c", "commit.gpgSign=false", "-c", "user.name=fixture", "-c", "user.email=test@example.invalid",
                "commit", "-qm", "fixture")
            run_id = generate(self.root, self.contract)["run_id"]
            args = ("--run-id", run_id)
            verify = ("verify", self.contract, *args, "--require-signature", str(trusted))
            self.assertEqual(1, self.cli(*verify)[0])
            self.assertEqual(0, self.cli("eval", "sign", self.contract, *args, "--key", str(key),
                                         "--evaluator-version", "1.0")[0])
            self.assertEqual(0, self.cli(*verify)[0])
            backup = trusted.read_text()
            trusted.write_text(backup.replace("trust-evaluator", "other"))
            self.assertEqual(1, self.cli(*verify)[0])
            trusted.write_text(backup)
            self.check(0, "--require-run", "agent:local=" + run_id, "--require-signature", str(trusted))
            runtime = TicketRuntime(self.root / "tickets.db", self.root, allowed_signers=trusted)
            self.addCleanup(runtime.close)
            runtime.register(self.contract, run_id)
            path = self.root / ".trust/runs" / run_id / "run.attestation.json"
            envelope = read(path)
            envelope["statement"]["evaluator_version"] = "2.0"
            write(path, envelope)
            self.assertEqual(1, self.cli(*verify)[0])
            with self.assertRaises(ValueError):
                runtime.register(self.contract, run_id)


class Onboarding(unittest.TestCase):
    def test_track_checks_freshness_and_outcomes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            def run(*args):
                return test_cli.CliAdoptionTests().run_cli(root, *args)[0]
            self.assertEqual(0, run("init", "--minimal"))
            self.assertEqual(1, run("check"))
            model = root / "model.json"
            model.write_text("1")
            test = root / "tests/test_model.py"
            test.parent.mkdir()
            test.write_text("import unittest\nclass Model(unittest.TestCase):\n    def test_one(self): pass")
            args = ("track", "model.json", "--tests", "tests/test_model.py")
            self.assertEqual(0, run(*args))
            self.assertEqual(0, run("check"))
            self.assertEqual(0, run("doctor", "--strict", "--privacy"))
            self.assertEqual(1, run("check", "--require-measurements"))
            self.assertEqual(2, run("check", "--json-out", str(model)))
            self.assertEqual("1", model.read_text())
            model.write_text("2")
            self.assertEqual(1, run("check"))
            self.assertEqual(1, run(*args))
            self.assertEqual(0, run(*args, "--refresh"))
            test.write_text(test.read_text().replace("pass", "self.skipTest('skipped')"))
            self.assertEqual(1, run(*args, "--refresh"))
            self.assertEqual(1, run("check"))

    def test_component_attribution(self):
        records = {}
        selected = manifest_paths(ROOT)
        from trustlib.framework import _run_unittest
        def simulate(command, root):
            outcomes, problems = _run_unittest(command, root)
            for name in outcomes:
                if name.endswith("test_triage_review_and_recorded_rows"):
                    outcomes[name] = "failed"
                    problems.append("evaluation command failed (1)")
            return outcomes, problems

        with patch("trustlib.framework._run_unittest", side_effect=simulate):
            total, errors = verify_components(selected, ROOT, records=records)
        self.assertEqual(8, total)
        self.assertEqual(["support-ticket-triage"], [p.parent.name for p, findings in errors.items() if findings])

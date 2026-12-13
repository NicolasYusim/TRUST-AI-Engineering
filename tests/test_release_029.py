"""Compatibility and regression scenarios for tracked projects and signed runs."""

import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import test_cli
from helpers import ROOT
from test_integrity import read, write
from test_verification import EvaluationProject
from trustlib.framework import _run_adapter
from trustlib.provenance import sign_run
from trustlib.protocol import unit_error
from trustlib.runs import digest, generate, read_run
from trustlib.runtime import Denied, TicketRuntime
from trustlib.schema import validate_schema


class TrackedProject(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.baseline = self.root / ".trust/track.json"
        self.pin = self.root / ".trust/inventory.json"
        self.report = self.root / "report.json"
        self.sarif = self.root / "report.sarif"
        self.cli = lambda *a: test_cli.CliAdoptionTests().run_cli(self.root, *map(str, a))
        self.ok("init", "--minimal")
        (self.root / "tests").mkdir()
        self.test = self.root / "tests/test_model.py"
        self.test.write_text("import unittest\nclass T(unittest.TestCase):\n    def test_first(self): pass\n")
        self.args = ("--tests", "tests/test_model.py")
        write(self.root / "model.json", [1])
        write(self.root / "prompt.json", {"text": "fixture"})

    def ok(self, *args):
        status, output = self.cli(*args)
        self.assertEqual(0, status, output)
        return output

    def check(self, expected=0, *args):
        status, output = self.cli("check", "--public", "--json-out", self.report, "--sarif-out", self.sarif, *args)
        self.assertEqual(expected, status, output)
        data = read(self.report)
        self.assertEqual("failed" if expected else "passed", data["decision"])
        self.assertEqual(data["check_id"], read(self.sarif)["runs"][0]["automationDetails"]["guid"])
        return data

    def test_refresh_keeps_inputs_and_refuses_silent_test_removal(self):
        self.test.write_text(self.test.read_text() + "    def test_second(self): pass\n")
        self.ok("track", "model.json", *self.args, "--dependency", "prompt.json")
        write(self.root / "model.json", [2])
        self.ok("track", "model.json", "--refresh")
        self.ok("track", "model.json", *self.args, "--refresh")
        old = self.baseline.read_bytes()
        self.assertIn("prompt.json", read(self.baseline)["targets"]["model.json"]["inputs"])
        self.test.write_text(self.test.read_text().split("    def test_second")[0])
        self.assertIn("--replace-scope", self.cli("track", "model.json", "--refresh")[1])
        self.assertEqual(old, self.baseline.read_bytes())
        diff = self.ok("track", "model.json", "--refresh", "--replace-scope", *self.args)
        self.assertIn("- dependencies prompt.json", diff)
        self.assertIn("test_second", diff)
        self.check()

    @unittest.skipUnless(shutil.which("pytest"), "pytest required")
    def test_refresh_remembers_pytest(self):
        self.ok("track", "model.json", *self.args, "--runner", "pytest")
        self.ok("track", "model.json", "--refresh")
        self.assertEqual("pytest", read(self.baseline)["targets"]["model.json"]["runner"])

    def test_minimal_inventory_and_disappearing_dependencies(self):
        self.ok("track", "model.json", *self.args, "--dependency", "prompt.json")
        self.pin.write_text(self.ok("inventory"))
        self.assertEqual("1.1", read(self.pin)["schema_version"])
        for command in ("doctor", "verify", "lint"):
            self.ok(command)
        self.check(0, "--require-inventory")
        self.assertEqual(1, self.cli("verify", "--signature-mode", "verified-inputs")[0])
        self.ok("track", "model.json", "--refresh", "--replace-scope", *self.args)
        result = self.check(1)
        self.assertEqual("TRUST.TrackedInventoryChanged", result["findings"][0]["rule_id"])
        for command in ("doctor", "verify", "lint"):
            self.assertEqual(1, self.cli(command)[0])

    def test_malformed_tracking_replaces_old_success_and_protects_sources(self):
        self.ok("track", "model.json", *self.args)
        previous = self.check()["check_id"]
        self.baseline.write_text("{")
        current = self.check(1, "--invocation-id", "unit-2")
        self.assertNotEqual(previous, current["check_id"])
        self.assertEqual("unit-2", read(self.sarif)["runs"][0]["automationDetails"]["id"])
        self.assertNotEqual(0, self.cli("check", "--json-out", self.baseline)[0])
        self.assertEqual("{", self.baseline.read_text())

    def test_multiple_failures_have_distinct_sarif_fingerprints(self):
        for name in ("model.json", "prompt.json"):
            self.ok("track", name, *self.args)
            write(self.root / name, [2])
        result = self.check(1)
        self.assertEqual(0, result["commands_run"])
        self.assertEqual(["failed"] * 2, [v["decision"] for v in result["tracked"].values()])
        errors = read(self.sarif)["runs"][0]["results"]
        self.assertEqual(2, len({e["partialFingerprints"]["trustFinding/v1"] for e in errors}))
        (self.root / "model.json").unlink()
        self.assertEqual({"TRUST.TrackedInputMissing", "TRUST.TrackedInputChanged"},
                         {f["rule_id"] for f in self.check(1)["findings"]})

    def test_runner_failure_preserves_outcomes(self):
        self.ok("track", "model.json", *self.args)
        with patch("trustlib.tracking._run_adapter", return_value=({"test_model.T.test_first": "failed"}, ["exit"])):
            data = self.check(1)
        self.assertEqual(1, data["commands_run"])
        self.assertEqual("TRUST.TrackedTestFailed", data["findings"][0]["rule_id"])
        self.assertEqual(["failed"], list(data["tracked"]["model.json"]["required_tests"].values()))

    def test_privacy_scans_tracked_files_and_names_skips(self):
        marker = "synthetic-observation-value"
        write(self.root / "prompt.json", {"api_key": marker})
        self.ok("track", "model.json", *self.args, "--dependency", "prompt.json")
        status, message = self.cli("doctor", "--privacy")
        self.assertEqual(1, status)
        self.assertIn("prompt.json", message)
        self.assertNotIn(marker, message)
        (self.root / "prompt.json").write_bytes(b"\x00\xff")
        self.ok("track", "model.json", "--refresh")
        self.assertIn("scan skipped", self.cli("doctor", "--privacy")[1])

    def test_static_imports_include_standalone_entrypoint(self):
        src = self.root / "src"
        src.mkdir()
        (src / "app.py").write_text("from calibration import score")
        (src / "calibration.py").write_text("from weights import score")
        (src / "weights.py").write_text("score = 1")
        args = ("track", "src/app.py", *self.args, "--dependency", "src/calibration.py")
        self.assertIn("weights.py", self.cli(*args)[1])
        self.ok(*args, "--dependency", "src/weights.py")
        (src / "weights.py").write_text("score = 2")
        self.check(1)


class ReleaseChecks(EvaluationProject):
    def test_mixed_project_pins_tracked_targets_but_reads_old_inventory(self):
        pin = self.root / ".trust/inventory.json"
        pin.write_text(self.cli("inventory")[1])
        write(self.root / "model.json", [1])
        self.assertEqual(0, self.cli("track", "model.json", "--tests", "tests/test_agent.py",
                                    "--dependency", "src/agent.py")[0])
        self.check(0)
        self.check(1, "--require-inventory")
        pin.write_text(self.cli("inventory")[1])
        self.check(0, "--require-inventory")
        (self.root / ".trust/track.json").unlink()
        self.assertEqual("TRUST.TrackedInventoryChanged", self.check()["findings"][0]["rule_id"])

    def test_unimported_implementation_is_an_entrypoint(self):
        (self.root / "src/agent.py").write_text("from calibration import score")
        (self.root / "src/calibration.py").write_text("score = 1")
        self.save()
        self.profiles()
        self.assertIn("calibration.py", self.cli("lint")[1])
        self.assertIn("calibration.py", self.cli("eval", "preflight", self.contract)[1])

    def test_malformed_observation_never_reaches_diagnostics(self):
        setting = self.manifest["resilience"]["max_attempts"]
        setting.update(basis="measured", observed=1, method="Maximum measured calls per case",
                       population="All reference cases", evaluated_at=self.suite["evaluated_at"],
                       evidence=self.suite["evidence"], result_key="observations.attempts")
        self.save()
        marker = "synthetic-observation-value"
        for value in ({"api_key": marker}, [marker], marker, -2, 1.5):
            artifact = read(self.artifact)
            artifact["observations"] = {"attempts": dict(value=value, **{k: setting[k] for k in
                                                         ("unit", "population", "method", "evaluated_at")})}
            write(self.artifact, artifact)
            code, output = self.cli("check", "--public", "--json-out", str(self.report), "--sarif-out", str(self.sarif))
            self.assertEqual(1, code)
            self.assertIn("TRUST.ObservationMismatch", self.report.read_text())
            self.assertNotIn(marker, output + self.report.read_text() + self.sarif.read_text()
                             + self.cli("doctor", "--privacy")[1])
        setting["observed"] = -1
        write(self.file, self.manifest)
        self.assertIn("nonnegative", self.cli("lint")[1])

    def test_hard_extra_outcomes_cannot_pass(self):
        self.profiles()
        record = generate(self.root, self.contract)
        key = record["run_id"]
        for state in ("failed", "incomplete", "error", "unexpectedSuccess", "duplicate", "xpass"):
            record["outcomes"]["extra.T.test_one"] = state
            record.pop("sha256")
            record["sha256"] = digest(record)
            write(self.root / ".trust/runs" / key / "run.json", record)
            with self.assertRaisesRegex(ValueError, "outcomes"):
                read_run(self.root, key)

    def test_review_label_warning_and_strict_scoring(self):
        rows = [dict(id=str(i), expected="manual", predicted="manual") for i in range(4)]
        write(self.root / "review.json", rows)
        protocol = dict(schema_version="1.1", dataset={"path": "review.json"},
                        gates={"metrics.review_rate": dict(comparator="<=", threshold=0.1,
                                                           scope="dataset", scorer="review_rate")})
        data = dict(values={"metrics.review_rate": 0}, cases=rows)
        self.profiles(f"print({json.dumps(data)!r})", protocol)
        run = generate(self.root, self.contract)
        flags = ("--require-run", "agent:local=" + run["run_id"])
        self.assertIn("review_label", self.cli("doctor")[1])
        self.assertIn("review_label", self.cli("lint", "--strict")[1])
        self.check(0, *flags)
        self.check(1, *flags, "--require-independent-scoring")
        self.profiles(f"print({json.dumps(data)!r})", dict(protocol, review_label="review"))
        self.assertNotIn("review_label", self.cli("lint", "--strict")[1])

    def test_json_schema_equality_and_numeric_domains(self):
        for value, schema, valid in ((True, {"enum": [1]}, False), ({"x": [False]}, {"const": {"x": [0]}}, False),
                                     (2.0, {"type": "integer"}, True), ("  ", {"minLength": 2}, True),
                                     ([2, 2.0], {"uniqueItems": True}, False)):
            self.assertEqual(valid, not validate_schema(value, schema, schema))
        for unit in ("tokens", "reference_tokens", "attempts", "effects"):
            self.assertTrue(unit_error(1.5, unit))
            self.assertFalse(unit_error(1.0, unit))
        for unit in ("ms", "USD", "USD/month", "ratio", "percent"):
            self.assertTrue(unit_error(-1, unit))
            self.assertFalse(unit_error(0.25, unit))

    def test_unrelated_broken_example_does_not_load(self):
        for name in ("tests", "examples"):
            shutil.copytree(ROOT / name, self.root / name, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
        (self.root / "examples/unit-economics/correct.py").write_text("raise RuntimeError('unrelated')")
        suite = read(ROOT / "components/graphrag-answerer/trust.yaml")["evaluation"]["suite"]
        outcomes, errors = _run_adapter(tuple(suite["command"]), self.root)
        self.assertFalse(errors)
        self.assertEqual(dict.fromkeys(suite["test_ids"], "passed"), outcomes)

    def _granted(self, db, run_id, **options):
        runtime = TicketRuntime(db, self.root, **options)
        runtime.add_ticket("tenant", "ticket", "initial")
        runtime.grant("actor", "tenant", "queue", self.contract, "local")
        revision = runtime.register(self.contract, run_id)
        request = ("actor", "tenant", "ticket", "queue")
        permit = runtime.permit(revision, *request)
        runtime.close()
        return revision, request, permit

    def test_migrating_a_version_two_store_preserves_receipts(self):
        self.profiles()
        key = generate(self.root, self.contract)["run_id"]
        db = self.root / "store.db"
        revision, request, first = self._granted(db, key)
        rt = TicketRuntime(db, self.root)
        rt.execute(first, *request, "delivered")
        outstanding = rt.permit(revision, *request)
        rt.close()
        old = sqlite3.connect(db)
        old.execute("DROP TABLE claim_checks")
        old.execute("PRAGMA user_version=2")
        old.close()
        rt = TicketRuntime(db, self.root)
        self.addCleanup(rt.close)
        self.assertEqual(first, rt.execute(first, *request, "delivered")["permit"])
        with self.assertRaises(Denied):
            rt.permit(revision, *request)
        self.assertEqual(revision, rt.register(self.contract, key))
        with self.assertRaises(Denied):
            rt.execute(outstanding, *request, "pending")
        fresh = rt.permit(revision, *request)
        self.assertEqual(fresh, rt.execute(fresh, *request, "pending")["permit"])

    @unittest.skipUnless(shutil.which("ssh-keygen") and shutil.which("git"), "OpenSSH and Git required")
    @patch.dict(os.environ, {"GITHUB_ACTIONS": "false"})
    def test_restart_and_later_signed_revision(self):
        self.profiles()
        with tempfile.TemporaryDirectory() as directory:
            key = Path(directory) / "fixture"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "fixture", "-f", str(key)],
                           check=True)
            trusted = key.with_name("allowed")
            trusted.write_text("trust-evaluator " + key.with_suffix(".pub").read_text())

            def git(*args):
                return subprocess.check_output(["git", "-c", "user.name=fixture", "-c",
                                                "user.email=fixture@example.invalid", "-c", "commit.gpgSign=false",
                                                *args], cwd=self.root, stderr=subprocess.PIPE).decode().strip()

            git("init", "-q")
            git("add", ".")
            git("commit", "-qm", "inputs")
            original = git("rev-parse", "HEAD")
            run_id = generate(self.root, self.contract)["run_id"]
            sign_run(self.root, self.contract, run_id, key, "1.4")
            db = self.root / "tickets.db"
            claim, request, permit = self._granted(db, run_id, allowed_signers=trusted)
            attestation = self.root / ".trust/runs" / run_id / "run.attestation.json"
            moved = attestation.rename(key.with_name("saved"))
            rt = TicketRuntime(db, self.root)
            with self.assertRaises(Denied):
                rt.permit(claim, *request)
            with self.assertRaises(Denied):
                rt.register(self.contract, run_id)
            with self.assertRaises(Denied):
                rt.execute(permit, *request, "pending")
            rt.close()
            moved.rename(attestation)
            rt = TicketRuntime(db, self.root, allowed_signers=trusted)
            self.assertEqual(permit, rt.execute(permit, *request, "pending")["permit"])
            rt.close()
            git("add", "-f", ".trust/runs")
            git("commit", "-qm", "attach record")
            flags = ("--require-signature", str(trusted))
            verify = ("verify", self.contract, "--run-id", run_id, *flags)
            self.assertEqual(1, self.cli(*verify)[0])
            mode = ("--signature-mode", "verified-inputs")
            self.assertEqual(0, self.cli(*verify, *mode)[0])
            required = ("--require-run", "agent:local=" + run_id)
            result = self.check(0, *required, *flags, *mode)["required_runs"][0]
            self.assertTrue(result["signature_verified"])
            self.assertEqual("verified-inputs", result["verification_mode"])
            self.assertEqual(original, result["git_commit"])
            self.assertEqual("1.4", result["evaluator_version"])
            self.assertNotIn(str(trusted), self.report.read_text())
            self.assertFalse(self.check(0, *required)["required_runs"][0]["signature_verified"])
            self.file.write_text(self.file.read_text() + "\\n")
            self.assertEqual(1, self.cli(*verify, *mode)[0])

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import shutil
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

import test_cli
from helpers import ROOT
from trustlib import cli, framework
from trustlib.comparison import compare_runs
from trustlib.evidence import subject_fingerprint
from trustlib.runs import digest, generate, read_run, verify_run
from trustlib.runtime import Denied, TicketRuntime
from trustlib.schema import sha256_file


MANIFEST = "components/support-ticket-triage/trust.yaml"
PAIR = ("0d989a7b-da5b-45bb-afde-03b55627365a", "9a53c912-6583-4880-b6bb-a5ad3ba0d9fc")


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def copy_reference(self):
        for name in ("components", "case-studies", "evals", "schema", "policies", "examples", "tests", "docs", "trustlib"):
            shutil.copytree(ROOT / name, self.root / name, ignore=shutil.ignore_patterns("__pycache__"))

    def run_cli(self, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = cli.main(["--root", str(self.root), *args])
        return code, output.getvalue()

    def test_reports_share_decision_and_locate_the_exact_field(self):
        path = test_cli.CliAdoptionTests().write_active_component(self.root)
        output, sarif = self.root / "report.json", self.root / "report.sarif"
        args = ["check", "--json-out", str(output), "--sarif-out", str(sarif)]
        with mock.patch.object(framework, "_run_unittest", wraps=framework._run_unittest) as runner:
            self.assertEqual(0, self.run_cli(*args)[0])
            runner.assert_called_once()
        green = json.loads(output.read_text())
        component = green["components"][path.relative_to(self.root).as_posix()]
        self.assertEqual(set(component["required_tests"].values()), {"passed"})
        self.assertTrue(component["subject_fingerprint"])
        artifact = self.root / component["evidence"]
        saved = json.loads(artifact.read_text())
        saved["metrics"]["control_readiness"] = .8
        artifact.write_text(json.dumps(saved))
        code, text = self.run_cli(*args)
        self.assertEqual(1, code)
        self.assertIn("0.8", text)
        red = json.loads(output.read_text())
        finding, = red["findings"]
        self.assertEqual("TRUST.MetricMismatch", finding["rule_id"])
        self.assertEqual((1.0, .8), (finding["expected"], finding["actual"]))
        alert, = json.loads(sarif.read_text())["runs"][0]["results"]
        self.assertEqual(finding["rule_id"], alert["ruleId"])
        line = alert["locations"][0]["physicalLocation"]["region"]["startLine"]
        self.assertIn('"observed"', path.read_text().splitlines()[line-1])
        before = path.read_bytes()
        self.assertEqual(2, self.run_cli("check", "--json-out", str(path))[0])
        self.assertEqual(before, path.read_bytes())

    def test_portable_reports_do_not_copy_runner_output(self):
        test_cli.CliAdoptionTests().write_active_component(self.root)
        output, sarif = self.root / "report.json", self.root / "report.sarif"
        args = ["check", "--json-out", str(output), "--sarif-out", str(sarif)]
        self.assertEqual(0, self.run_cli(*args)[0])
        self.assertEqual(".", json.loads(output.read_text())["root"])
        self.assertNotIn("originalUriBaseIds", sarif.read_text())
        error = f"evaluation command failed (1): {self.root}/example.py private-runner-text"
        with mock.patch.object(framework, "_run_unittest", return_value=({}, [error])):
            self.assertEqual(1, self.run_cli(*args)[0])
        for file in output, sarif:
            self.assertNotIn(str(self.root), file.read_text())
            self.assertNotIn("private-runner-text", file.read_text())
            self.assertNotIn("file://", file.read_text())
            self.assertIn(".trust/components/agent/trust.yaml", file.read_text())

    def test_check_requires_matching_passing_run_and_current_protocol(self):
        path = test_cli.CliAdoptionTests().write_active_component(self.root)
        manifest = json.loads(path.read_text())
        profile = {"producer": "evaluate.py", "protocol": "protocol.json",
                   "configuration": {"model": "fixture"}}
        manifest["evaluation"]["generation"] = {
            "default": "first", "profiles": {"first": profile, "other": profile}}
        path.write_text(json.dumps(manifest))
        (self.root / "evaluate.py").write_text(
            'print(\'{"values":{"metrics.control_readiness":1.0}}\')')
        protocol = self.root / "protocol.json"
        protocol.write_text('{"prompt":"original"}')
        run = generate(self.root, path.relative_to(self.root).as_posix())
        self.assertEqual("passed", run["status"], run.get("error"))
        report, sarif = self.root / "report.json", self.root / "check.sarif"
        args = ["check", "--json-out", str(report), "--sarif-out", str(sarif)]
        require = ["--require-run", "agent:first=" + run["run_id"]]
        self.assertEqual(0, self.run_cli(*args, *require)[0])
        self.assertEqual("passed", json.loads(report.read_text())["required_runs"][0]["decision"])
        for other in ("agent:other", "unknown:first"):
            code, text = self.run_cli(*args, *require, "--require-run", other + "=" + run["run_id"])
            self.assertEqual(1, code, text)
            self.assertNotIn("TRUST check passed", text)
        protocol.write_text('{"prompt":"changed"}')
        self.assertEqual(0, self.run_cli(*args)[0])
        code, text = self.run_cli(*args, *require)
        self.assertEqual(1, code, text)
        self.assertIn("Changed inputs: protocol.json", text)
        red = json.loads(report.read_text())
        self.assertEqual("failed", red["decision"])
        self.assertEqual("failed", next(iter(red["components"].values()))["decision"])
        self.assertEqual("TRUST.RequiredRun", red["findings"][0]["rule_id"])
        self.assertIn("TRUST.RequiredRun", sarif.read_text())
        protocol.write_text('{"prompt":"original"}')
        file = self.root / ".trust/runs" / run["run_id"] / "run.json"
        for status, detail in (("incomplete", "incomplete"), ("passed", "digest"), ("failed", "evaluation failed")):
            with self.subTest(status=status):
                data = dict(run, status=status, sha256="invalid")
                if status == "failed":
                    data.update(failures=["runner failed"], runner_errors=["runner failed"])
                    del data["sha256"]
                    data["sha256"] = digest(data)
                file.write_text(json.dumps(data))
                code, text = self.run_cli(*args, *require)
                self.assertEqual(1, code, text)
                self.assertIn(detail, text)
        file.unlink()
        code, text = self.run_cli(*args, *require)
        self.assertEqual(1, code, text)
        self.assertIn("run not found", text)
        self.assertNotIn(str(self.root), report.read_text())

    def test_sarif_required_run_identity_is_stable_per_profile(self):
        test_cli.CliAdoptionTests().write_active_component(self.root)
        report, sarif = self.root / "decision.json", self.root / "report.sarif"

        def fingerprints(profiles, run_id):
            args = ["check", "--json-out", str(report), "--sarif-out", str(sarif)]
            for profile in profiles:
                args.extend(["--require-run", f"agent:{profile}={run_id}"])
            code, text = self.run_cli(*args)
            self.assertEqual(1, code, text)
            findings = json.loads(report.read_text())["findings"]
            alerts = json.loads(sarif.read_text())["runs"][0]["results"]
            self.assertEqual(list(profiles), [item["subject"] for item in findings])
            self.assertEqual(len(profiles), len(alerts))
            self.assertTrue(all(item["ruleId"] == "TRUST.RequiredRun" for item in alerts))
            return {name: alert["partialFingerprints"]["trustFinding/v1"]
                    for name, alert in zip(profiles, alerts)}

        first = fingerprints(("sol", "astra"), PAIR[0])
        self.assertNotEqual(first["sol"], first["astra"])
        self.assertEqual(first, fingerprints(("astra", "sol"), PAIR[1]))

    @unittest.skipUnless(importlib.util.find_spec("pytest"), "install the pytest extra")
    def test_pytest_collection_and_phase_outcomes_on_an_external_project(self):
        path = test_cli.CliAdoptionTests().write_active_component(self.root)
        suite_file = self.root / "tests/test_agent.py"
        suite_file.write_text("""import pytest
from src.agent import run

@pytest.mark.parametrize("case", ["valid", "other"])
def test_route(case):
    assert run() == 'bounded'

@pytest.fixture
def cleanup():
    yield
    pytest.fail("cleanup failed")

def test_cleanup(cleanup): pass

@pytest.mark.skip(reason="optional")
def test_optional(): pass

@pytest.mark.xfail
def test_expected(): assert False

@pytest.mark.xfail
def test_unexpected(): pass

import unittest
class Subcases(unittest.TestCase):
    def test_children(self):
        with self.subTest("first"): self.assertTrue(True)
        with self.subTest("second"): self.assertTrue(True)
""")
        args = ["python3", "-m", "pytest", "tests/test_agent.py"]
        ids, errors = framework._run_adapter(tuple(args + ["--collect-only", "-q"]), self.root, collect=True)
        self.assertFalse(errors, errors)
        self.assertIn("tests/test_agent.py::test_route[valid]", ids)
        outcomes, errors = framework._run_adapter(tuple(args), self.root)
        self.assertTrue(errors)
        self.assertEqual("passed", outcomes["tests/test_agent.py::Subcases::test_children"])
        for name, expected in (("test_cleanup", "failed"), ("test_optional", "skipped"),
                               ("test_expected", "xfail"), ("test_unexpected", "xpass")):
            self.assertEqual(expected, outcomes["tests/test_agent.py::" + name])
        code, text = self.run_cli("add", "src/agent.py", "--name", "my-agent", "--runner", "pytest")
        self.assertEqual(0, code, text)
        draft = json.loads((self.root / ".trust/components/my-agent/trust.yaml").read_text())
        self.assertEqual(ids, draft["evaluation"]["suite"]["test_ids"])

        manifest = json.loads(path.read_text())
        suite = manifest["evaluation"]["suite"]
        test_id = "tests/test_agent.py::test_route[valid]"
        suite.update(command=args[:3] + [test_id], test_ids=[test_id], sha256=sha256_file(suite_file))
        metric = manifest["evaluation"]["blocking_metrics"]["control_readiness"]
        metric["test_ids"] = [test_id]
        evidence_path = self.root / suite["evidence"]
        artifact = json.loads(evidence_path.read_text())
        artifact.update(command=suite["command"], test_ids=[test_id], result_tests={metric["result_key"]: [test_id]},
                        subject_fingerprints={"agent": subject_fingerprint(manifest, self.root)})
        artifact["suite"]["sha256"] = suite["sha256"]
        path.write_text(json.dumps(manifest))
        evidence_path.write_text(json.dumps(artifact))
        _, commands, errors = framework.run_verify([path.relative_to(self.root).as_posix()], root=self.root)
        self.assertEqual(1, commands, errors)
        self.assertEqual([], errors)

    def test_runs_concurrent_failure_interruption_drift_and_integrity(self):
        self.copy_reference()
        with ThreadPoolExecutor(max_workers=2) as pool:
            runs = list(pool.map(lambda _: generate(self.root, MANIFEST), range(2)))
        self.assertEqual({r["status"] for r in runs}, {"passed"})
        self.assertNotEqual(runs[0]["run_id"], runs[1]["run_id"])
        proc = self.root / "evals/triage-evaluation.py"
        original = proc.read_bytes()
        proc.write_text('import json\nprint(json.dumps({"values":{"metrics.candidate.accuracy":0.82}}))')
        failed = generate(self.root, MANIFEST)
        self.assertEqual("failed", verify_run(self.root, MANIFEST, failed["run_id"])["status"])
        with self.assertRaisesRegex(ValueError, "stale"):
            verify_run(self.root, MANIFEST, runs[0]["run_id"])
        proc.write_text('raise RuntimeError("simulated evaluation interruption")')
        incomplete = generate(self.root, MANIFEST)
        self.assertEqual("incomplete", incomplete["status"])
        with self.assertRaisesRegex(ValueError, "incomplete"):
            read_run(self.root, incomplete["run_id"])
        proc.write_bytes(original)
        entry = self.root / ".trust/runs" / runs[0]["run_id"] / "run.json"
        data = json.loads(entry.read_text())
        data["evidence"]["values"]["metrics.candidate.accuracy"] = 9
        entry.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "digest"):
            verify_run(self.root, MANIFEST, runs[0]["run_id"])
        self.assertEqual("passed", verify_run(self.root, MANIFEST, runs[1]["run_id"])["status"])

    def test_paired_comparison_replays_archives_and_rejects_protocol_changes(self):
        self.copy_reference()
        compared = compare_runs(self.root, *PAIR)
        self.assertEqual([16, 16], [r["correct"] for r in compared["runs"]])
        self.assertEqual([], compared["disagreements"])
        self.assertIsNone(compared["runs"][0]["usd_per_correct_task"])
        ordinary = generate(self.root, MANIFEST)
        with self.assertRaisesRegex(ValueError, "incomparable"):
            compare_runs(self.root, ordinary["run_id"], PAIR[0])

    def test_runtime_revocation_scope_policy_expiry_and_lost_reply(self):
        self.copy_reference()
        db = self.root / "state.sqlite3"
        rt = TicketRuntime(db, self.root)
        self.addCleanup(rt.close)
        rt.add_ticket("a", "ticket-7", "intake")
        scope = ("alice", "a", "ticket-7", "billing")
        rt.grant("alice", "a", "billing", MANIFEST, "sol")
        c1 = rt.register(MANIFEST, PAIR[0])
        p1 = rt.permit(c1, *scope)
        rt.revoke(c1, "withdrawn evidence")
        with self.assertRaisesRegex(Denied, "revoked"):
            rt.execute(p1, *scope, "first")
        self.assertEqual("intake", rt.db.execute("SELECT queue FROM tickets").fetchone()[0])
        self.assertEqual(c1, rt.register(MANIFEST, PAIR[0]))
        # An independently verified revision still needs a matching operator grant.
        c2 = rt.register(MANIFEST, PAIR[1])
        with self.assertRaisesRegex(Denied, "grant"):
            rt.permit(c2, *scope)
        rt.grant("alice", "a", "billing", MANIFEST, "astra")
        permit = rt.permit(c2, *scope)
        rt.withdraw("alice", "a", "billing")
        rt.grant("alice", "a", "billing", MANIFEST, "astra")
        with self.assertRaisesRegex(Denied, "superseded"):
            rt.execute(permit, *scope, "old-grant")
        permit = rt.permit(c2, *scope)
        for other in (("bob","a","ticket-7","billing"), ("alice","b","ticket-7","billing"), ("alice","a","ticket-8","billing")):
            with self.assertRaisesRegex(Denied, "scope"):
                rt.execute(permit, *other, "changed")
        with mock.patch("trustlib.runtime.time.time", return_value=4102444800):
            with self.assertRaisesRegex(Denied, "expired"):
                rt.execute(permit, *scope, "expired")
        rt.execute(permit, *scope, "one")
        with self.assertRaisesRegex(Denied, "consumed"):
            rt.execute(permit, *scope, "two")
        other = TicketRuntime(db, self.root)
        self.addCleanup(other.close)
        self.assertEqual(rt.receipt("alice","a","one"), other.execute(permit, *scope, "one"))
        self.assertEqual(1, other.db.execute("SELECT COUNT(*) FROM operations").fetchone()[0])
        self.assertIsNone(other.receipt("bob","a","one"))
        self.assertGreater(other.db.execute("SELECT COUNT(*) FROM events WHERE event='action_denied'").fetchone()[0], 0)

    def test_simultaneous_runtime_retry_commits_a_single_effect(self):
        self.copy_reference()
        db = self.root / "concurrent.sqlite3"
        rt = TicketRuntime(db, self.root)
        self.addCleanup(rt.close)
        rt.add_ticket("a", "T1", "intake")
        rt.grant("alice", "a", "billing", MANIFEST, "sol")
        claim = rt.register(MANIFEST, PAIR[0])
        scope = ("alice", "a", "T1", "billing")
        permit = rt.permit(claim, *scope)
        self.assertEqual("absent", rt.reconcile("alice", "a", "op")["state"])

        def execute(_):
            controller = TicketRuntime(db, self.root)
            try:
                return controller.execute(permit, *scope, "op")
            finally:
                controller.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            a, b = list(pool.map(execute, range(2)))
        self.assertEqual(a, b)
        self.assertEqual({"state": "confirmed", "receipt": a}, rt.reconcile("alice", "a", "op"))
        self.assertEqual(1, rt.db.execute("SELECT COUNT(*) FROM events WHERE event='ticket_routed'").fetchone()[0])
        import sqlite3
        with mock.patch.object(rt, "receipt", side_effect=sqlite3.OperationalError("busy")):
            self.assertEqual("outcome_unknown", rt.reconcile("alice", "a", "op")["state"])

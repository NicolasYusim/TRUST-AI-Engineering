"""Regression checks for the 0.2.4 policy, evidence and reporting changes."""

from __future__ import annotations

import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import test_cli
from helpers import ROOT
from trustlib import framework
from trustlib.evidence import subject_fingerprint
from trustlib.policy import POLICY_PATH, load_policy, validate_policy
from trustlib.runs import digest, generate, read_run
from trustlib.schema import sha256_file, strict_json


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


class ExternalProject(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.external = test_cli.CliAdoptionTests()
        self.file = self.external.write_active_component(self.root)
        self.manifest = read(self.file)
        self.contract = self.file.relative_to(self.root).as_posix()
        self.suite = self.manifest["evaluation"]["suite"]
        self.artifact = self.root / self.suite["evidence"]
        self.policy = self.root / ".trust" / POLICY_PATH
        self.report = self.root / "report.json"
        self.sarif = self.root / "report.sarif"

    def cli(self, *args):
        return self.external.run_cli(self.root, *args)

    def check(self, expected=1, *args):
        code, output = self.cli("check", "--json-out", str(self.report), "--sarif-out", str(self.sarif), *args)
        self.assertEqual(expected, code, output)
        result = read(self.report)
        self.assertEqual("failed" if expected else "passed", result["decision"])
        run = read(self.sarif)["runs"][0]
        self.assertEqual(result["check_id"], run["automationDetails"]["guid"])
        self.assertEqual(len(result["findings"]), len(run["results"]))
        return result

    def exception(self):
        today = dt.date.today()
        key = "EXC-2026-001"
        self.manifest["operations"]["runbook"] = {
            "status": "exception", "rationale": "Temporary operational exemption.",
            "evidence": [], "exception_id": key,
        }
        self.manifest["exceptions"] = [key]
        path = self.root / ".trust/exceptions" / (key + ".yaml")
        write(path, dict(
            schema_version="1.0", id=key, component="agent", control="operations.runbook",
            owner="agent-team", approver="risk-team", created=str(today),
            expires=str(today + dt.timedelta(days=10)), risk="Limited operations coverage.",
            reason="Runbook under review.", compensating_control="Local test traffic only.",
            review_plan="Review at next deployment.", evidence=["docs/runbooks/agent.md"],
        ))
        write(self.file, self.manifest)
        return path


class IntegrityTests(ExternalProject):
    def test_one_exception_has_one_control(self):
        self.exception()
        self.assertEqual(["EXC-2026-001"], self.check(0)["components"][self.contract]["exceptions"])
        self.manifest["security"]["threat_model"] = self.manifest["operations"]["runbook"]
        write(self.file, self.manifest)
        for op in ("lint", "verify", "check"):
            code, text = self.cli(op)
            self.assertEqual(1, code)
            self.assertIn("already applies", text)

    def test_normalized_exception_approver(self):
        path = self.exception()
        write(path, dict(read(path), approver="  AGENT-Team  "))
        self.assertIn("independent", self.check()["findings"][0]["message"])

    def mutate_during_check(self, change):
        run = framework._run_unittest

        def changing(*args):
            outcome = run(*args)
            change()
            return outcome

        with mock.patch.object(framework, "_run_unittest", changing):
            return self.check()["findings"]

    def test_manifest_changes_during_suite(self):
        problems = self.mutate_during_check(lambda: write(self.file, dict(self.manifest, lifecycle="draft")))
        self.assertEqual("TRUST.EvidenceChanged", problems[0]["rule_id"])
        self.assertEqual(self.contract, problems[0]["actual"])

    def test_policy_configuration_and_schema_changes(self):
        files = [self.policy, self.root / ".trust/config.json", self.root / ".trust/schema/trust.schema.json",
                 self.root / ".trust/schema/exception.schema.json"]
        for path in files:
            with self.subTest(file=path.name):
                original = path.read_bytes()
                findings = self.mutate_during_check(lambda: path.write_bytes(original + b" "))
                self.assertEqual("TRUST.EvidenceChanged", findings[0]["rule_id"])
                path.write_bytes(original)

    def test_exception_and_compensation_evidence_changes(self):
        path = self.exception()
        for target in (path, self.root / "docs/runbooks/agent.md"):
            with self.subTest(file=target.name):
                findings = self.mutate_during_check(lambda: target.write_bytes(target.read_bytes() + b" "))
                self.assertEqual(target.relative_to(self.root).as_posix(), findings[0]["actual"])

    def test_inventory_changes_during_suite(self):
        def add_component():
            new = self.file.parent.parent / "new"
            new.mkdir()
            write(new / "trust.yaml", {})
        self.assertIn("TRUST.InventoryChanged", {i["rule_id"] for i in self.mutate_during_check(add_component)})

    def test_standard_policy_migration_is_idempotent(self):
        expected = self.policy.read_bytes()
        self.policy.write_bytes((ROOT / POLICY_PATH).read_bytes())
        self.check(0)
        code, out = self.cli("init")
        self.assertEqual(0, code, out)
        self.assertIn("2.1", out)
        self.assertEqual(expected, self.policy.read_bytes())
        self.assertEqual(0, self.cli("init")[0])
        self.assertEqual(expected, self.policy.read_bytes())

    def test_custom_policy_is_preserved(self):
        policy = read(self.policy)
        policy["tiers"]["low"]["maximum_exception_days"] = 20
        write(self.policy, policy)
        self.assertEqual(1, self.cli("init")[0])
        self.assertEqual(policy, read(self.policy))
        self.check(0)

    def test_all_sixteen_risk_and_authority_pairs(self):
        policy = load_policy(ROOT / POLICY_PATH, ROOT)
        self.assertEqual(read(self.policy), policy)
        for rank, level in enumerate(("low", "medium", "high", "critical")):
            for mode, minimum in (("advisory", 0), ("read_only", 0), ("reversible_write", 2),
                                  ("irreversible_action", 3)):
                with self.subTest(level=level, mode=mode):
                    manifest = read(ROOT / "components/support-ticket-router/trust.yaml")
                    manifest["risk"]["consequence_tier"] = level
                    if mode in ("advisory", "read_only"):
                        name = "faq-answerer" if mode == "read_only" else "code-generator"
                        manifest["authority"] = read(ROOT / "components" / name / "trust.yaml")["authority"]
                    manifest["authority"]["mode"] = mode
                    if level == "critical":
                        manifest["authority"]["independent_approval"].update(
                            status="enforced", identity_source="qualified_reviewer",
                            independent_from_owner=True, evidence=["tests/test_examples.py"])
                        manifest["evaluation"]["slices"].append(dict(
                            manifest["evaluation"]["slices"][0], name="Different group", population="New population",
                            result_key="slices.second"))
                    errors = framework._risk_and_authority_errors(manifest, policy)
                    self.assertEqual(rank >= minimum, not errors, errors)
                    if level == "critical":
                        manifest["authority"]["independent_approval"]["status"] = "not_applicable"
                        self.assertTrue(framework._risk_and_authority_errors(manifest, policy))

    def test_contradictory_policy_rejected_before_execution(self):
        policy = read(self.policy)
        policy["authority_controls"]["advisory"]["required_statuses"]["authority.independent_approval"] = "not_applicable"
        with self.assertRaisesRegex(ValueError, "conflicting"):
            validate_policy(policy, framework.ALL_CONTROL_PATHS)

    def test_malformed_policy_replaces_green_reports(self):
        last = self.check(0)
        for bad in ({}, [], dict(read(self.policy), schema_version="99.0")):
            write(self.policy, bad)
            report = self.check()
            self.assertNotEqual(last["check_id"], report["check_id"])
            self.assertEqual("TRUST.Configuration", report["findings"][0]["rule_id"])
            last = report

    def test_missing_common_rules_block_check(self):
        policy = read(self.policy)
        del policy["common_required_controls"]
        write(self.policy, policy)
        self.assertEqual(0, self.check()["commands_run"])

    def test_config_and_schema_errors_produce_reports(self):
        for name, bad in (("config.json", {"schema_version": "99.0"}), ("schema/trust.schema.json", []),
                          ("schema/exception.schema.json", {})):
            with self.subTest(name=name):
                target = self.root / ".trust" / name
                original = target.read_bytes()
                write(target, bad)
                self.assertTrue(self.check()["findings"])
                target.write_bytes(original)

    def test_missing_configuration_replaces_existing_decision(self):
        previous = self.check(0)
        (self.root / ".trust/config.json").unlink()
        self.assertNotEqual(previous["check_id"], self.check()["check_id"])

    def test_placeholders_only_allowed_in_drafts(self):
        for field, value in (("owner", "unassigned-owner"), ("owner", "        "),
                             ("reviewed_by", "Unassigned-Reviewer")):
            manifest = read(self.file)
            target = manifest if field == "owner" else manifest["risk"]
            target[field] = value
            write(self.file, manifest)
            self.assertIn(field, self.check()["findings"][0]["message"])
            write(self.file, self.manifest)

    def test_future_date_in_both_records(self):
        saved = read(self.artifact)
        future = str(dt.date.today() + dt.timedelta(days=1))
        self.suite["evaluated_at"] = saved["evaluated_at"] = future
        write(self.file, self.manifest)
        write(self.artifact, saved)
        self.assertIn("future", self.check()["findings"][0]["message"])

    def test_duplicate_keys_at_any_depth(self):
        for text in ('{"a": 1, "a": 2}', '{"ok": [{"k": 1, "k": 1}]}'):
            with self.assertRaisesRegex(ValueError, "duplicate"):
                strict_json(text)
        self.file.write_text('{"lifecycle":"draft",' + self.file.read_text()[1:])
        self.assertIn("duplicate", self.check()["findings"][0]["message"])

    def test_distinct_slices_require_new_measurements(self):
        evaluation = self.manifest["evaluation"]
        metric = dict(evaluation["blocking_metrics"]["control_readiness"])
        for key in ("basis", "rationale"):
            del metric[key]
        first = dict(metric, name="First subset", population="First cohort")
        for other in (dict(first, name="Different name", population="Second cohort"),
                      dict(first, name="Different name", population=" FIRST  cohort ", result_key="other")):
            evaluation["slices"] = [first, other]
            write(self.file, self.manifest)
            self.assertIn("distinct population", self.check()["findings"][0]["message"])

    def test_threshold_applies_to_actual_number(self):
        saved = read(self.artifact)
        saved["metrics"]["control_readiness"] = 0.9999999999995
        write(self.artifact, saved)
        result = self.check()
        self.assertEqual("TRUST.MetricThreshold", result["findings"][0]["rule_id"])
        self.assertEqual("failed", result["components"][self.contract]["metrics"]["control_readiness"]["decision"])

    def test_shared_result_key_preserves_each_metric(self):
        metrics = self.manifest["evaluation"]["blocking_metrics"]
        metrics["second"] = dict(metrics["control_readiness"], threshold=.6)
        write(self.file, self.manifest)
        result = self.check(0)["components"][self.contract]["metrics"]
        self.assertEqual({1, .6}, {m["threshold"] for m in result.values()})
        self.assertEqual({1}, {m["actual"] for m in result.values()})

    def test_slice_and_policy_in_json(self):
        report = self.root / "reference.json"
        code, text = self.external.run_cli(ROOT, "check", "--json-out", str(report))
        self.assertEqual(0, code, text)
        component = read(report)["components"]["components/support-ticket-router/trust.yaml"]
        self.assertEqual("2.1", component["policy_version"])
        self.assertEqual("passed", component["slices"][0]["decision"])
        self.assertEqual(1.0, component["slices"][0]["actual"])

    def test_distinct_sarif_fingerprints_for_missing_fields(self):
        for field in ("reviewed_by", "reviewed_at"):
            del self.manifest["risk"][field]
        write(self.file, self.manifest)
        self.check()
        results = read(self.sarif)["runs"][0]["results"]
        self.assertEqual(2, len({r["partialFingerprints"]["trustFinding/v1"] for r in results}))

    def test_private_runs_ignore_preserves_local_entries(self):
        path = self.root / ".trust/.gitignore"
        self.assertEqual("/runs/\n", path.read_text())
        path.write_text("mine/")
        for _ in range(2):
            self.assertEqual(0, self.cli("init")[0])
        self.assertEqual("mine/\n/runs/\n", path.read_text())

    def test_collect_inherited_unittest_methods(self):
        source = self.root / "tests/test_agent.py"
        source.write_text("""
import unittest
from src.agent import run
class Mixin:
    def test_inherited(self): self.assertEqual('bounded', run())
class TestReal(Mixin, unittest.TestCase):
    def test_direct(self): self.assertTrue(run())
""")
        code, text = self.cli("add", "src/agent.py", "--name", "other", "--collect-unittest")
        self.assertEqual(0, code, text)
        suite = read(self.file.parent.parent / "other/trust.yaml")["evaluation"]["suite"]
        outcomes, errors = framework._run_adapter(tuple(suite["command"]), self.root)
        self.assertFalse(errors)
        self.assertEqual(set(suite["test_ids"]), set(outcomes))
        self.assertEqual({"test_agent.TestReal.test_direct", "test_agent.TestReal.test_inherited"}, set(outcomes))

    def test_collection_error_writes_no_draft(self):
        (self.root / "tests/test_agent.py").write_text("import agent_missing_module")
        self.assertEqual(1, self.cli("add", "src/agent.py", "--name", "other", "--collect-unittest")[0])
        self.assertFalse((self.file.parent.parent / "other/trust.yaml").exists())

    def test_runner_output_is_opt_in(self):
        test = self.root / self.suite["path"]
        test.write_text(test.read_text().replace("self.assertEqual('bounded', run())", "self.fail('fixture detail')"))
        saved = read(self.artifact)
        self.suite["sha256"] = saved["suite"]["sha256"] = sha256_file(test)
        saved["subject_fingerprints"]["agent"] = subject_fingerprint(self.manifest, self.root)
        write(self.file, self.manifest)
        write(self.artifact, saved)
        for op in ("check", "verify", "coverage"):
            code, out = self.cli(op)
            self.assertEqual(1, code)
            self.assertNotIn("fixture detail", out)
            self.assertNotIn(str(self.root), out)
            self.assertIn("fixture detail", self.cli(op, "--verbose")[1])

    def evaluation(self, program):
        self.manifest["evaluation"]["generation"] = {"default": "local", "profiles": {"local": {
            "producer": "measure.py", "protocol": "protocol.json", "configuration": {}}}}
        write(self.file, self.manifest)
        write(self.root / "protocol.json", {})
        (self.root / "measure.py").write_text(program)
        return generate(self.root, self.contract)

    def test_producer_error_keeps_raw_details_out_of_record(self):
        record = self.evaluation('raise RuntimeError("fixture detail")')
        self.assertEqual("incomplete", record["status"])
        self.assertNotIn("fixture detail", str(record))
        self.assertNotIn(str(self.root), str(record))
        self.assertIn("fixture detail", self.cli("eval", "run", self.contract, "--verbose")[1])
        for file in self.root.glob(".trust/runs/*/run.json"):
            self.assertNotIn("fixture detail", file.read_text())

    def test_corrupt_run_with_consistent_digest_is_rejected(self):
        record = self.evaluation('print(\'{"values":{"metrics.control_readiness":1.0}}\')')
        self.assertEqual("passed", record["status"])
        file = self.root / ".trust/runs" / record["run_id"] / "run.json"
        for change in ({"schema_version": "99.0"}, {"finished_at": "2000-01-01T00:00:00+00:00"},
                       {"finished_at": None}, {"outcomes": {"test": "unsupported"}}, {"extra": 1}):
            data = dict(record, **change)
            data.pop("sha256")
            if not data["finished_at"]:
                del data["finished_at"]
            data["sha256"] = digest(data)
            write(file, data)
            with self.assertRaises(ValueError):
                read_run(self.root, record["run_id"])
            self.check(1, "--require-run", "agent:local=" + record["run_id"])

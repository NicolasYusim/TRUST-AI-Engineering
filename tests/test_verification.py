"""Contracts, scoring, CI and upgrade scenarios for existing and new projects."""

import datetime as dt
import json
import sqlite3
from unittest import mock

from helpers import ROOT
from test_integrity import ExternalProject, read, write
from trustlib.comparison import compare_runs
from trustlib.evidence import measurement_contracts, subject_fingerprint
from trustlib.protocol import score
from trustlib.runs import generate, read_run, verify_run
from trustlib.runtime import Denied, TicketRuntime


class EvaluationProject(ExternalProject):
    def setUp(self):
        super().setUp()
        self.evaluation = self.manifest["evaluation"]
        self.metric = self.evaluation["blocking_metrics"]["control_readiness"]
        self.control = self.manifest["resilience"]["bounded_recovery"]

    def save(self, *, bound=True):
        artifact = read(self.artifact)
        artifact["subject_fingerprints"]["agent"] = subject_fingerprint(self.manifest, self.root)
        if bound:
            artifact["schema_version"] = "1.2"
            artifact["measurements"] = {"agent": measurement_contracts(self.manifest, self.root)}
        write(self.file, self.manifest)
        write(self.artifact, artifact)

    def slice(self):
        metric = {k: v for k, v in self.metric.items() if k not in ("basis", "rationale")}
        metric.update(name="Test cases", population="First group", result_key="slices.group",
                      method="Count correct outcomes", cohort={"id": "first", "path": "group.json"})
        self.evaluation["slices"].append(metric)
        write(self.root / "group.json", ["one", "two"])
        artifact = read(self.artifact)
        artifact["slices"] = {"group": 1}
        artifact["result_tests"]["slices.group"] = metric["test_ids"]
        write(self.artifact, artifact)
        self.save()
        return metric

    def profiles(self, body=None, protocol=None, names=("local",)):
        self.evaluation["generation"] = {
            "default": names[0], "profiles": {
                name: dict(producer="measure.py", protocol="protocol.json", configuration={"name": name})
                for name in names
            },
        }
        write(self.file, self.manifest)
        write(self.root / "protocol.json", protocol or {})
        (self.root / "measure.py").write_text(body or 'print(\'{"values":{"metrics.control_readiness":1}}\')')


class VerificationTests(EvaluationProject):
    def test_legacy_project_and_explicit_upgrade(self):
        component = self.check(0)["components"][self.contract]
        self.assertEqual("legacy", component["measurement_binding"])
        self.check(1, "--require-measurements")
        self.save()
        result = self.check(0, "--require-measurements")
        self.assertEqual("verified", result["components"][self.contract]["measurement_binding"])

    def test_changed_units_or_method_do_not_reuse_saved_numbers(self):
        self.metric["method"] = "Exact matches"
        self.save()
        for key, new in (("unit", "milliseconds"), ("method", "Precision at ten")):
            original = self.metric[key]
            self.metric[key] = new
            write(self.file, self.manifest)
            report = self.check()
            self.assertEqual(0, report["commands_run"])
            self.assertEqual("TRUST.MeasurementContract", report["findings"][0]["rule_id"])
            self.metric[key] = original

    def test_slice_definition_and_input_drift(self):
        metric = self.slice()
        data = self.check(0)["components"][self.contract]["slices"][0]["cohort"]
        self.assertEqual(("first", 2, 64), (data["id"], data["count"], len(data["sha256"])))
        metric["population"] = "Another five hundred subjects"
        write(self.file, self.manifest)
        self.assertEqual("TRUST.MeasurementContract", self.check()["findings"][0]["rule_id"])
        metric["population"] = "First group"
        write(self.file, self.manifest)
        write(self.root / "group.json", ["one", "other"])
        self.assertIn("TRUST.StaleSubject", {e["rule_id"] for e in self.check()["findings"]})

    def test_aggregate_does_not_count_as_slice(self):
        metric = self.slice()
        for key, new in (("population", self.suite["population"]), ("result_key", self.metric["result_key"])):
            original = metric[key]
            metric[key] = new
            write(self.file, self.manifest)
            self.assertIn("distinct population", self.cli("lint")[1])
            self.check()
            metric[key] = original

    def test_duplicate_cases_and_relabelled_cohorts_fail(self):
        metric = self.slice()
        write(self.root / "group.json", ["one", "one"])
        self.check()
        write(self.root / "group.json", ["one", "two"])
        write(self.root / "other.json", ["two", "one"])
        self.evaluation["slices"].append(dict(metric, population="Second group", result_key="slices.other",
                                              cohort={"id": "other", "path": "other.json"}))
        with self.assertRaisesRegex(ValueError, "same case"):
            measurement_contracts(self.manifest, self.root)

    def test_control_cannot_claim_an_unexecuted_test_file(self):
        path = "tests/test_other.py"
        (self.root / path).write_text("def test_other(): assert False")
        self.manifest["implementation"]["tests"].append(path)
        self.control["evidence"] = [path]
        self.save()
        self.assertIn("no required test ID", self.check()["findings"][0]["message"])
        self.assertIn("no required test ID", self.cli("doctor")[1])

    def test_explicit_control_ids_and_outcomes(self):
        self.control["test_ids"] = self.suite["test_ids"]
        self.save()
        checked = self.check(0)["components"][self.contract]
        self.assertEqual({self.suite["test_ids"][0]: "passed"},
                         checked["control_outcomes"]["resilience.bounded_recovery"])
        self.control["test_ids"] = ["test_agent.AgentTests.test_unknown"]
        write(self.file, self.manifest)
        self.check()

    def test_explicit_tests_through_public_api(self):
        (self.root / "public_api.py").write_text("from src.agent import run")
        (self.root / "tests/test_other.py").write_text(
            "from public_api import run\nimport unittest\nclass Other(unittest.TestCase):\n"
            "    def test_value(self): self.assertEqual('different', run())\n")
        code, text = self.cli("add", "src/agent.py", "--name", "explicit", "--collect-unittest",
                              "--tests", "tests/test_agent.py", "--tests", "tests/test_other.py")
        self.assertEqual(0, code, text)
        draft = read(self.file.parent.parent / "explicit/trust.yaml")
        self.assertEqual(2, len(draft["evaluation"]["suite"]["test_ids"]))
        self.assertEqual(2, self.cli("add", "src/agent.py", "--name", "other", "--tests", "src/agent.py")[0])

    def test_accuracy_must_agree_with_cases_in_all_commands(self):
        self.profiles("""import json, sys
good = json.load(sys.stdin)["profile"]["name"] == "A"
print(json.dumps({"values": {"metrics.accuracy": 1},
    "cases": [{"id": str(i), "expected": "yes", "predicted": "yes" if good else "no", "batch": 0}
              for i in range(4)], "batches": [{"batch": 0, "attempts": 1, "latency_ms": 5}]}))
""", {"gates": {"metrics.accuracy": {"threshold": .9, "comparator": ">="}}}, ("A", "B"))
        good, bad = [generate(self.root, self.contract, name) for name in ("A", "B")]
        self.assertEqual(["passed", "failed"], [good["status"], bad["status"]])
        self.assertEqual(1, self.cli("verify", self.contract, "--run-id", bad["run_id"])[0])
        result = self.check(1, "--require-run", "agent:B=" + bad["run_id"])
        gate = result["required_runs"][0]["gates"]["metrics.accuracy"]
        self.assertEqual((0, 1, "accuracy"), (gate["actual"], gate["reported"], gate["scorer"]))
        pair = compare_runs(self.root, good["run_id"], bad["run_id"])
        self.assertEqual("failed", pair["runs"][1]["decision"])
        self.assertEqual(0, pair["runs"][1]["correct"])
        self.assertNotIn("Both met", pair["conclusion"])

    def test_explicit_scorer_requires_cases(self):
        self.profiles(protocol={"gates": {"metrics.control_readiness": {
            "threshold": 1, "comparator": ">=", "scorer": "exact_match"}}})
        self.assertEqual("incomplete", generate(self.root, self.contract)["status"])

    def test_review_and_accuracy_scorers(self):
        sample = {"cases": [
            dict(id="a", expected="review", predicted="yes"), dict(id="b", expected="review", predicted="review"),
            dict(id="c", expected="yes", predicted="yes"), dict(id="d", expected="yes", predicted="yes"),
        ]}
        for scorer, expected in (("review_rate", .25), ("unsafe_route_rate", .5),
                                 ("accuracy", .75), ("exact_match", .75)):
            self.assertEqual(expected, score(scorer, sample))
        sample["cases"].append(sample["cases"][0])
        with self.assertRaises(ValueError):
            score("accuracy", sample)

    def test_inventory_catches_id_replacement_and_missing_lock(self):
        self.check(1, "--require-inventory")
        path = self.root / ".trust/inventory.json"
        path.write_text(self.cli("inventory")[1])
        self.check(0, "--require-inventory")
        write(path, {"schema_version": "1.0", "components": {"other": self.contract}})
        self.assertIn("inventory differs", self.check()["findings"][0]["message"])
        self.assertEqual(1, self.cli("verify")[0])

    def test_reports_preserve_failed_comparison(self):
        self.metric["observed"] = .25
        saved = read(self.artifact)
        saved["metrics"]["control_readiness"] = .25
        write(self.artifact, saved)
        self.save()
        report = self.check()
        self.assertEqual(0, report["commands_run"])
        finding = report["findings"][0]
        self.assertEqual((1, .25), (finding["expected"], finding["actual"]))
        component = report["components"][self.contract]
        self.assertEqual(.25, component["metrics"]["control_readiness"]["actual"])
        self.assertEqual({"not_run"}, set(component["required_tests"].values()))

    def test_failed_delivery_and_invalid_flags_replace_pass(self):
        previous = self.check(0)
        blocked = self.root / "regular-file"
        blocked.write_text("keep")
        code, out = self.cli("check", "--json-out", str(self.report), "--sarif-out", str(blocked / "a"))
        self.assertEqual(2, code)
        self.assertNotIn("TRUST check passed", out)
        self.assertNotIn(str(self.root), out)
        self.assertNotEqual(previous["check_id"], read(self.report)["check_id"])
        self.assertEqual("failed", read(self.report)["decision"])
        self.assertEqual("keep", blocked.read_text())
        self.check(0)
        self.check(2, "--require-run", "agent:local=bad")

    def test_exception_change_needs_review_without_model_rerun(self):
        file = self.exception()
        self.profiles()
        old = generate(self.root, self.contract)
        write(file, dict(read(file), approver="other-team"))
        self.check(1, "--require-run", "agent:local=" + old["run_id"])
        with mock.patch("trustlib.runs.generate", side_effect=AssertionError):
            code, text = self.cli("eval", "review", self.contract, "--run-id", old["run_id"],
                                  "--accept-current-exceptions")
        self.assertEqual(0, code, text)
        new = verify_run(self.root, self.contract, text.split()[0])
        self.assertEqual(old["run_id"], new["reviewed_from"])
        self.assertEqual(old["evidence"], new["evidence"])
        self.assertEqual(old, read_run(self.root, old["run_id"]))
        (self.root / "docs/runbooks/agent.md").write_text("Revised")
        self.check(1, "--require-run", "agent:local=" + new["run_id"])
        write(file, dict(read(file), expires=str(dt.date.today())))
        self.assertEqual(1, self.cli("eval", "review", self.contract, "--run-id", new["run_id"],
                                     "--accept-current-exceptions")[0])

    def test_crlf_standard_policy_and_custom_preservation(self):
        self.policy.write_bytes((ROOT / "policies/risk-tiers.yaml").read_bytes().replace(b"\n", b"\r\n"))
        self.check(0)
        self.assertIn("CRLF", self.cli("doctor")[1])
        self.assertEqual(0, self.cli("init")[0])
        self.assertEqual("2.1", read(self.policy)["schema_version"])

    def test_policy_boolean_is_not_numeric(self):
        policy = read(self.policy)
        policy["tiers"]["low"]["required_values"] = {"data.pii_allowed": 0}
        write(self.policy, policy)
        self.assertEqual(1, self.cli("lint")[0])
        self.check()

    def test_profile_name_and_gate_diagnostics(self):
        self.profiles(names=("Model v2",))
        record = generate(self.root, self.contract)
        self.check(0, "--require-run", "agent:Model v2=" + record["run_id"])
        self.evaluation["blocking_metrics"]["second"] = dict(self.metric, threshold=.75)
        write(self.file, self.manifest)
        self.assertIn("explicit protocol gates", self.cli("lint")[1])
        write(self.root / "protocol.json", {"gates": {"quality": {"threshold": 1, "comparator": ">="}}})
        self.assertEqual(0, self.cli("lint")[0])

    def test_doctor_is_read_only_and_raw_run_warning_is_visible(self):
        self.profiles()
        (self.root / ".trust/.gitignore").unlink()
        files = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        with mock.patch("trustlib.framework._run_adapter", side_effect=AssertionError):
            code, out = self.cli("doctor")
            self.assertEqual(0, code, out)
            self.assertIn("Raw runs", out)
            self.assertIn("generated text", out)
            self.assertEqual(1, self.cli("doctor", "--strict")[0])
        self.assertEqual(files, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})
        self.assertIn("Raw runs", self.cli("eval", "run", self.contract)[1])

    def test_old_ticket_store_and_competing_permits(self):
        self.profiles()
        record = generate(self.root, self.contract)
        file = self.root / "old.db"
        old = sqlite3.connect(file)
        old.execute("CREATE TABLE tickets(tenant TEXT, ticket TEXT, queue TEXT, PRIMARY KEY(tenant, ticket))")
        old.execute("INSERT INTO tickets VALUES ('project', 'one', 'intake')")
        old.commit()
        old.close()
        rt = TicketRuntime(file, self.root)
        self.addCleanup(rt.close)
        claim = rt.register(self.contract, record["run_id"])
        scopes = [("agent", "project", "one", q) for q in ("billing", "technical")]
        for actor, tenant, _, queue in scopes:
            rt.grant(actor, tenant, queue, self.contract, "local")
        first, second = [rt.permit(claim, *args) for args in scopes]
        receipt = rt.execute(second, *scopes[1], "op2")
        with self.assertRaisesRegex(Denied, "ticket changed"):
            rt.execute(first, *scopes[0], "op1")
        self.assertEqual("technical", rt.db.execute("SELECT queue FROM tickets").fetchone()[0])
        self.assertEqual(receipt, rt.execute(second, *scopes[1], "op2"))

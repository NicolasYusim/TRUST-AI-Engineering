"""Backward compatibility and failure cases for 0.2.7."""

import contextlib
import io
import json
import sqlite3
from unittest import mock

from test_integrity import read, write
from test_verification import EvaluationProject
from trustlib.comparison import summarize
from trustlib.evidence import measurement_contracts
from trustlib.privacy import PUBLIC, redact, sensitive
from trustlib.reporting import portable_report
from trustlib.runs import generate, verify_run
from trustlib.runtime import Denied, TicketRuntime
from trustlib.schema import sha256_file


class Scoring(EvaluationProject):
    def setUp(self):
        super().setUp()
        self.rows = [dict(id=str(i), expected="a", predicted="b" if not i else "a", batch=0) for i in range(4)]
        self.gate = dict(scorer="exact_match", scope="cohort", cohort_id="first", comparator=">=", threshold=.75)
        self.protocol = dict(schema_version="1.1", dataset={"path": "data.json"}, labels=["a", "b"],
                             gates={"slices.group": self.gate})
        self.slice()
        write(self.root / "group.json", ["0", "1"])
        write(self.root / "data.json", self.rows)
        self.save()

    def produce(self, value=.75):
        observation = dict(values={key: value for key in self.protocol["gates"]}, cases=self.rows,
                           batches=[dict(batch=0, latency_ms=1, attempts=1)])
        self.profiles(f"print({json.dumps(observation)!r})", self.protocol)
        return generate(self.root, self.contract)

    def test_slice_typo_and_invalid_scope_rejected_before_production(self):
        for key, changes in (("slices.groups", {}), ("slices.group ", {}), (" slices.group", {}),
                             ("slices.group", {"scope": "dataset"}), ("slices.group", {"cohort_id": "missing"})):
            with self.subTest(key=key, changes=changes):
                self.protocol["gates"] = {key: dict(self.gate, **changes)}
                with self.assertRaises(ValueError):
                    self.produce()
                self.assertEqual(1, self.cli("lint")[0])
                self.assertEqual(1, self.cli("eval", "preflight", self.contract)[0])
        self.protocol["gates"] = {"slices.groups": dict(comparator=">=", scorer="accuracy", threshold=.75)}
        for version in ("1.1", "1.0"):
            self.protocol["schema_version"] = version
            with self.assertRaises(ValueError):
                self.produce()
        self.assertFalse((self.root / ".trust/runs").exists())

    def test_scope_count_and_provenance_survive_verification(self):
        self.protocol["gates"]["metrics.accuracy"] = dict(comparator=">=", threshold=.75,
                                                          scope="dataset", scorer="accuracy")
        record = self.produce()
        self.assertEqual("failed", record["status"])
        gates = summarize(verify_run(self.root, self.contract, record["run_id"]), self.root)["gates"]
        self.assertEqual(.5, gates["slices.group"]["actual"])
        self.assertEqual(2, gates["slices.group"]["case_count"])
        self.assertEqual("first", gates["slices.group"]["cohort_id"])
        self.assertEqual(4, gates["metrics.accuracy"]["case_count"])
        self.assertEqual("dataset_verified", gates["metrics.accuracy"]["provenance"])

    def test_independent_and_dataset_flags(self):
        self.protocol["gates"] = {"metrics.accuracy": dict(comparator=">=", threshold=.75,
                                                           scope="dataset", scorer="producer")}
        record = self.produce(1)
        selected = ["--require-run", "agent:local=" + record["run_id"]]
        gate = self.check(0, "--require-dataset", *selected)["required_runs"][0]["gates"]["metrics.accuracy"]
        self.assertEqual("producer_reported", gate["provenance"])
        self.assertEqual(.75, gate["row_score"])
        self.assertIn("disagrees", gate["warning"])
        self.assertIn("producer-reported", self.cli("lint", "--strict")[1])
        self.check(1, "--require-independent-scoring", *selected)
        self.protocol = {"gates": {"metrics.accuracy": dict(comparator=">=", threshold=.75, scorer="accuracy")}}
        selected[-1] = "agent:local=" + self.produce()["run_id"]
        gate = self.check(0, "--require-independent-scoring", *selected)["required_runs"][0]["gates"]["metrics.accuracy"]
        self.assertEqual("rows_recomputed", gate["provenance"])
        self.check(1, "--require-dataset", *selected)
        for flag in ("--require-dataset", "--require-independent-scoring"):
            self.check(2, flag)

    def test_producer_warning_leaves_machine_readable_stdout_intact(self):
        from trustlib.cli import main
        protocol = {"gates": {"metrics.accuracy": dict(comparator=">=", threshold=1)}}
        self.profiles('print(\'{"values":{"metrics.accuracy":1}}\')', protocol)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(0, main(["--root", str(self.root), "eval", "run", self.contract]))
        run_id, status = out.getvalue().split()
        self.assertEqual("passed", status)
        self.assertIn("Producer-reported", err.getvalue())
        self.assertEqual(status, verify_run(self.root, self.contract, run_id)["status"])

    def test_custom_review_class_matches_comparison(self):
        self.protocol.update(review_label="a", gates={"metrics.review_rate": dict(
            scope="dataset", scorer="review_rate", threshold=.75, comparator=">=")})
        record = self.produce()
        self.assertEqual("passed", record["status"])
        summary = summarize(record, self.root)
        self.assertEqual((.75, .25, 4), (summary["review_rate"], summary["unsafe_route_rate"], summary["review_required"]))
        self.protocol["review_label"] = "unlisted"
        with self.assertRaisesRegex(ValueError, "vocabulary"):
            self.produce()

    def test_saved_population_must_contain_slice(self):
        self.suite["path"] = "evals/cases.json"
        path = self.root / self.suite["path"]
        path.parent.mkdir(exist_ok=True)
        write(path, {"cases": self.rows})
        self.suite["sha256"] = sha256_file(path)
        measurement_contracts(self.manifest, self.root)
        for ids in (["0", "other"], ["0", "1", "2", "3"]):
            write(self.root / "group.json", ids)
            with self.assertRaisesRegex(ValueError, "proper subset"):
                measurement_contracts(self.manifest, self.root)

    def test_known_units_have_bounds(self):
        for unit, value in (("ratio", 1.3), ("percent", -1), ("percent", 101)):
            self.metric.update(unit=unit, observed=value)
            write(self.file, self.manifest)
            self.assertIn("outside", self.cli("lint")[1])
            self.assertEqual(0, self.check()["commands_run"])
        self.metric.update(unit="milliseconds", observed=101)
        write(self.file, self.manifest)
        self.assertEqual(0, self.cli("lint")[0])


class Diagnostics(EvaluationProject):
    def test_public_report_filters_private_subtrees_without_dropping_metrics(self):
        configuration = {"token": 424242, "api_key": ["hidden"], "cookie": {"value": "hidden"}}
        report = portable_report({"configuration": configuration, "metrics": {"token": {"observed": 1}}}, self.root)
        self.assertEqual(dict.fromkeys(configuration, "redacted"), report["configuration"])
        self.assertEqual({"observed": 1}, report["metrics"]["token"])
        token = PUBLIC.set(True)
        try:
            text = "test.py::test_name[fictional[unknown]]"
            self.assertNotIn("fictional", redact(text))
            self.assertNotIn("unknown", redact(text))
            self.assertNotIn("custom_value", str(portable_report({"configuration": {"label": "custom_value"}}, self.root)))
        finally:
            PUBLIC.reset(token)
        self.assertEqual(text, redact(text))

    def test_privacy_inspects_reference_data_exceptions_and_published_records(self):
        contact = "synthetic.person@" + "example.invalid"
        private = self.exception()
        write(private, dict(read(private), owner=contact))
        self.profiles(protocol={"inputs": ["extra.jsonl"]})
        (self.root / "extra.jsonl").write_text(json.dumps({"note": contact}) + "\n")
        public = self.root / "case-studies/runs/example.json"
        public.parent.mkdir(parents=True)
        write(public, {"note": contact})
        code, text = self.cli("doctor", "--privacy")
        self.assertEqual(1, code)
        self.assertNotIn(contact, text)
        for path in (private.name, public.name, "extra.jsonl"):
            self.assertIn(path, text)

    def test_recognized_values_and_public_identifiers(self):
        for value in ("+1-" + "202-555-0142", "https://" + "fixture.internal/item",
                      "https://example.invalid/file?sig=" + "fixture"):
            self.assertTrue(sensitive(value))
            self.assertNotIn(value, redact("test.py::test_case[" + value + "]"))
        for value in ("2026-12-13", "a" * 64, "gh-49143013350-1", "12345678-1234-1234-1234-123456789012"):
            self.assertFalse(sensitive(value))

    def test_old_success_replaced_on_early_failure(self):
        original = self.file.read_bytes()
        for options in (["--unknown"], ["--require-run"], ["--sarif-out", str(self.report)],
                        ["--sarif-out", str(self.file)], ["--invocation-id", "invalid/id"]):
            before = self.check(0)
            code, _ = self.cli("check", "--json-out", str(self.report), *options)
            self.assertEqual(2, code)
            after = read(self.report)
            self.assertNotEqual(before["check_id"], after["check_id"])
            self.assertEqual("failed", after["decision"])
            self.assertEqual(0, after["commands_run"])
            self.assertEqual(original, self.file.read_bytes())
        report = self.check(2, "--unknown", "--invocation-id", "ci-7")
        self.assertEqual("ci-7", report["invocation_id"])
        self.assertEqual("ci-7", read(self.sarif)["runs"][0]["automationDetails"]["id"])

    def test_required_executable_policy_and_reviewed_sidecar(self):
        policy = read(self.policy)
        mode = policy["authority_controls"][self.manifest["authority"]["mode"]]
        mode["required_executable_controls"] = ["resilience.bounded_recovery"]
        write(self.policy, policy)
        self.assertIn("explicit test IDs", self.cli("lint")[1])
        self.control["evidence"] = self.manifest["implementation"]["code"]
        self.save()
        self.check()
        write(self.file.with_name("control-tests.json"), {"resilience.bounded_recovery": self.suite["test_ids"]})
        self.check(0)
        self.profiles()
        self.assertEqual("passed", generate(self.root, self.contract)["status"])
        mode["required_executable_controls"] = ["unknown"]
        write(self.policy, policy)
        self.assertEqual(1, self.cli("lint")[0])

    def test_doctor_flags_unbound_prompt_only(self):
        self.control["evidence"].extend(["prompt.txt", "guide.md"])
        for name in ("prompt.txt", "guide.md"):
            (self.root / name).write_text("fixture")
        self.save()
        out = self.cli("doctor")[1]
        self.assertIn("prompt.txt is outside", out)
        self.assertNotIn("guide.md is outside", out)
        self.manifest["implementation"]["dependencies"] = ["prompt.txt"]
        self.save()
        self.assertNotIn("prompt.txt is outside", self.cli("doctor")[1])

    def test_transitive_helpers_packages_and_cycles(self):
        package = self.root / "pkg"
        package.mkdir()
        (package / "__init__.py").write_text("from . import first")
        (package / "first.py").write_text("from .second import VALUE")
        (package / "second.py").write_text("import pkg\nVALUE = 1")
        inputs = ["pkg/__init__.py", "pkg/first.py"]
        self.profiles("import pkg", {"inputs": inputs})
        with mock.patch("trustlib.runs.subprocess.run", side_effect=AssertionError):
            for operation in ("preflight", "run"):
                code, out = self.cli("eval", operation, self.contract)
                self.assertEqual(1, code)
                self.assertIn("pkg/first.py -> pkg/second.py", out)
        self.assertIn("pkg/second.py", self.cli("doctor")[1])
        inputs.append("pkg/second.py")
        write(self.root / "protocol.json", {"inputs": inputs})
        self.assertEqual(0, self.cli("eval", "preflight", self.contract, "--check-imports", "--collect")[0])

    def test_probe_does_not_execute_producer(self):
        self.profiles("import unavailable_fixture_package\nraise RuntimeError()")
        self.assertEqual(0, self.cli("eval", "preflight", self.contract)[0])
        code, message = self.cli("eval", "preflight", self.contract, "--check-imports")
        self.assertEqual(1, code)
        self.assertIn("producer interpreter", message)
        self.assertFalse((self.root / ".trust/runs").exists())


class StoreUpgrade(EvaluationProject):
    def setUp(self):
        super().setUp()
        self.profiles()
        self.run_id = generate(self.root, self.contract)["run_id"]
        self.db = self.root / "tickets.db"
        self.scope = ("actor", "tenant", "ticket", "dest")

    def open(self):
        controller = TicketRuntime(self.db, self.root)
        self.addCleanup(controller.close)
        return controller

    def test_grants_and_revocations_share_verified_identity(self):
        rt = self.open()
        rt.add_ticket("tenant", "ticket", "start")
        rt.grant("actor", "tenant", "dest", "./" + self.contract, "local")
        claim = rt.register(self.contract, self.run_id)
        self.assertEqual(claim, rt.register("./" + self.contract, self.run_id))
        rt.permit(claim, *self.scope)
        rt.db.execute("INSERT INTO claims SELECT 'old', './'||manifest, profile, run_id, digest, subject, 'retired' "
                      "FROM claims WHERE id=?", (claim,))
        with self.assertRaisesRegex(Denied, "revoked"):
            rt.permit(claim, *self.scope)

    def test_zero_default_upgrade_direct_or_through_store_v1(self):
        for version in (0, 1):
            self.db = self.root / f"old-{version}.db"
            old = sqlite3.connect(self.db)
            from trustlib.runtime import SCHEMA
            old.executescript(SCHEMA)
            old.execute("ALTER TABLE tickets ADD COLUMN revision INTEGER NOT NULL DEFAULT 0")
            old.execute("ALTER TABLE permits ADD COLUMN ticket_revision INTEGER NOT NULL DEFAULT 0")
            old.execute(f"PRAGMA user_version={version}")
            old.execute("INSERT INTO tickets VALUES('tenant','ticket','dest',0)")
            old.execute("INSERT INTO claims VALUES('claim','fixture','local','run','digest','subject',NULL)")
            for key, consumed, revision in (("stale", 0, 0), ("done", 1, 0), ("later", 0, 1)):
                old.execute("INSERT INTO permits VALUES(?, 'claim','actor','tenant','ticket','dest','g',0,?,?)",
                            (key, consumed, revision))
            old.execute("INSERT INTO operations VALUES('actor','tenant','op','done','ticket','dest')")
            old.commit()
            old.close()
            for _ in range(2):
                rt = self.open()
                self.assertEqual(["later"], [r[0] for r in rt.db.execute("SELECT id FROM permits WHERE consumed=0")])
                self.assertEqual(1, rt.db.execute("SELECT count(*) FROM events WHERE event='permit_invalidated'").fetchone()[0])
                self.assertEqual("done", rt.execute("done", *self.scope, "op")["permit"])

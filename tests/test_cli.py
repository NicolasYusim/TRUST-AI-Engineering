from __future__ import annotations

import contextlib
import copy
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from trustlib import cli, framework
from trustlib.evidence import subject_fingerprint
from trustlib.schema import sha256_file, validate_schema


class CliAdoptionTests(unittest.TestCase):
    def run_cli(self, root: Path, *arguments: str) -> tuple[int, str]:
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            result = cli.main(["--root", str(root), *arguments])
        return result, output.getvalue()

    def initialize(self, root: Path) -> None:
        result, output = self.run_cli(root, "init")
        self.assertEqual(0, result, output)

    def test_demo_uses_real_gates_and_leaves_the_project_untouched(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "model.json").write_text("keep this file")
            with mock.patch.dict(os.environ, {"TRUST_EVAL_RESULT": "unrelated.json"}):
                code, output = self.run_cli(root, "demo")
            self.assertEqual(0, code, output)
            self.assertEqual(3, output.count("Accuracy 4/4   Unit tests 2/2"))
            self.assertEqual(["PASS", "FAIL", "PASS"],
                             [line.split()[-1] for line in output.splitlines() if "Evidence" in line])
            self.assertIn("Changed inputs: model.json", output)
            self.assertEqual(["model.json"], [p.name for p in root.iterdir()])
            self.assertEqual("keep this file", (root / "model.json").read_text())
            with mock.patch("trustlib.demo._run_adapter", return_value=({}, ["runner failed"])):
                code, output = self.run_cli(root, "demo")
            self.assertEqual(1, code)
            self.assertIn("Demo failed", output)

    def test_init_creates_self_contained_project_specs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            result, output = self.run_cli(root, "init")

            self.assertEqual(0, result, output)
            self.assertIn("Initialized T.R.U.S.T.", output)
            self.assertTrue((root / ".trust/config.json").is_file())
            self.assertTrue((root / ".trust/schema/trust.schema.json").is_file())
            self.assertTrue((root / ".trust/schema/exception.schema.json").is_file())
            self.assertTrue((root / ".trust/policies/risk-tiers.yaml").is_file())

            second_result, second_output = self.run_cli(root, "init")
            self.assertEqual(0, second_result, second_output)
            self.assertIn("already initialized", second_output)

    def test_add_creates_schema_valid_draft_without_false_enforcement(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "src/agent"
            source.mkdir(parents=True)
            (source / "graph.py").write_text("def run():\n    return 'ok'\n")
            self.initialize(root)

            result, output = self.run_cli(root, "add", "src/agent")

            self.assertEqual(0, result, output)
            self.assertIn("Added component draft: agent", output)
            manifest_path = root / ".trust/components/agent/trust.yaml"
            manifest = json.loads(manifest_path.read_text())
            schema = json.loads(
                (root / ".trust/schema/trust.schema.json").read_text()
            )
            self.assertEqual([], validate_schema(manifest, schema, schema))
            self.assertEqual("draft", manifest["lifecycle"])
            self.assertEqual(
                ["src/agent/graph.py"],
                manifest["implementation"]["code"],
            )
            statuses = json.dumps(manifest)
            self.assertIn('"status": "unsupported"', statuses)
            self.assertNotIn('"status": "enforced"', statuses)

            check_result, check_output = self.run_cli(root, "check")
            self.assertEqual(1, check_result, check_output)
            self.assertIn("✓ 1 AI component found", check_output)
            self.assertIn("✗ agent: manifest is still a draft", check_output)
            self.assertIn("controls need evidence decisions", check_output)
            self.assertIn("test evidence is missing", check_output)
            self.assertIn("evaluation result is missing", check_output)
            self.assertTrue(check_output.rstrip().endswith("TRUST check failed"))

            lint_result, lint_output = self.run_cli(root, "lint")
            self.assertEqual(1, lint_result, lint_output)
            self.assertIn("draft manifest cannot pass", lint_output)

    def test_draft_guide_and_explicit_dependency_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.initialize(root)
            (root / "classifier.py").write_text("def predict(): return 0")
            (root / "model.json").write_text("{}")
            for invalid in ("missing", "../model.json", str(root / "model.json"), ".trust"):
                code, _ = self.run_cli(root, "add", "classifier.py", "--dependency", invalid)
                self.assertEqual(2, code)
            code, output = self.run_cli(root, "add", "classifier.py", "--dependency", "model.json")
            self.assertEqual(0, code, output)
            path = root / ".trust/components/classifier/trust.yaml"
            original = path.read_bytes()
            manifest = json.loads(original)
            self.assertEqual(["model.json"], manifest["implementation"]["dependencies"])
            self.assertEqual("draft", manifest["lifecycle"])
            code, output = self.run_cli(root, "check")
            self.assertEqual(1, code)
            self.assertIn("trust check --details", output)
            self.assertIn("Set owner", output)
            self.assertIn("evaluation.blocking_metrics", output)
            self.assertNotIn("tool_event_logging", output)
            code, details = self.run_cli(root, "check", "--details")
            self.assertEqual(1, code)
            self.assertIn("tool_event_logging", details)
            self.assertEqual(original, path.read_bytes())

    def test_add_does_not_overwrite_an_existing_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "src/agent"
            source.mkdir(parents=True)
            (source / "agent.py").write_text("def run():\n    return True\n")
            self.initialize(root)
            first_result, first_output = self.run_cli(root, "add", "src/agent")
            self.assertEqual(0, first_result, first_output)
            manifest_path = root / ".trust/components/agent/trust.yaml"
            original = manifest_path.read_text()

            second_result, second_output = self.run_cli(root, "add", "src/agent")

            self.assertEqual(1, second_result, second_output)
            self.assertIn("Component already exists", second_output)
            self.assertEqual(original, manifest_path.read_text())

    def test_add_links_matching_tests_and_hashes_the_suite(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "src/agent"
            source.mkdir(parents=True)
            (source / "graph.py").write_text("def run():\n    return True\n")
            test = root / "tests/test_graph.py"
            test.parent.mkdir(parents=True)
            test.write_text(
                "import unittest\nfrom src.agent.graph import run\n\n"
                "class GraphTests(unittest.TestCase):\n"
                "    def test_graph_contract(self):\n"
                "        self.assertTrue(run())\n"
            )
            self.initialize(root)

            result, output = self.run_cli(root, "add", "src/agent")

            self.assertEqual(0, result, output)
            self.assertIn("Tests: 1 matching file found", output)
            manifest = json.loads(
                (root / ".trust/components/agent/trust.yaml").read_text()
            )
            self.assertEqual(
                ["tests/test_graph.py"],
                manifest["implementation"]["tests"],
            )
            self.assertEqual(
                sha256_file(test),
                manifest["evaluation"]["suite"]["sha256"],
            )
            self.assertEqual(
                ["test_graph.GraphTests.test_graph_contract"],
                manifest["evaluation"]["suite"]["test_ids"],
            )

    def test_unittest_draft_runs_both_matches_and_excludes_unrelated_failures(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            self.initialize(root)
            (root / "classifier.py").write_text("def predict(): return True\n")
            tests = root / "tests"
            tests.mkdir()
            source = (
                "import unittest\nfrom classifier import predict\n"
                "class Labels(unittest.TestCase):\n"
                "    def test_result(self): self.assertTrue(predict())\n"
            )
            (tests / "test_a.py").write_text(source)
            second = tests / "test_b.py"
            second.write_text(source.replace("assertTrue", "assertFalse"))
            (tests / "test_unrelated.py").write_text("raise RuntimeError('outside the component')\n")
            code, output = self.run_cli(root, "add", "classifier.py")
            self.assertEqual(0, code, output)
            manifest = json.loads((root / ".trust/components/classifier/trust.yaml").read_text())
            suite = manifest["evaluation"]["suite"]
            expected = ["tests.test_a.Labels.test_result", "tests.test_b.Labels.test_result"]
            self.assertEqual(expected, suite["test_ids"])
            self.assertEqual(["tests/test_a.py", "tests/test_b.py"], manifest["implementation"]["tests"])
            self.assertEqual("draft", manifest["lifecycle"])
            original = subject_fingerprint(manifest, root)
            result = subprocess.run(suite["command"], cwd=root, capture_output=True, text=True)
            self.assertNotEqual(0, result.returncode)
            # Python 3.10 prints the method separately from the module and class.
            self.assertIn("tests.test_b.Labels", result.stderr)
            outcomes, errors = framework._run_unittest(tuple(suite["command"]), root)
            self.assertEqual(dict(zip(expected, ["passed", "failed"])), outcomes)
            self.assertTrue(errors)
            second.write_text(source)
            self.assertNotEqual(original, subject_fingerprint(manifest, root))
            outcomes, errors = framework._run_unittest(tuple(suite["command"]), root)
            self.assertEqual([], errors)
            self.assertEqual(dict.fromkeys(expected, "passed"), outcomes)

    def test_unittest_targets_preserve_nested_modules_and_duplicate_basenames(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            self.initialize(root)
            (root / "classifier.py").write_text("def predict(): return True\n")
            ids = []
            for group in ("local", "remote"):
                folder = root / "tests" / group
                folder.mkdir(parents=True)
                (folder / "labels_test.py").write_text(
                    "import unittest\nfrom classifier import predict\n"
                    "class Label(unittest.TestCase):\n"
                    "    def test_label(self): self.assertTrue(predict())\n"
                )
                ids.append(f"tests.{group}.labels_test.Label.test_label")
                code, output = self.run_cli(root, "add", "classifier.py", "--name", group)
                self.assertEqual(0, code, output)
                manifest = json.loads((root / f".trust/components/{group}/trust.yaml").read_text())
                suite = manifest["evaluation"]["suite"]
                self.assertEqual(ids, suite["test_ids"])
                outcomes, errors = framework._run_unittest(tuple(suite["command"]), root)
                self.assertEqual([], errors)
                self.assertEqual(dict.fromkeys(ids, "passed"), outcomes)

    def test_check_reports_a_malformed_manifest_without_crashing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.initialize(root)
            manifest_path = root / ".trust/components/agent/trust.yaml"
            manifest_path.parent.mkdir(parents=True)
            manifest_path.write_text(
                json.dumps(
                    {
                        "schema_version": "2.0",
                        "component": "agent",
                        "implementation": [],
                    }
                )
            )

            result, output = self.run_cli(root, "check")

            self.assertEqual(1, result, output)
            self.assertIn("✓ 1 AI component found", output)
            self.assertIn("✗ agent:", output)
            self.assertTrue(output.rstrip().endswith("TRUST check failed"))

    def write_active_component(self, root: Path) -> Path:
        self.initialize(root)
        source = root / "src/agent.py"
        source.parent.mkdir(parents=True)
        source.write_text("def run():\n    return 'bounded'\n")
        test = root / "tests/test_agent.py"
        test.parent.mkdir(parents=True)
        test.write_text(
            "import unittest\n"
            "from src.agent import run\n\n"
            "class AgentTests(unittest.TestCase):\n"
            "    def test_agent_contract(self):\n"
            "        self.assertEqual('bounded', run())\n"
        )
        (root / "docs/threat-models").mkdir(parents=True)
        (root / "docs/threat-models/agent.md").write_text(
            "# Agent threat model\n\nThe advisory component has no tools.\n"
        )
        (root / "docs/runbooks").mkdir(parents=True)
        (root / "docs/runbooks/agent.md").write_text(
            "# Agent runbook\n\nDisable the advisory component on failure.\n"
        )

        suite_hash = sha256_file(test)
        test_ids = ["test_agent.AgentTests.test_agent_contract"]
        manifest = cli._draft_manifest(
            "agent",
            "agent-platform",
            ["src/agent.py"],
            ["tests/test_agent.py"],
            ["python3", "-m", "unittest", "discover", "-s", "tests", "-p", "test_agent.py", "-v"],
            suite_hash,
            test_ids,
        )
        manifest["lifecycle"] = "active"
        manifest["risk"]["reviewed_by"] = "review-team"
        code_evidence = ["src/agent.py", "tests/test_agent.py"]
        result_evidence = ["case-studies/results/agent.json"]
        manifest["traceability"]["prompt_versioning"] = {
            "status": "enforced",
            "rationale": (
                "The callable contract is versioned with the component source."
            ),
            "evidence": code_evidence,
        }
        manifest["traceability"]["input_provenance"] = {
            "status": "enforced",
            "rationale": (
                "The advisory input is an explicit versioned function argument."
            ),
            "evidence": code_evidence,
        }
        manifest["resilience"]["bounded_recovery"] = {
            "status": "enforced",
            "rationale": (
                "The deterministic advisory path has no retry or fallback loop."
            ),
            "evidence": code_evidence,
        }
        manifest["resilience"]["service_objective"] = {
            "status": "enforced",
            "rationale": (
                "The committed result measures the declared advisory contract."
            ),
            "evidence": result_evidence,
        }
        manifest["utility"]["expected_benefit"] = {
            "status": "enforced",
            "rationale": "The committed result verifies the bounded advisory response.",
            "evidence": result_evidence,
        }
        manifest["utility"]["resource_bounds"] = {
            "status": "enforced",
            "rationale": "The implementation performs one deterministic bounded call.",
            "evidence": code_evidence,
        }
        manifest["evaluation"]["uncertainty_control"] = {
            "status": "enforced",
            "rationale": (
                "The test verifies the complete deterministic response contract."
            ),
            "evidence": ["tests/test_agent.py"],
        }
        manifest["security"]["threat_model"] = {
            "status": "enforced",
            "rationale": (
                "The component-specific threat model covers its advisory boundary."
            ),
            "evidence": ["docs/threat-models/agent.md"],
        }
        manifest["operations"]["runbook"] = {
            "status": "enforced",
            "rationale": "The component runbook defines the explicit failure response.",
            "evidence": ["docs/runbooks/agent.md"],
        }
        for section, field, rationale in (
            (
                "traceability",
                "source_provenance",
                "The deterministic response uses no external sources.",
            ),
            (
                "traceability",
                "tool_event_logging",
                "The advisory component has no callable tools.",
            ),
            (
                "evaluation",
                "slice_analysis",
                "The deterministic unit fixture has no population slices.",
            ),
            (
                "evaluation",
                "oversight",
                "Low-consequence deterministic output needs no review gate.",
            ),
            (
                "security",
                "secrets",
                "The component has no provider or service credentials.",
            ),
            (
                "security",
                "sandbox",
                "The component has no tools, network access, or side effects.",
            ),
            (
                "security",
                "audit",
                "The deterministic advisory result causes no external effect.",
            ),
            (
                "operations",
                "alerts",
                "The offline component has no deployed alert destination.",
            ),
        ):
            manifest[section][field] = cli._not_applicable(rationale)
        manifest["traceability"]["source_provenance_method"] = "not_applicable"
        manifest["evaluation"]["blocking_metrics"] = {
            "control_readiness": {
                "comparator": ">=",
                "threshold": 1.0,
                "observed": 1.0,
                "unit": "ratio",
                "basis": "measured",
                "rationale": "The complete committed advisory contract must pass.",
                "evidence": "case-studies/results/agent.json",
                "result_key": "metrics.control_readiness",
                "test_ids": test_ids,
            }
        }
        manifest_path = root / ".trust/components/agent/trust.yaml"
        manifest_path.parent.mkdir(parents=True)
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")

        result_path = root / "case-studies/results/agent.json"
        result_path.write_text(
            json.dumps(
                {
                    "schema_version": "1.1",
                    "subject_fingerprints": {"agent": subject_fingerprint(manifest, root)},
                    "evaluated_at": manifest["evaluation"]["suite"]["evaluated_at"],
                    "population": manifest["evaluation"]["suite"]["population"],
                    "command": manifest["evaluation"]["suite"]["command"],
                    "test_ids": test_ids,
                    "result_tests": {
                        "metrics.control_readiness": test_ids,
                    },
                    "suite": {
                        "path": "tests/test_agent.py",
                        "sha256": suite_hash,
                    },
                    "metrics": {"control_readiness": 1.0},
                },
                indent=2,
            )
            + "\n"
        )
        return manifest_path

    def test_check_runs_from_an_external_project_root(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.write_active_component(root)

            result, output = self.run_cli(root, "check")

            self.assertEqual(0, result, output)
            self.assertIn("✓ 1 AI component found", output)
            self.assertIn("✓ 9 verified controls", output)
            self.assertIn("✓ 1 evaluation suite passed", output)
            self.assertTrue(output.rstrip().endswith("TRUST check passed"))

    def test_check_explains_a_stale_suite_hash(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest_path = self.write_active_component(root)
            manifest = json.loads(manifest_path.read_text())
            manifest["evaluation"]["suite"]["sha256"] = "0" * 64
            manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")

            result, output = self.run_cli(root, "check")

            self.assertEqual(1, result, output)
            self.assertIn(
                "✗ agent: evaluation suite hash is stale; update the hash "
                "and result artifact",
                output,
            )
            self.assertTrue(output.rstrip().endswith("TRUST check failed"))


    def test_required_unittest_outcomes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = self.write_active_component(root)
            manifest = json.loads(path.read_text())
            suite = manifest["evaluation"]["suite"]
            test = root / suite["path"]
            original = test.read_text()
            artifact_path = root / suite["evidence"]
            artifact = json.loads(artifact_path.read_text())
            variations = [
                ("@unittest.skip('optional platform')", "", "skipped"),
                ("@unittest.expectedFailure", "self.fail()", "expectedFailure"),
                ("", "with self.subTest(): self.skipTest('unavailable')", "skipped"),
                ("", "", "passed"),
            ]
            for decorator, body, status in variations:
                with self.subTest(status=status, body=body):
                    source = original.replace("    def test_agent_contract", f"    {decorator}\n    def test_agent_contract")
                    if body:
                        source = source.replace("self.assertEqual('bounded', run())", body)
                    source += ("\nclass AnotherClass(unittest.TestCase):\n"
                               "    def test_agent_contract(self): pass\n"
                               "    @unittest.skip('optional')\n"
                               "    def test_optional(self): pass\n")
                    test.write_text(source)
                    suite["sha256"] = sha256_file(test)
                    artifact["suite"]["sha256"] = suite["sha256"]
                    artifact["subject_fingerprints"]["agent"] = subject_fingerprint(manifest, root)
                    path.write_text(json.dumps(manifest))
                    artifact_path.write_text(json.dumps(artifact))
                    code, output = self.run_cli(root, "check")
                    if status == "passed":
                        self.assertEqual(0, code, output)
                    else:
                        self.assertEqual(1, code, output)
                        self.assertIn(f"test_agent.AgentTests.test_agent_contract: {status}", output)

    def test_shared_evidence_checked_after_last_command(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = self.write_active_component(root)
            first = json.loads(path.read_text())
            second = copy.deepcopy(first)
            second["component"] = "second"
            second_path = path.parents[1] / "second/trust.yaml"
            second_path.parent.mkdir()
            second_path.write_text(json.dumps(second))
            file = root / first["evaluation"]["suite"]["evidence"]
            artifact = json.loads(file.read_text())
            artifact["subject_fingerprints"]["second"] = subject_fingerprint(second, root)
            original = json.dumps(artifact)
            required = first["evaluation"]["suite"]["test_ids"][0]

            for mutation in ("changed", "removed"):
                with self.subTest(mutation=mutation):
                    file.write_text(original)

                    def run_suite(*_):
                        if mutation == "changed":
                            file.write_text(original + "\n")
                        else:
                            file.unlink()
                        return {required: "passed"}, []

                    with mock.patch.object(framework, "_run_unittest", side_effect=run_suite) as run:
                        result, output = self.run_cli(root, "check")
                    run.assert_called_once()
                    self.assertEqual(1, result, output)
                    for component in ("agent", "second"):
                        self.assertIn(f"{component}: case-studies/results/agent.json", output)
                    self.assertIn("changed during evaluation", output)

    def test_later_suite_cannot_invalidate_a_previous_components_result(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first_path = self.write_active_component(root)
            first_file = root / "case-studies/results/agent.json"
            second = json.loads(first_path.read_text().replace("results/agent.json", "results/second.json"))
            second["component"] = "second"
            suite = second["evaluation"]["suite"]
            suite["command"][-1] = "-q"
            second_path = first_path.parents[1] / "second/trust.yaml"
            second_path.parent.mkdir()
            second_path.write_text(json.dumps(second))
            result = json.loads(first_file.read_text())
            result["command"] = suite["command"]
            result["subject_fingerprints"] = {"second": subject_fingerprint(second, root)}
            (root / suite["evidence"]).write_text(json.dumps(result))

            def completed(command, _root):
                if command[-1] == "-q":
                    first_file.write_text(first_file.read_text() + "\n")
                return {suite["test_ids"][0]: "passed"}, []

            with mock.patch.object(framework, "_run_unittest", side_effect=completed) as run:
                code, output = self.run_cli(root, "check")
            self.assertEqual(2, run.call_count)
            self.assertEqual(1, code, output)
            self.assertIn("agent: case-studies/results/agent.json: saved input or evidence changed", output)
            self.assertNotIn("✗ second:", output)

    def test_measured_operational_setting_resolves_a_typed_observation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = self.write_active_component(root)
            manifest = json.loads(path.read_text())
            file = root / "case-studies/results/latency.json"
            setting = manifest["utility"]["latency_slo_ms"]
            setting.update(value=200, observed=160, basis="measured",
                           evidence="case-studies/results/latency.json", result_key="latency.p95",
                           method="95th percentile", population="Local sample requests",
                           evaluated_at=manifest["evaluation"]["suite"]["evaluated_at"])
            path.write_text(json.dumps(manifest))
            record = {key: setting[key] for key in ("method", "population", "unit", "evaluated_at")}
            artifact = {"latency": {"p95": dict(record, value=160)},
                        "subject_fingerprints": {"agent": subject_fingerprint(manifest, root)}}
            file.write_text(json.dumps(artifact))
            code, output = self.run_cli(root, "check")
            self.assertEqual(0, code, output)
            for field, value in (("value", 161), ("value", True), ("unit", "s"),
                                 ("method", "Median"), ("population", "Another sample"),
                                 ("evaluated_at", "2001-01-01")):
                with self.subTest(field=field, value=value):
                    artifact["latency"]["p95"] = dict(record, value=160)
                    artifact["latency"]["p95"][field] = value
                    file.write_text(json.dumps(artifact))
                    code, output = self.run_cli(root, "check")
                    self.assertEqual(1, code, output)
                    self.assertIn("latency_slo_ms", output)
            del artifact["latency"]["p95"]
            file.write_text(json.dumps(artifact))
            code, output = self.run_cli(root, "check")
            self.assertEqual(1, code, output)
            self.assertIn("cannot resolve observation", output)

    def test_fingerprint_portability_and_declared_dependencies(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "first"
            root.mkdir()
            path = self.write_active_component(root)
            manifest = json.loads(path.read_text())
            manifest["implementation"]["dependencies"] = ["prompt.txt", "model.json"]
            (root / "prompt.txt").write_text("Classify the input")
            (root / "model.json").write_text('{"version": "1"}')
            path.write_text(json.dumps(manifest))
            file = root / manifest["evaluation"]["suite"]["evidence"]
            artifact = json.loads(file.read_text())
            artifact["subject_fingerprints"]["agent"] = subject_fingerprint(manifest, root)
            file.write_text(json.dumps(artifact))
            other = Path(directory) / "other"
            shutil.copytree(root, other)
            (other / "README.md").write_text("Updated instructions")
            code, output = self.run_cli(other, "check")
            self.assertEqual(0, code, output)
            for relative in ("src/agent.py", "tests/test_agent.py", "model.json", "prompt.txt"):
                with self.subTest(relative=relative):
                    (other / relative).write_bytes((root / relative).read_bytes() + b"\n")
                    code, output = self.run_cli(other, "check")
                    self.assertEqual(1, code, output)
                    self.assertIn(f"Changed inputs: {relative}", output)
                    shutil.copyfile(root / relative, other / relative)

    def test_migration_of_legacy_manifest_and_custom_schema(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = self.write_active_component(root)
            manifest = json.loads(path.read_text())
            manifest["schema_version"] = "2.0"
            path.write_text(json.dumps(manifest))
            code, output = self.run_cli(root, "check")
            self.assertEqual(1, code, output)
            self.assertIn("migrate manifest 2.0 to 2.1", output)
            spec = root / ".trust/schema/trust.schema.json"
            custom = json.loads(spec.read_text())
            custom["description"] = "Our locally customized schema"
            spec.write_text(json.dumps(custom))
            code, output = self.run_cli(root, "init")
            self.assertEqual(1, code, output)
            self.assertEqual(custom, json.loads(spec.read_text()))

if __name__ == "__main__":
    unittest.main()

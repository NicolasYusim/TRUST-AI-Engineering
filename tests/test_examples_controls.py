"""Independent assertions for the control mappings in the reference manifests."""

import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

import test_examples as ref
from helpers import ROOT


class GraphControls(unittest.TestCase):
    def test_ordered_edges_and_sources(self):
        trace = ref.graph.answer_graph_query("fixture")["trace"]
        edges = [
            ("greenpower", "SUBSIDIARY_OF", "acme"),
            ("logistics", "SUBSIDIARY_OF", "acme"),
            ("greenpower", "OPERATES_IN", "renewable-energy"),
            ("logistics", "OPERATES_IN", "freight"),
        ]
        self.assertEqual([dict(index=i, source=s, relationship=r, target=t)
                          for i, (s, r, t) in enumerate(edges)], trace["hops"])
        self.assertEqual(["greenpower"], trace["answer_source_node_ids"])
        self.assertEqual(["acme", "freight", "greenpower", "logistics", "renewable-energy"],
                         trace["context_node_ids"])

    def test_seed_and_versions_without_question(self):
        question = "synthetic request for the fixture"
        trace = ref.graph.answer_graph_query(question)["trace"]
        self.assertEqual("corporate-graph:v1", trace["graph_version"])
        self.assertEqual("fake-graph-answerer:v1", trace["model_id"])
        self.assertEqual([dict(text="Acme", node_id="acme", resolution="exact_fixture_match")],
                         trace["seed_entities"])
        self.assertNotIn(question, repr(trace))

    def test_denied_relationship_stops_generation(self):
        client = Mock()
        with patch.object(ref.graph, "ALLOWED_RELATIONSHIPS", {"SUBSIDIARY_OF"}):
            with self.assertRaisesRegex(ValueError, "not allowed"):
                ref.graph.answer_graph_query("fixture", client)
        client.complete.assert_not_called()

    def test_disconnected_facts_cannot_support_answer(self):
        graph = ref.graph
        edges = (graph.GRAPH[0], graph.Edge("other", "OPERATES_IN", "renewable-energy"))
        client = Mock(wraps=graph.FakeAnswerClient())
        with patch.object(graph, "GRAPH", edges):
            result = graph.answer_graph_query("fixture", client)
        client.complete.assert_called_once_with("fixture", [edges[0]])
        self.assertEqual("No supported answer", result["answer"])
        self.assertEqual([], result["trace"]["answer_source_node_ids"])


class DocumentControls(unittest.TestCase):
    def setUp(self):
        self.artifacts = ref.trace.ArtifactStore()
        self.traces = ref.trace.TraceStore()
        self.client = Mock(wraps=ref.trace.FakeSummarizer(), model_id=ref.trace.MODEL_ID)
        self.document = "word " * 15

    def summarize(self):
        return ref.trace.summarize_document(self.document, client=self.client, artifacts=self.artifacts,
                                            traces=self.traces)

    def test_source_and_instruction_identity(self):
        trace = self.summarize()["trace"]
        self.assertEqual("summarize:v3.0.0", trace["instruction_id"])
        self.assertEqual(ref.trace.INSTRUCTION, self.artifacts.get(trace["instruction_artifact"]))
        self.assertEqual(self.document, self.artifacts.get(trace["input_artifact"]))
        self.assertEqual([trace["input_artifact"]], trace["source_artifacts"])
        self.assertNotEqual(trace["input_artifact"], self.artifacts.put("input", self.document + "change"))
        self.assertNotIn(self.document, repr(trace))

    def test_single_bounded_response_and_audit(self):
        result = self.summarize()
        self.client.complete.assert_called_once_with(ref.trace.INSTRUCTION, self.document)
        self.assertEqual(12, len(result["summary"].split()))
        trace = result["trace"]
        self.assertEqual(trace, self.traces.traces[trace["run_id"]])
        self.assertEqual(ref.trace.MODEL_ID, trace["model_id"])
        self.assertTrue(trace["provider_request_id"].startswith("fake-"))
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.traces.append(trace)

    def test_failed_request_never_records_completion(self):
        self.client.complete.side_effect = RuntimeError("offline")
        with self.assertRaises(RuntimeError):
            self.summarize()
        self.client.complete.assert_called_once()
        self.assertEqual({}, self.traces.traces)

    def test_missing_source_prevents_replay(self):
        trace = self.summarize()["trace"]
        del self.artifacts.artifacts[trace["input_artifact"]]
        with self.assertRaises(KeyError):
            ref.trace.replay_observable_call(trace, client=self.client, artifacts=self.artifacts)
        self.client.complete.assert_called_once()


class AnswerControls(unittest.TestCase):
    def test_unapproved_and_excess_context_excluded(self):
        module = ref.support_answer
        articles = tuple(module.Article(str(i), "fixture", i > 0) for i in range(6))
        client = Mock(wraps=module.FakeAnswerClient())
        result = module.answer_support_question("fixture", articles=articles, client=client)
        client.complete.assert_called_once_with("fixture", articles[1:4], 400)
        self.assertEqual(("1",), result.cited_article_ids)
        client.reset_mock()
        module.answer_support_question("fixture", articles=articles[:1], client=client)
        client.complete.assert_not_called()

    def test_unsupported_citations_and_output_rejected(self):
        module = ref.support_answer
        for text, citations in (("answer", ()), ("answer", ("unknown",)), ("too long", ("kb-returns-v3",))):
            with self.subTest(text=text, citations=citations):
                client = Mock()
                client.complete.return_value = module.GeneratedAnswer(text, citations)
                with self.assertRaises(ValueError):
                    module.answer_support_question("returns", articles=module.REFERENCE_ARTICLES,
                                                   client=client, output_token_limit=1)


class CacheControls(unittest.TestCase):
    def test_cache_partition_and_expiry(self):
        service, generator = ref.UtilityTests().make_service()
        question = service.faqs[0].question

        def query(tenant="a", locale="en", now=0):
            return service.answer(question.upper(), tenant_id=tenant, locale=locale, now=now)

        self.assertEqual(question, query().source_question)
        self.assertEqual("validated_cache", query(now=1).source)
        self.assertEqual("exact_published_faq", query(tenant="b").source)
        self.assertEqual("exact_published_faq", query(locale="fr").source)
        self.assertEqual("exact_published_faq", query(now=service.cache_ttl_seconds).source)
        service.policy_version = "next"
        self.assertEqual("generated_unverified", query(now=service.cache_ttl_seconds + 1).source)
        self.assertEqual(1, generator.calls)

    def test_context_bypasses_published_cache(self):
        service, _ = ref.UtilityTests().make_service()
        for _ in range(2):
            result = service.answer("what is your return policy again", tenant_id="a", locale="en", now=0)
            self.assertEqual("generated_unverified", result.source)
            self.assertIsNone(result.source_question)
        self.assertEqual({}, service.cache.entries)


class ValidationControls(unittest.TestCase):
    def test_deadline_stops_retry_and_records_reason(self):
        client = Mock(name="adapter")
        client.name = "first"
        client.generate.return_value = "invalid("
        secondary = Mock()
        result = ref.resilience.generate_code("task", primary=client, secondary=secondary, timeout_ms=10,
                                              clock=iter((0, 0, 1)).__next__)
        client.generate.assert_called_once_with("task", 10)
        secondary.generate.assert_not_called()
        self.assertIn("first:syntax_error", result.reason)
        self.assertIn("total_timeout", result.reason)
        self.assertEqual(("unavailable", None, True), (result.route, result.code, result.degraded))

    def test_invalid_code_is_never_returned(self):
        module = ref.resilience
        result = module.generate_code("task", primary=module.FakeModelClient("a", "import os"),
                                      secondary=module.FakeModelClient("b", "open('fixture')"))
        self.assertIsNone(result.code)
        self.assertEqual("a:forbidden_import;b:forbidden_call", result.reason)

    def test_extraction_attempts_and_shape(self):
        module = ref.structure
        client = Mock()
        client.complete.return_value = {"title": "unsupported"}
        with self.assertRaisesRegex(module.ValidationError, "failed validation"):
            module.extract_job_data("fixture", client)
        self.assertEqual(2, client.complete.call_count)
        client.complete.assert_called_with("fixture", module.JOB_SCHEMA)

    def test_each_populated_field_requires_evidence(self):
        module = ref.structure
        payload = ref.StructureTests().valid_payload()
        document = " ".join(payload["evidence"].values())
        self.assertEqual(payload["evidence"], module.validate_job_data(payload, document).evidence)
        for field in payload["evidence"]:
            evidence = dict(payload["evidence"])
            del evidence[field]
            with self.subTest(field=field), self.assertRaises(module.ValidationError):
                module.validate_job_data(dict(payload, evidence=evidence), document)


class RoutingControls(unittest.TestCase):
    def test_rollback_conflict_and_replay_events(self):
        fixture = ref.SandboxTests()
        fixture.setUp()
        store, module = fixture.store, ref.sandbox

        def execute(plan):
            module.execute_plan(plan, contract=module.ROUTE_CONTRACT, context=fixture.context, store=store,
                                confirmation=module.confirm_plan(plan, fixture.context))

        plan = fixture.valid_plan
        store.fail_on_tool = "send_acknowledgement"
        with self.assertRaises(RuntimeError):
            execute(plan)
        store.fail_on_tool = None
        execute(plan)
        execute(plan)
        with self.assertRaises(module.IdempotencyConflict):
            execute(replace(plan, calls=plan.calls[:1]))
        self.assertEqual(["transaction_failure", "applied", "already_applied", "idempotency_conflict"],
                         [e["outcome"] for e in store.audit_events])
        self.assertEqual(["transaction_failure", "idempotency_conflict"], [e["outcome"] for e in store.alert_signals])
        for event in store.audit_events:
            self.assertNotIn("arguments", event)

    def test_triage_review_and_recorded_rows(self):
        module = ref.testability
        model = module.CandidateClassifier()
        result = module.route_ticket(model, "refund for a login error")
        self.assertEqual({"status": "manual_review", "queue": None}, result)
        cases = module.load_cases(ROOT / "evals/support-triage-v1.jsonl")
        observed = module.run_offline_eval(model, cases, blocking_accuracy=.9)
        self.assertEqual("support-triage:candidate-v2", observed["classifier_version"])
        self.assertEqual(len(cases), len(observed["rows"]))
        for case, row in zip(cases, observed["rows"]):
            self.assertEqual((case.expected_queue, case.review_required), (row["expected"], row["review_expected"]))
            self.assertEqual(row["review_expected"], row["review_predicted"])

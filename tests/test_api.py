"""HTTP layer: limits, rate limiting, request ids, readiness, response shape, URL safety.

The original contract tests stay in scripts/test_api.py and
scripts/test_visual_research_api.py; these cover what the upgrade added.
"""

import json
import os
import unittest
from unittest.mock import Mock, patch

from app import api
from app.api import create_app, review_response
from app.config import MAX_QUERY_CHARS
from app.graph.product_design_graph import initial_state
from tests.fakes import FakeQdrant, unit_point


def completed_state():
    state = initial_state("signup")
    state.update(input_allowed=True, context_sufficient=True, retry_count=1, validated=True,
                 answer="Cut fields [K2].", retrieval_queries=["signup", "field count"],
                 retrieved_knowledge=[{"label": "K1", "id": "05-02", "title": "A", "text": "t"},
                                      {"label": "K2", "id": "05-04", "title": "B", "text": "t"}])
    return state


class ReviewApiTests(unittest.TestCase):
    def setUp(self):
        self.runner = Mock(return_value=completed_state())
        self.client = create_app(self.runner).test_client()
        patch("app.security._resolve", return_value={"93.184.216.34"}).start()
        self.addCleanup(patch.stopall)

    def test_sources_report_id_and_whether_cited(self):
        body = self.client.post("/review", json={"query": "signup"}).json
        self.assertEqual([(s["id"], s["cited"]) for s in body["sources"]],
                         [("05-02", False), ("05-04", True)])
        self.assertTrue(body["metadata"]["validated"])
        self.assertEqual(body["metadata"]["retrieval_queries"], ["signup", "field count"])
        self.assertNotIn("text", body["sources"][0])

    def test_original_keys_are_unchanged(self):
        body = self.client.post("/review", json={"query": "signup"}).json
        # Additions only: "review" (the structured review) and "score" (UX Score).
        self.assertEqual(set(body), {"status", "answer", "review", "score", "message",
                                     "clarification_question", "sources",
                                     "generation_attempts", "metadata"})
        self.assertTrue({"detected_platform", "detected_category", "filters_applied",
                         "fallback_used"} <= set(body["metadata"]))
        # Deprecated: the metadata filter is gone; the keys stay with constant values.
        self.assertEqual((body["metadata"]["filters_applied"], body["metadata"]["fallback_used"]),
                         ([], False))

    def test_email_status_reports_the_email_service(self):
        for available in (True, False):
            with patch("app.research.service.email_service_available", return_value=available):
                response = self.client.get("/email-status")
            self.assertEqual((response.status_code, response.json), (200, {"available": available}))

    def test_query_length_limit(self):
        response = self.client.post("/review", json={"query": "x" * (MAX_QUERY_CHARS + 1)})
        self.assertEqual(response.status_code, 400)
        self.runner.assert_not_called()

    def test_oversized_body_is_413_json(self):
        # /review takes a screenshot, so its cap is larger than every other route's.
        response = self.client.post("/review", data=json.dumps({"query": "x" * 4_500_000}),
                                    content_type="application/json")
        self.assertEqual(response.status_code, 413)
        self.assertIn("screenshot is too large", response.json["error"])
        response = self.client.post("/visual-research", data=json.dumps({"issue": "x" * 70_000}),
                                    content_type="application/json")
        self.assertEqual(response.status_code, 413)
        self.assertIn("error", response.json)
        self.runner.assert_not_called()

    def test_rate_limit(self):
        with patch.dict(os.environ, {"RATE_LIMIT_REVIEW_PER_MINUTE": "2"}):
            codes = [self.client.post("/review", json={"query": "q"}).status_code for _ in range(3)]
            limited = self.client.post("/review", json={"query": "q"})
        self.assertEqual(codes, [200, 200, 429])
        self.assertIn("Retry-After", limited.headers)
        self.assertEqual(set(limited.json), {"error"})
        # Invalid requests are rejected before they count against the limit.
        self.assertEqual(self.runner.call_count, 2)

    def test_request_id_is_echoed_or_generated(self):
        echoed = self.client.get("/health", headers={"X-Request-ID": "abc-123"})
        self.assertEqual(echoed.headers["X-Request-ID"], "abc-123")
        generated = self.client.get("/health", headers={"X-Request-ID": "bad id with spaces"})
        self.assertRegex(generated.headers["X-Request-ID"], r"^[0-9a-f]{32}$")

    def test_health_shape_is_unchanged(self):
        self.assertEqual(self.client.get("/health").json, {"status": "ok"})


class ReadyTests(unittest.TestCase):
    def tearDown(self):
        api.SERVICES._ready = False

    def _with_qdrant(self, qdrant):
        api.SERVICES._ready = True
        api.SERVICES.qdrant = qdrant
        api.SERVICES.openai = Mock()

    def test_ready_when_collection_is_populated(self):
        self._with_qdrant(FakeQdrant([[unit_point("01-01")]]))
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test"}):
            response = create_app(Mock()).test_client().get("/ready")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["checks"]["knowledge_units"], 82)

    def test_not_ready_when_qdrant_fails_or_key_missing(self):
        broken = FakeQdrant([[]])
        broken.get_collection = Mock(side_effect=ConnectionError("down"))
        self._with_qdrant(broken)
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}):
            response = create_app(Mock()).test_client().get("/ready")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json["checks"], {"openai_key": False, "qdrant": False})


VALID = {"issue": "Too many fields", "principle": "Minimize Unnecessary Input",
         "source_urls": ["https://www.nngroup.com/articles/a/"]}


class VisualResearchApiTests(unittest.TestCase):
    def setUp(self):
        self.research = Mock(return_value=({"status": "completed", "examples": []}, 200))
        self.client = create_app(Mock(), research_runner=self.research).test_client()
        patch("app.security._resolve", return_value={"93.184.216.34"}).start()
        self.addCleanup(patch.stopall)

    def test_internal_urls_never_reach_the_fetcher(self):
        for url in ["http://localhost:5678/", "http://127.0.0.1/", "http://169.254.169.254/",
                    "http://qdrant:6333/collections", "file:///etc/passwd", "http://10.0.0.8/x"]:
            with self.subTest(url=url):
                response = self.client.post("/visual-research", json={**VALID, "source_urls": [url]})
                self.assertEqual(response.status_code, 400)
        self.research.assert_not_called()

    def test_url_count_and_duplicates(self):
        many = [f"https://example.org/{i}" for i in range(7)]
        self.assertEqual(self.client.post("/visual-research",
                                          json={**VALID, "source_urls": many}).status_code, 400)
        dupes = ["https://example.org/a", " https://example.org/a ", "https://example.org/b"]
        self.assertEqual(self.client.post("/visual-research",
                                          json={**VALID, "source_urls": dupes}).status_code, 200)
        self.assertEqual(self.research.call_args.args[0]["source_urls"],
                         ["https://example.org/a", "https://example.org/b"])

    def test_rate_limit_applies_before_dns_lookups(self):
        # A name that resolves to a private address is only caught by DNS, so those
        # lookups must be throttled; malformed bodies are rejected without any lookup.
        resolve = patch("app.security._resolve", return_value={"10.0.0.5"}).start()
        with patch.dict(os.environ, {"RATE_LIMIT_VISUAL_RESEARCH_PER_MINUTE": "2"}):
            client = create_app(Mock(), research_runner=self.research).test_client()
            malformed = {**VALID, "email": 5}
            self.assertEqual({client.post("/visual-research", json=malformed).status_code
                              for _ in range(5)}, {400})
            self.assertEqual(resolve.call_count, 0)
            rebinding = {**VALID, "source_urls": ["https://intranet.example.org/"]}
            codes = [client.post("/visual-research", json=rebinding).status_code for _ in range(3)]
        self.assertEqual(codes, [400, 400, 429])
        self.assertEqual(resolve.call_count, 2)
        self.research.assert_not_called()

    def test_field_length_limits(self):
        for body in [{**VALID, "issue": "x" * (MAX_QUERY_CHARS + 1)},
                     {**VALID, "email": "a" * 250 + "@b.co"}]:
            self.assertEqual(self.client.post("/visual-research", json=body).status_code, 400)

    def test_engine_failure_is_a_generic_500(self):
        self.research.side_effect = RuntimeError("sk-secret-in-message")
        response = self.client.post("/visual-research", json=VALID)
        self.assertEqual(response.status_code, 500)
        self.assertNotIn("sk-secret", response.get_data(as_text=True))

    def test_engine_status_is_passed_through(self):
        self.research.return_value = ({"status": "ranking_error", "error": "x", "examples": []}, 502)
        self.assertEqual(self.client.post("/visual-research", json=VALID).status_code, 502)


class ReviewResponseTests(unittest.TestCase):
    def test_unvalidated_fallback_is_flagged(self):
        state = completed_state()
        state["validated"] = False
        self.assertFalse(review_response(state)["metadata"]["validated"])


if __name__ == "__main__":
    unittest.main()

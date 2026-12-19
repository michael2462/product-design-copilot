"""python -m unittest scripts.test_visual_research_api -v (no n8n, no external services)."""

import os
import unittest
from unittest.mock import Mock, patch

import httpx

from app.api import create_app

WEBHOOK = "http://localhost:5678/webhook/product-design-visual-research"

N8N_RESULT = {
    "status": "completed",
    "topic": "Progressive disclosure",
    "issue": "The signup flow asks for too much information upfront",
    "principle": "Progressive disclosure",
    "examples": [{
        "source_title": "Progressive Disclosure",
        "source_url": "https://www.nngroup.com/articles/progressive-disclosure/",
        "visual_url": "https://www.nngroup.com/media/example.png",
        "why_relevant": "Splits a long form across stages.",
        "takeaway": "Defer optional fields to a later step.",
    }],
    "email_sent": True,
    "email_reason": "Sent",
}

VALID_BODY = {
    "issue": "The signup flow asks for too much information upfront",
    "principle": "Progressive disclosure",
    "source_urls": ["https://www.nngroup.com/articles/progressive-disclosure/"],
    "email": "designer@example.com",
}


class VisualResearchApiTests(unittest.TestCase):
    def setUp(self):
        # These tests cover the n8n gateway engine (the default engine is the Python
        # one, tested in tests/test_research.py and tests/test_api.py).
        patch.dict("os.environ", {"VISUAL_RESEARCH_ENGINE": "n8n"}).start()
        self.review_runner = Mock()
        self.client = create_app(self.review_runner).test_client()
        self.post = patch("app.api.httpx.post").start()
        self.addCleanup(patch.stopall)

    def call(self, body):
        return self.client.post("/visual-research", json=body)

    def call_with_default_webhook(self, body):
        # The webhook URL is read per request, and Docker Compose (or .env) may set it.
        # Remove it for this call only so the built-in default is what gets tested;
        # patch.dict restores the surrounding environment afterwards.
        with patch.dict("os.environ"):
            os.environ.pop("N8N_VISUAL_RESEARCH_WEBHOOK_URL", None)
            return self.call(body)

    def sent_payload(self):
        self.post.assert_called_once()
        self.assertEqual(self.post.call_args.args[0], WEBHOOK)
        return self.post.call_args.kwargs["json"]

    def test_a_valid_request(self):
        self.post.return_value = httpx.Response(200, json=N8N_RESULT)
        response = self.call_with_default_webhook(VALID_BODY)
        self.assertEqual(response.status_code, 200)
        # The n8n structure is passed through untouched, not rebuilt in Flask.
        self.assertEqual(response.json, N8N_RESULT)
        self.assertEqual(self.sent_payload(), VALID_BODY)
        self.review_runner.assert_not_called()

    def test_b_valid_request_without_email(self):
        self.post.return_value = httpx.Response(200, json={**N8N_RESULT, "email_sent": False,
                                                           "email_reason": "No email provided"})
        body = {field: VALID_BODY[field] for field in ("issue", "principle", "source_urls")}
        response = self.call_with_default_webhook(body)
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json["email_sent"])
        self.assertNotIn("email", self.sent_payload())

    def test_c_missing_issue(self):
        for body in [{"principle": "Progressive disclosure", "source_urls": ["https://a.example"]},
                     {**VALID_BODY, "issue": ""}, {**VALID_BODY, "issue": "   "},
                     {**VALID_BODY, "issue": None}, {**VALID_BODY, "issue": 7}]:
            with self.subTest(issue=body.get("issue")):
                response = self.call(body)
                self.assertEqual(response.status_code, 400)
                self.assertTrue(response.json["error"])
        self.post.assert_not_called()

    def test_d_empty_source_urls(self):
        for urls in [[], None, "https://a.example", [""], ["   "], ["https://a.example", 5]]:
            with self.subTest(source_urls=urls):
                response = self.call({**VALID_BODY, "source_urls": urls})
                self.assertEqual(response.status_code, 400)
                self.assertTrue(response.json["error"])
        for body in [{}, [], {**VALID_BODY, "principle": ""}, {**VALID_BODY, "email": 3},
                     {**VALID_BODY, "email": "  "}]:
            with self.subTest(body=body):
                self.assertEqual(self.call(body).status_code, 400)
        self.post.assert_not_called()

    def test_e_n8n_unavailable(self):
        self.post.side_effect = httpx.ConnectError("[Errno 111] Connection refused")
        response = self.call(VALID_BODY)
        self.assertEqual(response.status_code, 502)
        self.assertEqual(set(response.json), {"error"})
        self.assertNotIn("Errno", response.get_data(as_text=True))

    def test_f_n8n_timeout(self):
        self.post.side_effect = httpx.ReadTimeout("timed out")
        response = self.call(VALID_BODY)
        self.assertEqual(response.status_code, 504)
        self.assertEqual(set(response.json), {"error"})

    def test_g_malformed_n8n_json(self):
        for content in [b"<html>Workflow could not be started</html>", b"", b"[1, 2, 3]", b"null"]:
            with self.subTest(content=content):
                self.post.return_value = httpx.Response(200, content=content)
                response = self.call(VALID_BODY)
                self.assertEqual(response.status_code, 502)
                self.assertEqual(set(response.json), {"error"})

    def test_h_n8n_non_2xx(self):
        for code in [400, 404, 500, 502]:
            with self.subTest(code=code):
                self.post.return_value = httpx.Response(
                    code, json={"message": "internal detail sk-secret-example"})
                response = self.call(VALID_BODY)
                self.assertEqual(response.status_code, 502)
                self.assertEqual(set(response.json), {"error", "upstream_status"})
                self.assertEqual(response.json["upstream_status"], code)
                self.assertNotIn("sk-secret-example", response.get_data(as_text=True))

    def test_i_webhook_url_comes_from_configuration(self):
        self.post.return_value = httpx.Response(200, json=N8N_RESULT)
        with patch.dict("os.environ", {"N8N_VISUAL_RESEARCH_WEBHOOK_URL": "http://n8n.internal/hook"}):
            self.assertEqual(self.call(VALID_BODY).status_code, 200)
        self.assertEqual(self.post.call_args.args[0], "http://n8n.internal/hook")

    def test_j_review_endpoint_is_untouched(self):
        self.assertEqual(self.client.get("/health").json, {"status": "ok"})
        self.assertEqual(self.client.post("/review", json={}).status_code, 400)
        self.post.assert_not_called()


if __name__ == "__main__":
    unittest.main()

"""Public-demo guards: global daily budget, email lock, proxy client IP, security headers.

    python -m unittest tests.test_public_deployment -v
"""

import os
import unittest
import warnings
from unittest.mock import Mock, patch

from qdrant_client import QdrantClient

from app import config
from app.api import create_app
from app.security import DailyBudget
from tests.test_api import VALID, completed_state

DAY = 1_766_150_000.0          # a fixed UTC timestamp (2025-12-19)


class DailyBudgetTests(unittest.TestCase):
    """Against qdrant_client's in-process local mode: real filters, no network."""

    def setUp(self):
        warnings.filterwarnings("ignore", message="Payload indexes have no effect")
        self.qdrant = QdrantClient(":memory:")
        self.now = [DAY]
        self.budget = DailyBudget(lambda: self.qdrant, clock=lambda: self.now[0])

    def test_caps_each_route_per_day(self):
        self.assertEqual([self.budget.allow("REVIEW", 2) for _ in range(3)], [True, True, False])
        self.assertTrue(self.budget.allow("VISUAL_RESEARCH", 2))   # separate allowance

    def test_resets_on_the_next_utc_day_and_prunes_old_days(self):
        for _ in range(2):
            self.budget.allow("REVIEW", 2)
        self.assertFalse(self.budget.allow("REVIEW", 2))
        self.now[0] += 86400
        self.assertTrue(self.budget.allow("REVIEW", 2))
        self.assertEqual(self.qdrant.count(config.USAGE_COLLECTION, exact=True).count, 1)

    def test_zero_limit_means_disabled_and_touches_nothing(self):
        broken = Mock(side_effect=AssertionError("must not be called"))
        self.assertTrue(DailyBudget(broken).allow("REVIEW", 0))

    def test_fails_open_when_qdrant_is_unreachable(self):
        down = Mock()
        down.collection_exists.side_effect = ConnectionError("down")
        self.assertTrue(DailyBudget(lambda: down).allow("REVIEW", 1))

    def test_reset_countdown(self):
        self.assertTrue(1 <= self.budget.seconds_until_reset() <= 86400)


class ExhaustedBudget:
    def __init__(self):
        self.calls = []

    def allow(self, route, limit):
        self.calls.append((route, limit))
        return limit <= 0

    def seconds_until_reset(self):
        return 1234


class PublicApiTests(unittest.TestCase):
    def setUp(self):
        patch("app.security._resolve", return_value={"93.184.216.34"}).start()
        self.addCleanup(patch.stopall)
        self.runner = Mock(return_value=completed_state())
        self.research = Mock(return_value=({"status": "completed", "examples": []}, 200))
        self.budget = ExhaustedBudget()

    def client(self, **env):
        with patch.dict(os.environ, env):
            app = create_app(self.runner, research_runner=self.research, usage_budget=self.budget)
        return app.test_client()

    def test_daily_limit_returns_429_until_reset(self):
        with patch.dict(os.environ, {"DAILY_LIMIT_REVIEW": "100"}):
            response = self.client().post("/review", json={"query": "signup"})
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers["Retry-After"], "1234")
        self.assertIn("today", response.json["error"])
        self.runner.assert_not_called()

    def test_invalid_requests_do_not_consume_the_daily_budget(self):
        with patch.dict(os.environ, {"DAILY_LIMIT_REVIEW": "100"}):
            self.client().post("/review", json={"query": ""})
        self.assertEqual(self.budget.calls, [])

    def test_visual_research_daily_limit(self):
        with patch.dict(os.environ, {"DAILY_LIMIT_VISUAL_RESEARCH": "50"}):
            response = self.client().post("/visual-research", json=VALID)
        self.assertEqual(response.status_code, 429)
        self.research.assert_not_called()

    def test_no_daily_limit_by_default(self):
        with patch.dict(os.environ, {"DAILY_LIMIT_REVIEW": ""}):
            self.assertEqual(self.client().post("/review", json={"query": "q"}).status_code, 200)

    def test_email_disabled_is_refused_before_any_work(self):
        with patch.dict(os.environ, {"EMAIL_ENABLED": "false"}):
            client = self.client()
            status = client.get("/email-status")
            response = client.post("/visual-research", json={**VALID, "email": "a@b.co"})
            plain = client.post("/visual-research", json=VALID)
        self.assertEqual(status.json, {"available": False, "reason": "disabled"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(plain.status_code, 200)          # research itself still works
        self.assertEqual(self.research.call_count, 1)
        self.assertNotIn("email", self.research.call_args.args[0])

    def test_proxy_client_ip_drives_the_per_ip_limit(self):
        env = {"TRUST_PROXY_HEADERS": "true", "RATE_LIMIT_REVIEW_PER_MINUTE": "1"}
        with patch.dict(os.environ, env):
            client = self.client()
            first = client.post("/review", json={"query": "q"},
                                headers={"X-Forwarded-For": "198.51.100.1"})
            same = client.post("/review", json={"query": "q"},
                               headers={"X-Forwarded-For": "198.51.100.1"})
            other = client.post("/review", json={"query": "q"},
                                headers={"X-Forwarded-For": "198.51.100.2"})
        self.assertEqual([first.status_code, same.status_code, other.status_code], [200, 429, 200])

    def test_openai_spend_limit_gets_a_clear_503(self):
        exc = RuntimeError("429 sk-secret")
        exc.code = "project_spend_limit_exceeded"
        self.runner.side_effect = exc
        response = self.client().post("/review", json={"query": "q"})
        self.assertEqual(response.status_code, 503)
        self.assertIn("monthly AI budget", response.json["error"])
        self.assertNotIn("sk-secret", response.get_data(as_text=True))

    def test_unreachable_knowledge_base_gets_a_clear_503(self):
        from qdrant_client.http.exceptions import ResponseHandlingException
        self.runner.side_effect = ResponseHandlingException(ConnectionError("suspended"))
        response = self.client().post("/review", json={"query": "q"})
        self.assertEqual(response.status_code, 503)
        self.assertIn("knowledge base", response.json["error"])

    def test_other_failures_stay_generic_500(self):
        self.runner.side_effect = RuntimeError("boom")
        self.assertEqual(self.client().post("/review", json={"query": "q"}).status_code, 500)

    def test_security_headers(self):
        response = self.client().get("/")
        self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
        csp = response.headers["Content-Security-Policy"]
        self.assertIn("script-src 'self'", csp)
        self.assertIn("frame-ancestors", csp)


if __name__ == "__main__":
    unittest.main()

"""python -m unittest scripts.test_api -v (no external services)."""

import unittest
from unittest.mock import Mock

from app.api import create_app
from app.graph.product_design_graph import initial_state


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.runner = Mock()
        self.client = create_app(self.runner).test_client()

    def test_a_health(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json, {"status": "ok"})
        self.runner.assert_not_called()

    def test_b_completed(self):
        state = initial_state("signup")
        state.update(input_allowed=True, context_sufficient=True, answer="Review [K1]",
                     retry_count=1, retrieved_knowledge=[{"label": "K1", "title": "Forms", "text": "private full context"}])
        self.runner.return_value = state
        response = self.client.post("/review", json={"query": "  signup  "})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["status"], "completed")
        self.assertEqual(response.json["generation_attempts"], 1)
        self.assertEqual(response.json["answer"], "Review [K1]")
        self.assertNotIn("text", response.json["sources"][0])
        self.assertNotIn("best_score", response.json)
        self.runner.assert_called_once_with("signup")

    def test_c_clarification(self):
        state = initial_state("screen")
        state.update(input_allowed=True, clarification_question="What task is this screen for?")
        self.runner.return_value = state
        response = self.client.post("/review", json={"query": "My screen feels wrong. What should I improve?"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["status"], "needs_clarification")
        self.assertTrue(response.json["clarification_question"])
        self.assertIsNone(response.json["answer"])
        self.assertEqual(response.json["sources"], [])
        self.assertEqual(response.json["generation_attempts"], 0)

    def test_d_rejected(self):
        state = initial_state("crypto")
        state["answer"] = "Please ask a Product Design or UX question."
        self.runner.return_value = state
        response = self.client.post("/review", json={"query": "Which crypto coin should I buy?"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["status"], "rejected")
        self.assertTrue(response.json["message"])
        self.assertIsNone(response.json["answer"])
        self.assertEqual(response.json["generation_attempts"], 0)

    def test_e_invalid_bodies(self):
        for body in [{}, {"query": None}, {"query": 1}, {"query": []}, {"query": ""}, {"query": "  "}, []]:
            with self.subTest(body=body):
                response = self.client.post("/review", json=body)
                self.assertEqual(response.status_code, 400)
                self.assertTrue(response.json["error"])
        for body, content_type in [("{", "application/json"), ("hello", "text/plain"), ("", "application/json")]:
            self.assertEqual(self.client.post("/review", data=body, content_type=content_type).status_code, 400)
        self.runner.assert_not_called()

    def test_f_error_does_not_leak_details(self):
        self.runner.side_effect = RuntimeError("secret-token-example")
        response = self.client.post("/review", json={"query": "Review my signup"})
        self.assertEqual(response.status_code, 500)
        self.assertEqual(set(response.json), {"error"})
        self.assertNotIn("secret-token-example", response.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()

"""Accounts over HTTP with a fake Google and a real Postgres (TEST_DATABASE_URL).

Covers sign-in, per-user isolation of conversations, follow-up context, quotas,
consent, account deletion, admin authorization, retention and cross-site refusal.
"""

import os
import unittest
from unittest.mock import Mock, patch

from flask import redirect

from app.api import create_app, review_response
from app.graph.product_design_graph import initial_state
from app.graph.review_format import normalize_review, render_text
from tests.fakes import scored_review
from tests.test_store import TEST_DATABASE_URL, test_store

UNITS = [{"label": "K1", "id": "05-02", "title": "Minimize input", "text": "t",
          "category": "05-forms-multistep-flows", "source_url": ["https://www.nngroup.com/a"]},
         {"label": "K2", "id": "06-03", "title": "Contrast", "text": "t",
          "category": "06-accessibility", "source_url": ["https://www.w3.org/b"]}]


def state_for(query, image=None, history=None, *, validated=True, status="completed"):
    state = initial_state(query or "x", image, history)
    if status == "rejected":
        state.update(input_allowed=False, answer="Out of scope.")
        return state
    review = normalize_review(scored_review() if state["scoring"] else
                              {"summary": "Cut the form to two fields.", "based_on": "Assumed.",
                               "sections": [{"title": "", "points": [{
                                   "heading": "Ask only for email", "basis": "assumed",
                                   "priority": "high", "body": "Fewer fields.", "more": "",
                                   "citations": ["K1"]}]}]}, ["K1", "K2"])
    state.update(input_allowed=True, context_sufficient=True, retry_count=1, validated=validated,
                 retrieved_knowledge=UNITS, review=review, answer=render_text(review, UNITS))
    return state


class FakeGoogle:
    def __init__(self):
        self.claims = {}
        self.redirect_uri = None

    def start(self, redirect_uri):
        self.redirect_uri = redirect_uri
        return redirect("/auth/callback?code=fake&state=fake")

    def finish(self):
        return dict(self.claims)


IMAGE = ("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8"
         "z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")
ENV = {"SECRET_KEY": "test-secret", "ADMIN_EMAILS": "admin@example.com", "CRON_SECRET": "cron-s",
       "SESSION_COOKIE_SECURE": "false", "QUOTA_USER_REVIEWS": "3", "QUOTA_USER_SCREENSHOTS": "1",
       "RATE_LIMIT_REVIEW_PER_MINUTE": "0", "DAILY_LIMIT_REVIEW": "0",
       "DAILY_LIMIT_REVIEW_IMAGE": "0", "DATABASE_URL": ""}


@unittest.skipUnless(TEST_DATABASE_URL, "set TEST_DATABASE_URL to run Postgres tests")
class AccountsTests(unittest.TestCase):
    def setUp(self):
        patch.dict(os.environ, ENV).start()
        patch("app.security._resolve", return_value={"93.184.216.34"}).start()
        self.addCleanup(patch.stopall)
        self.store = test_store()
        self.google = FakeGoogle()
        self.runner = Mock(side_effect=lambda q, image=None, history=None: state_for(q, image, history))
        self.research = Mock(return_value=({"status": "completed", "examples": [{"title": "Ex"}]}, 200))
        self.app = create_app(self.runner, research_runner=self.research, store=self.store,
                              auth_provider=self.google)

    def client_for(self, email, sub=None, verified=True):
        client = self.app.test_client()
        self.google.claims = {"sub": sub or email, "email": email, "email_verified": verified,
                              "name": email.split("@")[0]}
        client.get("/auth/login?next=/")
        response = client.get("/auth/callback?code=fake&state=fake")
        self.assertEqual(response.status_code, 302)
        return client

    def start(self, client, query="Our signup is long", image=None):
        body = {"query": query}
        if image:
            body["image"] = image
        response = client.post("/conversations", json=body)
        self.assertEqual(response.status_code, 200, response.json)
        return response.json

    # ---- sign-in ------------------------------------------------------ #
    def test_sign_in_and_me(self):
        guest = self.app.test_client()
        self.assertIsNone(guest.get("/me").json["user"])
        client = self.client_for("alice@example.com")
        me = client.get("/me").json
        self.assertEqual((me["user"]["email"], me["user"]["is_admin"]), ("alice@example.com", False))
        self.assertEqual(me["quota"]["reviews"], {"used": 0, "limit": 3})
        self.assertTrue(self.google.redirect_uri.endswith("/auth/callback"))
        client.post("/auth/logout")
        self.assertIsNone(client.get("/me").json["user"])

    def test_unverified_email_is_refused(self):
        client = self.app.test_client()
        self.google.claims = {"sub": "x", "email": "x@example.com", "email_verified": False}
        client.get("/auth/login")
        response = client.get("/auth/callback?code=fake")
        self.assertIn("signin=unverified", response.headers["Location"])
        self.assertIsNone(client.get("/me").json["user"])

    def test_next_only_allows_local_paths(self):
        client = self.app.test_client()
        self.google.claims = {"sub": "a", "email": "a@example.com", "email_verified": True}
        client.get("/auth/login?next=//evil.example/x")
        self.assertEqual(client.get("/auth/callback?code=1").headers["Location"], "/")

    def test_cancelled_sign_in(self):
        response = self.app.test_client().get("/auth/callback?error=access_denied")
        self.assertIn("signin=cancelled", response.headers["Location"])

    # ---- conversations and isolation ---------------------------------- #
    def test_guests_cannot_use_conversations(self):
        guest = self.app.test_client()
        self.assertEqual(guest.get("/conversations").status_code, 401)
        self.assertEqual(guest.post("/conversations", json={"query": "q"}).status_code, 401)

    def test_users_cannot_reach_each_others_conversations(self):
        alice, bob = self.client_for("alice@example.com"), self.client_for("bob@example.com")
        started = self.start(alice)
        cid, mid = started["conversation"]["id"], started["message"]["id"]
        self.assertEqual(bob.get("/conversations").json["conversations"], [])
        for response in (bob.get(f"/conversations/{cid}"),
                         bob.patch(f"/conversations/{cid}", json={"title": "x"}),
                         bob.delete(f"/conversations/{cid}"),
                         bob.post(f"/conversations/{cid}/messages", json={"query": "more?"}),
                         bob.post(f"/conversations/{cid}/messages/{mid}/research")):
            self.assertEqual(response.status_code, 404, response.json)
        self.assertEqual(len(alice.get(f"/conversations/{cid}").json["messages"]), 2)

    def test_conversation_lifecycle(self):
        alice = self.client_for("alice@example.com")
        started = self.start(alice, "Our signup asks for too much")
        conv = started["conversation"]
        self.assertEqual(conv["title"], "Our signup asks for too much")
        self.assertEqual(started["message"]["result"]["status"], "completed")
        self.assertEqual(alice.patch(f"/conversations/{conv['id']}", json={"title": "  Signup  "})
                         .json["conversation"]["title"], "Signup")
        self.assertEqual(alice.patch(f"/conversations/{conv['id']}", json={"title": " "}).status_code, 400)
        self.assertTrue(alice.delete(f"/conversations/{conv['id']}").json["deleted"])
        self.assertEqual(alice.get(f"/conversations/{conv['id']}").status_code, 404)

    def test_follow_up_gets_context_from_the_database_not_the_client(self):
        alice = self.client_for("alice@example.com")
        started = self.start(alice, "Review this", image=IMAGE)
        self.assertIsNotNone(started["message"]["result"]["score"]["overall"])
        self.assertIn("seven fields", started["message"]["screen_description"])
        cid = started["conversation"]["id"]
        response = alice.post(f"/conversations/{cid}/messages",
                              json={"query": "What about point 1?", "history": "ignored"})
        self.assertEqual(response.status_code, 200)
        query, image, history = self.runner.call_args.args
        self.assertEqual((query, image), ("What about point 1?", None))
        self.assertIn("seven fields", history["screen_description"])
        self.assertEqual(history["earlier_review"]["ux_score"]["overall"], 3.5)
        self.assertEqual(history["recent_turns"][0]["question"], "Review this")
        self.assertEqual(response.json["message"]["kind"], "followup")
        self.assertIsNone(response.json["message"]["result"]["score"])   # scored once only
        messages = alice.get(f"/conversations/{cid}").json["messages"]
        self.assertEqual([m["role"] for m in messages], ["user", "assistant"] * 2)
        self.assertNotIn("image", str(messages))   # the screenshot is never stored

    def test_out_of_scope_first_message_starts_no_conversation(self):
        alice = self.client_for("alice@example.com")
        self.runner.side_effect = lambda q, image=None, history=None: state_for(q, status="rejected")
        body = self.start(alice, "Capital of France?")
        self.assertIsNone(body["conversation"])
        self.assertEqual(body["message"]["result"]["status"], "rejected")
        self.assertEqual(alice.get("/conversations").json["conversations"], [])

    def test_research_runs_once_per_answer_and_is_stored(self):
        alice = self.client_for("alice@example.com")
        started = self.start(alice)
        path = (f"/conversations/{started['conversation']['id']}/messages/"
                f"{started['message']['id']}/research")
        first = alice.post(path).json["research"]
        self.assertEqual(alice.post(path).json["research"], first)
        self.assertEqual(self.research.call_count, 1)
        payload = self.research.call_args.args[0]
        self.assertEqual((payload["issue"], payload["principle"]), ("Our signup is long", "Minimize input"))

    # ---- quotas ------------------------------------------------------- #
    def test_user_quota_and_screenshot_sub_quota(self):
        alice = self.client_for("alice@example.com")
        self.start(alice, image=IMAGE)
        refused = alice.post("/conversations", json={"query": "again", "image": IMAGE})
        self.assertEqual((refused.status_code, refused.json["limit"]), (429, "personal_screenshots"))
        self.start(alice)
        self.start(alice)
        refused = alice.post("/conversations", json={"query": "fourth"})
        self.assertEqual((refused.status_code, refused.json["limit"]), (429, "personal_reviews"))
        self.assertIn("midnight UTC", refused.json["error"])
        self.assertEqual(alice.get("/me").json["quota"]["reviews"], {"used": 3, "limit": 3})

    def test_guest_quota_on_review_endpoint_invites_sign_in(self):
        with patch.dict(os.environ, {"QUOTA_GUEST_REVIEWS": "2", "QUOTA_GUEST_SCREENSHOTS": "1"}):
            guest = self.app.test_client()
            self.assertEqual(guest.post("/review", json={"query": "a", "image": IMAGE}).status_code, 200)
            refused = guest.post("/review", json={"query": "b", "image": IMAGE})
            self.assertEqual(refused.status_code, 429)
            self.assertIn("Sign in with Google", refused.json["error"])
            self.assertEqual(guest.post("/review", json={"query": "c"}).status_code, 200)
            self.assertEqual(guest.post("/review", json={"query": "d"}).json["limit"], "personal_reviews")

    def test_failed_review_does_not_use_the_allowance(self):
        alice = self.client_for("alice@example.com")
        self.runner.side_effect = RuntimeError("boom")
        for _ in range(4):
            self.assertEqual(alice.post("/conversations", json={"query": "q"}).status_code, 500)
        self.assertEqual(alice.get("/me").json["quota"]["reviews"]["used"], 0)

    # ---- consent and deletion ----------------------------------------- #
    def test_questions_are_kept_only_with_consent(self):
        alice = self.client_for("alice@example.com")
        self.start(alice, "first question")
        self.assertTrue(alice.patch("/me", json={"analytics_consent": True}).json["analytics_consent"])
        self.start(alice, "second question")
        with self.store.conn() as c:
            texts = [r["text"] for r in c.execute("SELECT text FROM question_samples").fetchall()]
        self.assertEqual(texts, ["second question"])
        alice.patch("/me", json={"analytics_consent": False})
        with self.store.conn() as c:
            self.assertEqual(c.execute("SELECT count(*) AS n FROM question_samples").fetchone()["n"], 0)

    def test_delete_account(self):
        alice = self.client_for("alice@example.com")
        cid = self.start(alice)["conversation"]["id"]
        self.assertTrue(alice.delete("/me").json["deleted"])
        self.assertIsNone(alice.get("/me").json["user"])
        again = self.client_for("alice@example.com")       # a fresh, empty account
        self.assertEqual(again.get(f"/conversations/{cid}").status_code, 404)
        self.assertEqual(again.get("/conversations").json["conversations"], [])

    # ---- admin, retention, cross-site ---------------------------------- #
    def test_admin_is_invisible_to_everyone_else(self):
        for client in (self.app.test_client(), self.client_for("alice@example.com")):
            self.assertEqual(client.get("/admin").status_code, 404)
            self.assertEqual(client.get("/admin/api/metrics").status_code, 404)
        admin = self.client_for("admin@example.com")
        self.start(admin)
        self.assertEqual(admin.get("/admin").status_code, 200)
        metrics = admin.get("/admin/api/metrics?days=30").json
        self.assertEqual((metrics["days"], metrics["activity"]["reviews"]), (30, 1))
        self.assertIn("attention", metrics)
        self.assertEqual(metrics["monthly_budget_usd"], 5.0)

    def test_retention_requires_the_cron_secret(self):
        client = self.app.test_client()
        self.assertEqual(client.get("/tasks/retention").status_code, 404)
        self.assertEqual(client.get("/tasks/retention",
                                    headers={"Authorization": "Bearer wrong"}).status_code, 404)
        response = client.get("/tasks/retention", headers={"Authorization": "Bearer cron-s"})
        self.assertEqual(response.json["deleted"], {"conversations": 0, "events": 0, "question_samples": 0})

    def test_cross_site_writes_are_refused(self):
        alice = self.client_for("alice@example.com")
        response = alice.post("/conversations", json={"query": "q"},
                              headers={"Origin": "https://evil.example"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(alice.delete("/me", headers={"Origin": "https://evil.example"}).status_code, 403)
        self.assertEqual(alice.post("/conversations", json={"query": "q"},
                                    headers={"Origin": "http://localhost"}).status_code, 200)


class ScoreWithholdingTests(unittest.TestCase):
    def test_unverified_review_gets_no_score_and_no_score_text(self):
        body = review_response(state_for("", "data:image/png;base64,x", validated=False))
        self.assertIsNone(body["score"]["overall"])
        self.assertEqual(body["score"]["dimensions"], [])
        self.assertNotIn("UX Score", body["answer"])
        self.assertNotIn("assessment", body["review"])

    def test_verified_screenshot_review_is_scored(self):
        body = review_response(state_for("", "data:image/png;base64,x"))
        self.assertEqual((body["score"]["overall"], body["score"]["band"]), (3.5, "Good"))
        self.assertNotIn("screen_description", body["review"])
        self.assertEqual(len(body["score"]["dimensions"]), 5)

    def test_text_review_has_no_score(self):
        self.assertIsNone(review_response(state_for("signup"))["score"])


if __name__ == "__main__":
    unittest.main()

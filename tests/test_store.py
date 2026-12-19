"""Postgres storage against a real database: isolation, quotas, consent, retention.

Needs TEST_DATABASE_URL (skipped otherwise). A throwaway local database:

    docker run -d --name pdc-test-pg -e POSTGRES_PASSWORD=pdc -e POSTGRES_DB=pdc_test \
        -p 127.0.0.1:55432:5432 postgres:17-alpine
    TEST_DATABASE_URL=postgresql://postgres:pdc@127.0.0.1:55432/pdc_test

Every test starts from empty tables. Never point this at a real database.
"""

import os
import unittest

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL", "").strip()

_STORE = None


def test_store():
    """One Store for the whole run, with every table emptied."""
    global _STORE
    from app.store import Store
    if _STORE is None:
        _STORE = Store(TEST_DATABASE_URL)
    with _STORE.conn() as conn:
        conn.execute("TRUNCATE users, conversations, messages, events, question_samples "
                     "RESTART IDENTITY CASCADE")
    return _STORE


@unittest.skipUnless(TEST_DATABASE_URL, "set TEST_DATABASE_URL to run Postgres tests")
class StoreTests(unittest.TestCase):
    def setUp(self):
        self.store = test_store()
        self.alice = self.store.upsert_user("sub-a", "alice@example.com", "Alice")
        self.bob = self.store.upsert_user("sub-b", "bob@example.com", "Bob")

    def exchange(self, user, conv, question="q", kind="review"):
        return self.store.add_exchange(user["id"], conv["id"], question=question,
                                       had_screenshot=False, kind=kind,
                                       result={"status": "completed"})

    # ---- isolation --------------------------------------------------- #
    def test_users_never_see_each_others_conversations(self):
        conv = self.store.create_conversation(self.alice["id"], "Alice's checkout")
        self.exchange(self.alice, conv)
        bob = self.bob["id"]
        self.assertEqual(self.store.list_conversations(bob), [])
        self.assertIsNone(self.store.get_conversation(bob, conv["id"]))
        self.assertEqual(self.store.list_messages(bob, conv["id"]), [])
        self.assertIsNone(self.store.rename_conversation(bob, conv["id"], "mine now"))
        self.assertFalse(self.store.delete_conversation(bob, conv["id"]))
        self.assertIsNone(self.exchange(self.bob, conv))
        msg = self.store.list_messages(self.alice["id"], conv["id"])[1]
        self.assertIsNone(self.store.get_message(bob, conv["id"], msg["id"]))
        self.assertFalse(self.store.set_research(bob, conv["id"], msg["id"], {"x": 1}))
        # Alice's data is untouched.
        self.assertEqual(self.store.get_conversation(self.alice["id"], conv["id"])["title"],
                         "Alice's checkout")
        self.assertEqual(len(self.store.list_messages(self.alice["id"], conv["id"])), 2)

    def test_malformed_ids_are_not_found(self):
        for bad in ("1 OR 1=1", "", None, "../x"):
            self.assertIsNone(self.store.get_conversation(self.alice["id"], bad))
            self.assertFalse(self.store.delete_conversation(self.alice["id"], bad))

    def test_exchange_orders_question_before_answer_and_touches_conversation(self):
        conv = self.store.create_conversation(self.alice["id"], "t")
        asked, answered = self.store.add_exchange(
            self.alice["id"], conv["id"], question="Why?", had_screenshot=True,
            kind="review", result={"status": "completed"}, screen_description="A form.")
        messages = self.store.list_messages(self.alice["id"], conv["id"])
        self.assertEqual([m["role"] for m in messages], ["user", "assistant"])
        self.assertEqual(messages[1]["screen_description"], "A form.")
        after = self.store.get_conversation(self.alice["id"], conv["id"])
        self.assertTrue(after["has_screenshot"])
        self.assertGreaterEqual(after["updated_at"], conv["updated_at"])

    def test_rename_and_delete_cascade(self):
        conv = self.store.create_conversation(self.alice["id"], "old")
        self.exchange(self.alice, conv)
        self.assertEqual(self.store.rename_conversation(self.alice["id"], conv["id"], "new")["title"], "new")
        self.assertTrue(self.store.delete_conversation(self.alice["id"], conv["id"]))
        with self.store.conn() as c:
            self.assertEqual(c.execute("SELECT count(*) AS n FROM messages").fetchone()["n"], 0)

    def test_upsert_keeps_one_row_per_google_account(self):
        again = self.store.upsert_user("sub-a", "alice@new.example", "Alice B")
        self.assertEqual(again["id"], self.alice["id"])
        self.assertEqual(again["email"], "alice@new.example")

    # ---- consent and deletion ---------------------------------------- #
    def test_question_samples_only_with_consent_and_deleted_on_opt_out(self):
        uid = self.alice["id"]
        self.assertFalse(self.store.add_question_sample(uid, "How to fix?", None, "text"))
        self.store.set_consent(uid, True)
        self.assertTrue(self.store.add_question_sample(uid, "How to fix?", None, "text"))
        self.store.set_consent(uid, False)
        self.assertFalse(self.store.get_user(uid)["analytics_consent"])
        with self.store.conn() as c:
            self.assertEqual(c.execute("SELECT count(*) AS n FROM question_samples").fetchone()["n"], 0)

    def test_delete_user_removes_data_and_anonymises_events(self):
        uid = self.alice["id"]
        conv = self.store.create_conversation(uid, "t")
        self.exchange(self.alice, conv)
        self.store.set_consent(uid, True)
        self.store.add_question_sample(uid, "q", None, "text")
        event, _ = self.store.admit(actor="user", actor_key=f"user:{uid}", user_id=uid,
                                    route="review", mode="text")
        self.assertTrue(self.store.delete_user(uid))
        self.assertIsNone(self.store.get_user(uid))
        with self.store.conn() as c:
            for table in ("conversations", "messages", "question_samples"):
                self.assertEqual(c.execute(f"SELECT count(*) AS n FROM {table}").fetchone()["n"], 0)
            row = c.execute("SELECT user_id, actor_key FROM events WHERE id = %s", (event,)).fetchone()
        self.assertEqual((row["user_id"], row["actor_key"]), (None, "deleted"))

    # ---- quotas and caps --------------------------------------------- #
    def admit(self, key="guest:x", route="review", mode="text", personal=(2, 1), caps=None):
        return self.store.admit(actor="guest", actor_key=key, user_id=None, route=route,
                                mode=mode, personal=personal, caps=caps)

    def test_personal_allowance_with_screenshot_sub_limit(self):
        self.assertIsNotNone(self.admit(mode="screenshot")[0])
        self.assertEqual(self.admit(mode="screenshot"), (None, "personal_screenshots"))
        self.assertIsNotNone(self.admit(mode="text")[0])
        self.assertEqual(self.admit(mode="text"), (None, "personal_reviews"))
        self.assertIsNotNone(self.admit(key="guest:other")[0])   # someone else

    def test_failed_requests_do_not_use_the_allowance(self):
        event, _ = self.admit()
        self.store.finish_event(event, outcome="error", error_type="APITimeoutError")
        self.assertIsNotNone(self.admit()[0])
        self.assertIsNotNone(self.admit()[0])
        self.assertEqual(self.admit()[1], "personal_reviews")

    def test_global_caps_apply_to_everyone(self):
        caps = {"REVIEW": 2, "REVIEW_IMAGE": 1, "VISUAL_RESEARCH": 1}
        self.assertIsNotNone(self.admit("guest:a", mode="screenshot", personal=None, caps=caps)[0])
        self.assertEqual(self.admit("guest:b", mode="screenshot", personal=None, caps=caps)[1],
                         "global_screenshots")
        self.assertIsNotNone(self.admit("guest:b", personal=None, caps=caps)[0])
        self.assertEqual(self.admit("guest:c", personal=None, caps=caps)[1], "global_reviews")
        self.assertIsNotNone(self.admit("guest:c", route="research", personal=None, caps=caps)[0])
        self.assertEqual(self.admit("guest:d", route="research", personal=None, caps=caps)[1],
                         "global_research")

    # ---- retention and metrics --------------------------------------- #
    def test_retention_deletes_only_expired_rows(self):
        uid = self.alice["id"]
        old = self.store.create_conversation(uid, "old")
        fresh = self.store.create_conversation(uid, "fresh")
        self.store.set_consent(uid, True)
        self.store.add_question_sample(uid, "old q", None, "text")
        self.admit()
        with self.store.conn() as c:
            c.execute("UPDATE conversations SET updated_at = now() - interval '181 days' WHERE id = %s",
                      (old["id"],))
            c.execute("UPDATE events SET ts = now() - interval '181 days'")
            c.execute("UPDATE question_samples SET created_at = now() - interval '91 days'")
        deleted = self.store.apply_retention(conversation_days=180, event_days=180, sample_days=90)
        self.assertEqual(deleted, {"conversations": 1, "events": 1, "question_samples": 1})
        self.assertEqual([c["id"] for c in self.store.list_conversations(uid)], [fresh["id"]])

    def test_admin_metrics_shape_and_counts(self):
        uid = self.alice["id"]
        for mode, route in (("text", "review"), ("screenshot", "review"), ("text", "followup")):
            event, _ = self.store.admit(actor="user", actor_key=f"user:{uid}", user_id=uid,
                                        route=route, mode=mode)
            self.store.finish_event(event, outcome="completed", category="06-accessibility",
                                    latency_ms=1000, llm_calls=3, tokens=900, cost_usd=0.004)
        event, _ = self.admit()
        self.store.finish_event(event, outcome="error", error_type="APIConnectionError")
        m = self.store.admin_metrics(7)
        a = m["activity"]
        self.assertEqual((m["users"]["total"], a["active_users"], a["reviews"], a["text_reviews"],
                          a["screenshot_reviews"], a["followups"], a["guest_reviews"], a["errors"]),
                         (2, 1, 4, 2, 1, 1, 1, 1))
        self.assertAlmostEqual(m["month_cost_usd"], 0.012)
        self.assertEqual(m["categories"], [{"category": "06-accessibility", "n": 3}])
        self.assertEqual(m["errors"][0]["error_type"], "APIConnectionError")
        self.assertEqual(m["today"]["reviews"], 4)
        self.assertEqual(len(m["daily"]), 1)


if __name__ == "__main__":
    unittest.main()

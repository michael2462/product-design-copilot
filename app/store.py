"""Postgres storage: users, conversations, usage events, consented question samples.

    Store(database_url)   one per process; a small connection pool, opened lazily

Design rules
    * Per-user isolation lives here. Every function that touches a conversation or a
      message takes the signed-in user's id and filters on it in SQL, so another
      user's conversation is indistinguishable from one that does not exist (the API
      answers 404). Messages carry user_id as well as conversation_id, a second filter.
    * No screenshots, ever. Messages store the question text, the review JSON the user
      was shown and, for screenshot reviews, the model's neutral screen description.
    * Usage events hold no content: who (user id, or a guest key that is a salted
      hash of the IP and rotates daily), what (route, text/screenshot), outcome,
      category, latency, tokens and estimated cost. They drive quotas, the global
      daily caps and the admin dashboard.
    * Question text is kept only for users who opted in (question_samples), and is
      deleted when they opt out.
    * Neon scales its compute to zero after 5 idle minutes; the pool keeps no idle
      connection (min_size=0) so it can, and checks connections before use because
      a suspended compute drops them. prepare_threshold=None keeps psycopg from
      using server-side prepared statements, which Neon's pooled (PgBouncer)
      endpoint does not support.
"""

from __future__ import annotations

import threading
import uuid

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_version (
    version integer PRIMARY KEY,
    applied_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS users (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    google_sub text UNIQUE NOT NULL,
    email text NOT NULL,
    name text NOT NULL DEFAULT '',
    avatar_url text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now(),
    last_seen_at timestamptz NOT NULL DEFAULT now(),
    analytics_consent boolean NOT NULL DEFAULT false,
    consent_at timestamptz
);
CREATE TABLE IF NOT EXISTS conversations (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title text NOT NULL,
    has_screenshot boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS conversations_by_user ON conversations (user_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS conversations_by_activity ON conversations (updated_at);
CREATE TABLE IF NOT EXISTS messages (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id uuid NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role text NOT NULL CHECK (role IN ('user', 'assistant')),
    kind text NOT NULL,
    content text NOT NULL DEFAULT '',
    had_screenshot boolean NOT NULL DEFAULT false,
    result jsonb,
    research jsonb,
    screen_description text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX IF NOT EXISTS messages_by_conversation ON messages (conversation_id, created_at);
CREATE TABLE IF NOT EXISTS events (
    id bigserial PRIMARY KEY,
    ts timestamptz NOT NULL DEFAULT now(),
    day date NOT NULL DEFAULT (now() AT TIME ZONE 'utc')::date,
    user_id uuid REFERENCES users(id) ON DELETE SET NULL,
    actor text NOT NULL,
    actor_key text NOT NULL,
    route text NOT NULL,
    mode text NOT NULL,
    outcome text,
    category text,
    error_type text,
    latency_ms integer,
    llm_calls integer,
    tokens integer,
    cost_usd numeric(12, 6)
);
CREATE INDEX IF NOT EXISTS events_by_day ON events (day, actor_key);
CREATE INDEX IF NOT EXISTS events_by_ts ON events (ts);
CREATE TABLE IF NOT EXISTS question_samples (
    id bigserial PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    text text NOT NULL,
    category text,
    mode text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS question_samples_by_time ON question_samples (created_at);
"""

REVIEW_ROUTES = ("review", "followup")
_LOCK_ADMISSION = 7_318_204   # pg_advisory_xact_lock key: serialises quota checks
_LOCK_SCHEMA = 7_318_205

_TODAY = "(now() AT TIME ZONE 'utc')::date"


def as_uuid(value):
    """A UUID string, or None for anything that is not one (never reaches SQL)."""
    try:
        return str(uuid.UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        return None


def _iso(row, *keys):
    for key in keys:
        if row.get(key) is not None:
            row[key] = row[key].isoformat()
    return row


class Store:
    def __init__(self, url, *, max_size=4):
        self._url = url
        self._max_size = max_size
        self._pool = None
        self._lock = threading.Lock()

    # ---- connections -------------------------------------------------- #
    def pool(self):
        if self._pool is None:
            with self._lock:
                if self._pool is None:
                    from psycopg.rows import dict_row
                    from psycopg_pool import ConnectionPool
                    pool = ConnectionPool(
                        self._url, min_size=0, max_size=self._max_size, max_idle=60,
                        timeout=15, check=ConnectionPool.check_connection, open=True,
                        kwargs={"row_factory": dict_row, "prepare_threshold": None,
                                "connect_timeout": 10})
                    self._migrate(pool)
                    self._pool = pool
        return self._pool

    def _migrate(self, pool):
        with pool.connection() as conn:
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (_LOCK_SCHEMA,))
            conn.execute(SCHEMA)
            conn.execute("INSERT INTO schema_version (version) VALUES (%s) "
                         "ON CONFLICT DO NOTHING", (SCHEMA_VERSION,))

    def conn(self):
        return self.pool().connection()

    def close(self):
        if self._pool is not None:
            self._pool.close()
            self._pool = None

    def ping(self):
        with self.conn() as conn:
            return conn.execute("SELECT 1 AS ok").fetchone()["ok"] == 1

    # ---- users -------------------------------------------------------- #
    def upsert_user(self, google_sub, email, name="", avatar_url=""):
        with self.conn() as conn:
            row = conn.execute(
                """INSERT INTO users (google_sub, email, name, avatar_url)
                   VALUES (%s, %s, %s, %s)
                   ON CONFLICT (google_sub) DO UPDATE SET email = EXCLUDED.email,
                       name = EXCLUDED.name, avatar_url = EXCLUDED.avatar_url,
                       last_seen_at = now()
                   RETURNING *""", (google_sub, email, name or "", avatar_url or "")).fetchone()
        return _iso(row, "created_at", "last_seen_at", "consent_at")

    def get_user(self, user_id):
        user_id = as_uuid(user_id)
        if not user_id:
            return None
        with self.conn() as conn:
            row = conn.execute("SELECT * FROM users WHERE id = %s", (user_id,)).fetchone()
        return _iso(row, "created_at", "last_seen_at", "consent_at") if row else None

    def set_consent(self, user_id, consent):
        """Opting out deletes every question sample kept for this user."""
        with self.conn() as conn:
            conn.execute("UPDATE users SET analytics_consent = %s, "
                         "consent_at = CASE WHEN %s THEN now() ELSE NULL END WHERE id = %s",
                         (bool(consent), bool(consent), user_id))
            if not consent:
                conn.execute("DELETE FROM question_samples WHERE user_id = %s", (user_id,))

    def delete_user(self, user_id):
        """Delete the account and everything it owns. Usage events stay as anonymous
        counts: their user link and key are removed."""
        with self.conn() as conn:
            conn.execute("UPDATE events SET user_id = NULL, actor_key = 'deleted' "
                         "WHERE user_id = %s", (user_id,))
            return conn.execute("DELETE FROM users WHERE id = %s", (user_id,)).rowcount == 1

    # ---- conversations (always scoped by user_id) -------------------- #
    _CONV = "id, title, has_screenshot, created_at, updated_at"

    def list_conversations(self, user_id, limit=200):
        with self.conn() as conn:
            rows = conn.execute(f"SELECT {self._CONV} FROM conversations WHERE user_id = %s "
                                "ORDER BY updated_at DESC LIMIT %s", (user_id, limit)).fetchall()
        return [self._conv(r) for r in rows]

    @staticmethod
    def _conv(row):
        row = _iso(dict(row), "created_at", "updated_at")
        row["id"] = str(row["id"])
        return row

    def get_conversation(self, user_id, conversation_id):
        cid = as_uuid(conversation_id)
        if not cid:
            return None
        with self.conn() as conn:
            row = conn.execute(f"SELECT {self._CONV} FROM conversations "
                               "WHERE id = %s AND user_id = %s", (cid, user_id)).fetchone()
        return self._conv(row) if row else None

    def create_conversation(self, user_id, title, has_screenshot=False):
        with self.conn() as conn:
            row = conn.execute(f"INSERT INTO conversations (user_id, title, has_screenshot) "
                               f"VALUES (%s, %s, %s) RETURNING {self._CONV}",
                               (user_id, title, bool(has_screenshot))).fetchone()
        return self._conv(row)

    def rename_conversation(self, user_id, conversation_id, title):
        cid = as_uuid(conversation_id)
        if not cid:
            return None
        with self.conn() as conn:
            row = conn.execute(f"UPDATE conversations SET title = %s WHERE id = %s AND user_id = %s "
                               f"RETURNING {self._CONV}", (title, cid, user_id)).fetchone()
        return self._conv(row) if row else None

    def delete_conversation(self, user_id, conversation_id):
        cid = as_uuid(conversation_id)
        if not cid:
            return False
        with self.conn() as conn:
            return conn.execute("DELETE FROM conversations WHERE id = %s AND user_id = %s",
                                (cid, user_id)).rowcount == 1

    # ---- messages ---------------------------------------------------- #
    def add_exchange(self, user_id, conversation_id, *, question, had_screenshot, kind,
                     result, screen_description=""):
        """Store one question and its answer; returns (user_message, assistant_message),
        or None when the conversation is not this user's."""
        from psycopg.types.json import Jsonb
        cid = as_uuid(conversation_id)
        if not cid:
            return None
        with self.conn() as conn:
            updated = conn.execute(
                "UPDATE conversations SET updated_at = now(), "
                "has_screenshot = has_screenshot OR %s WHERE id = %s AND user_id = %s",
                (bool(had_screenshot), cid, user_id)).rowcount
            if not updated:
                return None
            asked = conn.execute(
                "INSERT INTO messages (conversation_id, user_id, role, kind, content, had_screenshot) "
                "VALUES (%s, %s, 'user', 'question', %s, %s) RETURNING *",
                (cid, user_id, question, bool(had_screenshot))).fetchone()
            answered = conn.execute(
                "INSERT INTO messages (conversation_id, user_id, role, kind, result, screen_description) "
                "VALUES (%s, %s, 'assistant', %s, %s, %s) RETURNING *",
                (cid, user_id, kind, Jsonb(result), screen_description or "")).fetchone()
        return self._message(asked), self._message(answered)

    @staticmethod
    def _message(row):
        row = _iso(dict(row), "created_at")
        for key in ("id", "conversation_id", "user_id"):
            row[key] = str(row[key])
        return row

    def list_messages(self, user_id, conversation_id):
        cid = as_uuid(conversation_id)
        if not cid:
            return []
        with self.conn() as conn:
            rows = conn.execute("SELECT * FROM messages WHERE conversation_id = %s AND user_id = %s "
                                "ORDER BY created_at, role DESC", (cid, user_id)).fetchall()
        return [self._message(r) for r in rows]

    def get_message(self, user_id, conversation_id, message_id):
        cid, mid = as_uuid(conversation_id), as_uuid(message_id)
        if not (cid and mid):
            return None
        with self.conn() as conn:
            row = conn.execute("SELECT * FROM messages WHERE id = %s AND conversation_id = %s "
                               "AND user_id = %s", (mid, cid, user_id)).fetchone()
        return self._message(row) if row else None

    def set_research(self, user_id, conversation_id, message_id, research):
        from psycopg.types.json import Jsonb
        cid, mid = as_uuid(conversation_id), as_uuid(message_id)
        if not (cid and mid):
            return False
        with self.conn() as conn:
            return conn.execute(
                "UPDATE messages SET research = %s WHERE id = %s AND conversation_id = %s "
                "AND user_id = %s AND role = 'assistant'",
                (Jsonb(research), mid, cid, user_id)).rowcount == 1

    # ---- question samples (opt-in only) ------------------------------ #
    def add_question_sample(self, user_id, text, category, mode):
        """Kept only while the user's consent is on; the check is part of the insert."""
        if not text.strip():
            return False
        with self.conn() as conn:
            return conn.execute(
                "INSERT INTO question_samples (user_id, text, category, mode) "
                "SELECT %s, %s, %s, %s WHERE EXISTS "
                "(SELECT 1 FROM users WHERE id = %s AND analytics_consent)",
                (user_id, text.strip()[:4000], category, mode, user_id)).rowcount == 1

    # ---- usage: quotas, global caps, events -------------------------- #
    def usage_today(self, actor_key):
        with self.conn() as conn:
            return self._counts(conn, actor_key)

    @staticmethod
    def _counts(conn, actor_key):
        return conn.execute(f"""
            SELECT
              count(*) FILTER (WHERE actor_key = %(k)s AND route IN ('review', 'followup')
                               AND outcome IS DISTINCT FROM 'error') AS my_reviews,
              count(*) FILTER (WHERE actor_key = %(k)s AND route IN ('review', 'followup')
                               AND mode = 'screenshot' AND outcome IS DISTINCT FROM 'error') AS my_screenshots,
              count(*) FILTER (WHERE route IN ('review', 'followup')) AS all_reviews,
              count(*) FILTER (WHERE route IN ('review', 'followup') AND mode = 'screenshot') AS all_screenshots,
              count(*) FILTER (WHERE route = 'research') AS all_research
            FROM events WHERE day = {_TODAY}""", {"k": actor_key}).fetchone()

    def admit(self, *, actor, actor_key, user_id, route, mode, personal=None, caps=None):
        """Check every limit and record the request in one serialised transaction.

        personal: (reviews_per_day, screenshots_per_day) for this actor, or None.
        caps: {"REVIEW": n, "REVIEW_IMAGE": n, "VISUAL_RESEARCH": n}, 0 = no cap.
        Returns (event_id, None) or (None, reason): personal_reviews,
        personal_screenshots, global_reviews, global_screenshots, global_research.
        Failed requests (outcome "error") do not use up a personal allowance.
        """
        caps = caps or {}
        with self.conn() as conn:
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (_LOCK_ADMISSION,))
            used = self._counts(conn, actor_key)
            reason = None
            reviews = route in REVIEW_ROUTES
            if reviews and personal:
                if used["my_reviews"] >= personal[0]:
                    reason = "personal_reviews"
                elif mode == "screenshot" and used["my_screenshots"] >= personal[1]:
                    reason = "personal_screenshots"
            if reason is None and reviews:
                if mode == "screenshot" and 0 < caps.get("REVIEW_IMAGE", 0) <= used["all_screenshots"]:
                    reason = "global_screenshots"
                elif 0 < caps.get("REVIEW", 0) <= used["all_reviews"]:
                    reason = "global_reviews"
            if reason is None and route == "research" and \
                    0 < caps.get("VISUAL_RESEARCH", 0) <= used["all_research"]:
                reason = "global_research"
            if reason:
                return None, reason
            row = conn.execute(
                "INSERT INTO events (user_id, actor, actor_key, route, mode) "
                "VALUES (%s, %s, %s, %s, %s) RETURNING id",
                (user_id, actor, actor_key, route, mode)).fetchone()
        return row["id"], None

    def finish_event(self, event_id, *, outcome, category=None, error_type=None,
                     latency_ms=None, llm_calls=None, tokens=None, cost_usd=None):
        with self.conn() as conn:
            conn.execute("UPDATE events SET outcome = %s, category = %s, error_type = %s, "
                         "latency_ms = %s, llm_calls = %s, tokens = %s, cost_usd = %s "
                         "WHERE id = %s",
                         (outcome, category, error_type, latency_ms, llm_calls, tokens,
                          cost_usd, event_id))

    # ---- retention --------------------------------------------------- #
    def apply_retention(self, *, conversation_days, event_days, sample_days):
        with self.conn() as conn:
            return {
                "conversations": conn.execute(
                    "DELETE FROM conversations WHERE updated_at < now() - make_interval(days => %s)",
                    (conversation_days,)).rowcount,
                "events": conn.execute(
                    "DELETE FROM events WHERE ts < now() - make_interval(days => %s)",
                    (event_days,)).rowcount,
                "question_samples": conn.execute(
                    "DELETE FROM question_samples WHERE created_at < now() - make_interval(days => %s)",
                    (sample_days,)).rowcount,
            }

    # ---- admin metrics ------------------------------------------------ #
    def admin_metrics(self, days):
        """Aggregates for the admin dashboard. No question text except opted-in samples,
        and those without any user identity."""
        since = "now() - make_interval(days => %(days)s)"
        args = {"days": days}
        with self.conn() as conn:
            def one(sql):
                return conn.execute(sql, args).fetchone()

            def rows(sql):
                return [dict(r) for r in conn.execute(sql, args).fetchall()]

            users = one(f"""SELECT count(*) AS total,
                                   count(*) FILTER (WHERE created_at >= {since}) AS new,
                                   count(*) FILTER (WHERE analytics_consent) AS consenting
                            FROM users""")
            activity = one(f"""
                SELECT count(DISTINCT user_id) AS active_users,
                       count(DISTINCT actor_key) FILTER (WHERE actor = 'guest') AS guest_visitor_days,
                       count(*) FILTER (WHERE route IN ('review', 'followup')) AS reviews,
                       count(*) FILTER (WHERE route = 'review' AND mode = 'text') AS text_reviews,
                       count(*) FILTER (WHERE route = 'review' AND mode = 'screenshot') AS screenshot_reviews,
                       count(*) FILTER (WHERE route = 'followup') AS followups,
                       count(*) FILTER (WHERE route = 'research') AS research,
                       count(*) FILTER (WHERE route IN ('review', 'followup') AND actor = 'guest') AS guest_reviews,
                       count(*) FILTER (WHERE outcome = 'error') AS errors,
                       count(*) FILTER (WHERE outcome IS NOT NULL) AS finished,
                       coalesce(sum(cost_usd), 0)::float AS cost_usd,
                       percentile_cont(0.5) WITHIN GROUP (ORDER BY latency_ms)
                           FILTER (WHERE route IN ('review', 'followup') AND outcome <> 'error') AS p50_ms,
                       percentile_cont(0.95) WITHIN GROUP (ORDER BY latency_ms)
                           FILTER (WHERE route IN ('review', 'followup') AND outcome <> 'error') AS p95_ms
                FROM events WHERE ts >= {since}""")
            conversations = one(f"SELECT count(*) AS new FROM conversations WHERE created_at >= {since}")
            daily = rows(f"""
                SELECT day,
                       count(*) FILTER (WHERE route = 'review' AND mode = 'text') AS text,
                       count(*) FILTER (WHERE route = 'review' AND mode = 'screenshot') AS screenshot,
                       count(*) FILTER (WHERE route = 'followup') AS followup,
                       count(*) FILTER (WHERE outcome = 'error') AS errors,
                       coalesce(sum(cost_usd), 0)::float AS cost_usd
                FROM events WHERE ts >= {since} GROUP BY day ORDER BY day""")
            outcomes = rows(f"""SELECT coalesce(outcome, 'in_progress') AS outcome, count(*) AS n
                                FROM events WHERE ts >= {since} AND route IN ('review', 'followup')
                                GROUP BY 1 ORDER BY n DESC""")
            categories = rows(f"""SELECT category, count(*) AS n FROM events
                                  WHERE ts >= {since} AND route IN ('review', 'followup')
                                    AND category IS NOT NULL
                                  GROUP BY category ORDER BY n DESC LIMIT 11""")
            errors = rows(f"""SELECT coalesce(error_type, 'unknown') AS error_type, route,
                                     count(*) AS n, max(ts) AS last_seen
                              FROM events WHERE ts >= {since} AND outcome = 'error'
                              GROUP BY 1, 2 ORDER BY n DESC LIMIT 10""")
            month = one("""SELECT coalesce(sum(cost_usd), 0)::float AS cost_usd FROM events
                           WHERE ts >= date_trunc('month', now() AT TIME ZONE 'utc') AT TIME ZONE 'utc'""")
            today = self._counts(conn, "")
            samples = rows("""SELECT text, category, mode, created_at FROM question_samples
                              ORDER BY created_at DESC LIMIT 25""")
        for row in daily:
            row["day"] = row["day"].isoformat()
        for row in errors:
            row["last_seen"] = row["last_seen"].isoformat()
        for row in samples:
            row["created_at"] = row["created_at"].isoformat()
        return {"days": days, "users": dict(users), "activity": dict(activity),
                "conversations": dict(conversations), "daily": daily, "outcomes": outcomes,
                "categories": categories, "errors": errors,
                "month_cost_usd": month["cost_usd"],
                "today": {"reviews": today["all_reviews"], "screenshots": today["all_screenshots"],
                          "research": today["all_research"]},
                "question_samples": samples}

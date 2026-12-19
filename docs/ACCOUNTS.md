# Accounts, conversations, quotas and the admin dashboard

How sign-in, saved conversations, follow-up questions, usage limits, retention and the
admin dashboard work, and why they were built this way. To set up the accounts
themselves (Neon, Google), see [ACCOUNTS_SETUP.md](ACCOUNTS_SETUP.md). For the score
shown on screenshot reviews, see [UX_SCORE.md](UX_SCORE.md).

Code: `app/accounts.py` (routes), `app/store.py` (all SQL), `app/conversations.py`
(history, titles, research input), `app/api.py` (admission, `/review` for guests),
`app/static/app.js` and `app/static/admin.js` (UI).

---

## 1. Design in one paragraph

Accounts are optional. Without `DATABASE_URL`, `SECRET_KEY` and a Google OAuth client,
the app runs exactly as the guest-only demo did: no sign-in, no history, global caps
kept in Qdrant. With them, it adds Google sign-in (a server-side redirect flow, no
JavaScript SDK), one Postgres database (Neon) for users, conversations and usage
events, per-visitor daily allowances, and a private admin dashboard. The review
pipeline (RAG, LangGraph, verification, visual research) is unchanged. Follow-up
questions reach it as extra context in the same graph.

## 2. Why Neon Postgres and Google OAuth in Flask

| Option | Why not chosen |
|---|---|
| Supabase (Auth and Postgres) | Two systems to integrate. Its browser SDK, or a hand-built PKCE flow, conflicts with the strict CSP. Free projects pause after a week of low activity. |
| Firebase Auth and Firestore | Needs the Firebase JS SDK. A document store makes the admin aggregates hard. |
| Clerk or Auth0 | Adds a vendor, and a database is still needed. |
| Storing users in Qdrant | Not a database: no transactions, joins or aggregates, and a suspended free cluster would lose user data. |

**Chosen: Authlib in Flask, with Neon Postgres (free plan).**
* One new managed service plus one credential.
* Plain SQL with no ORM, so it is portable to any Postgres.
* Preview and production are separate Neon projects, so they share no data or
  credentials ([ACCOUNTS_SETUP.md](ACCOUNTS_SETUP.md)).
* The free plan bills nothing beyond it. It scales to zero after 5 minutes idle, and
  the first query after that takes about 0.5–1 s.

## 3. Sign-in and sessions

```
Browser ──GET /auth/login──> Flask ──302──> accounts.google.com (state, nonce, PKCE S256)
        <──302 /auth/callback?code=… ── Google
        ──GET /auth/callback──> Flask: exchange code, verify ID token (Google JWKS, nonce),
                                require email_verified, upsert user, set session cookie
```

* **Session:** a Flask signed cookie (`pdc_session`) that holds only the user id. It is
  HttpOnly, SameSite=Lax and Secure (unless `SESSION_COOKIE_SECURE=false` for
  localhost), and lasts 30 days. The user is re-read on every request, so deleting an
  account signs it out at once.
* **Cross-site requests:** every state-changing request that carries an `Origin`
  header not matching the app's own origin is refused with 403. The cookie is also
  SameSite=Lax.
* **Redirect target:** `next=` accepts only same-site paths, never an absolute or
  protocol-relative URL.
* **Redirect URI:** `<APP_BASE_URL>/auth/callback`. It must match the Google client
  exactly.
* **Failures:** a forged state, a cancelled consent or an unverified email returns to
  `/?signin=failed`. The log records only the exception type.

## 4. Data model

```
users            id, google_sub (unique), email, name, avatar_url, created_at,
                 last_seen_at, analytics_consent, consent_at
conversations    id, user_id → users (cascade), title, has_screenshot, created_at, updated_at
messages         id, conversation_id → conversations (cascade), user_id, role, kind,
                 content, had_screenshot, result (jsonb: review, score, sources),
                 research (jsonb), screen_description, created_at
events           id, ts, day, user_id → users (set null), actor, actor_key, route, mode,
                 outcome, category, error_type, latency_ms, llm_calls, tokens, cost_usd
question_samples id, user_id → users (cascade), text, category, mode, created_at
schema_version
```

The schema is applied at start-up under an advisory lock, so two workers can't race.
`schema_version` records it.

**Screenshots are never stored.** A screenshot is used in memory for the review it
was sent with. What is kept:
* `had_screenshot`
* a neutral 2–3 sentence `screen_description` that the review model writes (with no
  personal data copied from the image)
* the written review and its score

Follow-ups use the description. To ask about visual detail, the user attaches the
screenshot again. The UI says this next to every screenshot review.

## 5. Isolation

Every conversation and message query in `app/store.py` filters by the signed-in user's
id. A conversation that belongs to someone else returns 404, the same as one that
doesn't exist, so ids can't be probed. Tests: `tests/test_accounts.py` (isolation,
cross-site, admin) and `tests/test_store.py` (against a real Postgres).

## 6. Follow-up questions

The server builds the context from the database. The browser never sends history. A
follow-up gets three things:

* the screen description
* a summary of the first review: its summary, points and UX score
* the last 3 question and answer pairs, each clipped

These go into the graph state as `history`. The triage, generation and verification
prompts receive them as data, never as instructions.

Follow-up answers are short: at most 3 points, and a point can be based on "the earlier
review". The UX Score is computed only for the first screenshot review of a
conversation. Single-turn prompts are byte-identical to before (a test checks this), so
guest reviews and the eval baselines are unaffected.

Visual research runs automatically for the first review of a conversation. For
follow-ups it runs on request ("Find visual examples"). It is derived and run on the
server, at most once per message, and its result is stored with the message.

## 7. Daily allowances and global caps

One table (`events`) drives quotas, the global caps and the admin metrics.

| Who | Reviews per UTC day | Of which with a screenshot | Key |
|---|---|---|---|
| Guest | 2 (`QUOTA_GUEST_REVIEWS`) | 1 (`QUOTA_GUEST_SCREENSHOTS`) | HMAC-SHA256(SECRET_KEY, day:IP), truncated. The IP is never stored, and the key changes daily. |
| Signed-in user | 8 (`QUOTA_USER_REVIEWS`) | 4 (`QUOTA_USER_SCREENSHOTS`) | user id |

* Follow-ups count as reviews. Visual research has no personal allowance, only the
  global cap.
* **Global caps:** the existing `DAILY_LIMIT_REVIEW`, `DAILY_LIMIT_REVIEW_IMAGE` and
  `DAILY_LIMIT_VISUAL_RESEARCH` still apply across everyone. With a database they are
  counted in Postgres instead of Qdrant.
* **Admission** checks and records a request in one transaction under an advisory
  lock, so two parallel requests can't both take the last slot.
* **Errors:** a request that ends in error is marked as such and doesn't count against
  the personal allowance.
* **If the database is unreachable,** admission fails open (logged as
  `usage.unavailable`), as the Qdrant counter did. The OpenAI project's $5 hard limit
  still bounds spend. Conversation routes answer 503 instead.
* **Messages:** a refused request gets a 429 that says which limit was reached and
  when it resets. Guests are invited to sign in for more.

## 8. Retention and deletion

| Data | Kept | Mechanism |
|---|---|---|
| Conversations and their messages | 180 days after the last message (`RETENTION_CONVERSATION_DAYS`) | daily cron `/tasks/retention` |
| Usage events | 180 days (`RETENTION_EVENT_DAYS`) | same |
| Opted-in question samples | 90 days (`RETENTION_QUESTION_SAMPLE_DAYS`) | same; also deleted at once when consent is withdrawn |
| Account | until the user deletes it | "Delete my account" in the account menu |

* **Cron:** `vercel.json` schedules `/tasks/retention` daily. Vercel sends
  `Authorization: Bearer <CRON_SECRET>`. Any other caller gets 404, and the comparison
  is constant-time.
* **Preview:** Vercel runs cron jobs only for production deployments, so the preview
  database isn't cleaned automatically.
* **Deleting an account** removes:
  * the user
  * their conversations, messages and question samples (cascade)
  * the identity on their usage events

  The events themselves stay, with no user id and the actor key `deleted`, so totals
  and costs stay correct.
* **Deleting a conversation** removes it and its messages.

## 9. Consent and the admin dashboard

**Consent.** Collecting question text is opt-in. The account menu has an unchecked
"Help improve the Copilot" box. Using the app never depends on it.
* With consent, the text of a question is stored as a sample, without any user
  identity on the dashboard.
* Without consent, only counts, categories, timings and costs are recorded.
* Screenshots are never collected.
* Turning consent off deletes the user's samples.

**`/admin`** answers 404 to anyone whose verified Google email isn't in
`ADMIN_EMAILS`, so its existence isn't revealed. It shows, for today, 7, 30 or 90 days:

* **Needs attention:** month spend at 80% or more of `MONTHLY_AI_BUDGET_USD`, any global
  cap at 80% or more today, an error rate above 5% (with at least 5 requests), a p95
  review time above 45 s, or no reviews in the period.
* **Tiles:** registered and active users, guest visitor-days, reviews (screenshot, text
  and follow-up), the screenshot share, new conversations, error rate, median and p95
  review time, and estimated AI cost.
* **Meters:** month spend against the budget, and today against each global cap.
* **Charts:** reviews per day (with a table view), what people ask about (the
  knowledge-base category of each answer's main source), outcomes, and errors by type.
* **Samples:** opted-in question samples, without identity.

Costs are estimates from token counts. OpenAI's usage page is authoritative.

## 10. Configuration

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | Neon pooled connection string. Empty = accounts off. |
| `SECRET_KEY` | Signs the session cookie and the guest key. Required with accounts. |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Google OAuth web client |
| `APP_BASE_URL` | Public origin, used to build the redirect URI |
| `ADMIN_EMAILS` | Comma-separated verified Google emails with `/admin` access |
| `SESSION_COOKIE_SECURE` | `true` (default). `false` only for http://localhost. |
| `CRON_SECRET` | Authorizes `/tasks/retention` |
| `QUOTA_*`, `RETENTION_*_DAYS`, `MONTHLY_AI_BUDGET_USD` | See sections 7–9 for the defaults |

`/ready` reports `database: true|false` next to the Qdrant and OpenAI checks.

# Product upgrade plan: accounts, conversations, UX Score, admin

Status: **approved and implemented on branch `product-accounts`; preview deployed, production pending approval.**
Approved changes from the proposal: quotas guest 2/1 and user 8/4, retention 180/180/90 days,
opt-in question collection, stable preview alias `product-design-copilot-preview.vercel.app`.
Implementation differences:
* the schema lives in `app/store.py`, not `app/db/schema.sql`
* the UX Score derives dimension scores from classified problems rather than model-picked numbers ([UX_SCORE.md](UX_SCORE.md))

Current docs: [ACCOUNTS.md](ACCOUNTS.md), [ACCOUNTS_SETUP.md](ACCOUNTS_SETUP.md).
Written 2026-12-19 against branch `ux-multimodal` (abadd23). 128 tests passed at the time.

---

## 1. Where the system is today

| Layer | Today | Matters for this upgrade because |
|---|---|---|
| Hosting | Vercel Hobby, Container runtime, unchanged Dockerfile (gunicorn 2x8) | Long-lived processes. A connection pool and server-side OAuth work as usual. |
| API | Flask, stateless, `create_app()` factory with injected runners | There's no user, session or database yet. The factory is already the test seam. |
| AI | LangGraph: triage, retrieve, generate, verify (3 calls per review); structured review JSON | Follow-ups and the score must fit into this graph, not into a second pipeline. |
| Data | Qdrant Cloud: knowledge base (82 units) and `pdc_usage` daily counters | There's nowhere to keep users or conversations. |
| UI | One page, vanilla JS (no build step), strict CSP (`script-src 'self'`) | Auth has to work without a third-party JS SDK. Otherwise the CSP has to be loosened. |
| Spend guards | Per-IP rate limit, global daily caps, $5/month OpenAI hard limit | With accounts, per-user quotas become possible and spend becomes harder to predict. |
| Privacy | Screenshots stay in memory and are never logged or stored. Logs hold only ids, counts and timings. | The upgrade has to keep this guarantee. |

Note: `origin/main` (production) is two commits behind `ux-multimodal`. The screenshot
review and the editorial layout aren't live yet. The upgrade builds on `ux-multimodal`.

---

## 2. Architecture decision: authentication and database

### Options evaluated

| Option | Auth | Data | Cost | Fit |
|---|---|---|---|---|
| **A. Google OAuth in Flask (Authlib) + Neon Postgres** | Server-side OIDC redirect flow, signed HttpOnly session cookie | Postgres, plain SQL | Free: Google OAuth client $0; Neon Free 1 GB, 100 CU-h/month, no overage billing | **Recommended** |
| B. Supabase (Auth + Postgres) | Managed, Google provider; needs supabase-js in the browser or a hand-built PKCE flow against GoTrue | Postgres | Free, but **the project pauses after ~1 week of low activity** | Two systems to integrate (Auth API + DB). Same pause problem we already work around for Qdrant. |
| C. Firebase Auth + Firestore | Managed; needs the Firebase JS SDK (CSP change, build or CDN) | NoSQL. Admin aggregates need extra code or BigQuery. | Free tier | Weak for analytics queries |
| D. Clerk / Auth0 + any DB | Managed. JS SDK, JWT verification | Separate DB still needed | Free tiers with MAU caps | Adds a vendor without removing the DB decision |
| E. Reuse Qdrant for users and conversations | Still needs auth | Payload-only points | $0, no new service | Not a database. No joins or aggregates, no transactions. A suspended or deleted free cluster would lose user data. Rejected. |

### Recommendation: A

* **Fewest moving parts.** One new managed service (Neon), plus a Google OAuth client
  (a credential, not a service). Everything else stays inside the existing Flask app.
* **No CSP or front-end changes for auth.** Sign-in is a top-level redirect
  (`/auth/login` → Google → `/auth/callback`). Authlib handles `state`, `nonce`, PKCE
  and ID-token verification against Google's JWKS. No JS SDK.
* **Predictable cost.** Neon Free doesn't bill overages. At about 5 KB per stored
  message, 1 GB holds about 200k messages. Neon scales to zero after 5 minutes. The
  first query after that takes roughly 0.5–1 s, which is negligible next to a 5–30 s review.
* **Portable.** Plain Postgres. Moving to Vercel's Neon integration, RDS or Supabase's
  database later means changing a connection string.
* **Neon branches** give the preview deployment its own database. Preview never touches
  production data.

New Python dependencies: `Authlib` (OIDC client) and `psycopg[binary,pool]` (Postgres).
No ORM. A short `app/db/schema.sql` with a `schema_version` table, applied at startup.

### What stays exactly as it is

The RAG pipeline and the knowledge-base collection, visual research, SSRF protection,
the image validation, structured logging, the `/review` and `/visual-research`
contracts (extended, never broken), the Dockerfile and the Vercel Container setup.

---

## 3. Feature design

### 3.1 Screenshot-first experience

* The empty state becomes one large upload surface: "Drop a screenshot of the screen
  you want to improve". It supports drag and drop, paste (Ctrl/Cmd+V anywhere) and a
  **Choose file** button, all of which exist today and get promoted to the primary role.
* After an image is chosen, the surface shows the thumbnail and one optional field:
  "What do you want to improve? (optional)", then **Review screenshot**.
* Secondary entry under the surface: "No screenshot? Ask a text question". This focuses
  the existing composer. Example chips stay, but under the text option.
* Once a conversation has started, the bottom composer handles follow-ups as today.
* Same visual identity (Syne / Space Grotesk, dark surface, lime accent), same tokens
  in `styles.css`. No new framework.

### 3.2 Accounts and conversations

**Signed-in users** get a sidebar (a drawer on mobile) with New review, the list of
conversations (title, date, a screenshot marker) and rename and delete. Delete asks for
confirmation in place, not with a browser dialog.

**Guests** get the current experience: text and screenshot reviews with the UX Score,
nothing stored, and no follow-ups. A quiet line under each review says "Sign in with
Google to save this review and ask follow-up questions." Guest limits are lower (see 3.5).

**Embedded on the portfolio (iframe).** Google refuses sign-in inside frames, and
third-party cookies are blocked there, so the embedded app is guest-only. "Sign in"
opens the full app in a new tab.

**Follow-ups (context design).**
* The server rebuilds context from the database. It never trusts history sent by the
  client. Context is the latest structured review (summary, points, score), a short
  stored **screen description**, and the last 3 question/answer pairs, capped at about
  3k tokens.
* **Screenshots are not stored.** So a screenshot review also produces
  `screen_description`: 2–3 neutral sentences about what the screen shows (layout,
  components, visible states). It contains no personal data copied from the image. It's
  part of the existing generation call, so it adds no extra call. Follow-ups use it.
* The user is told plainly, next to the thumbnail and in the conversation: "Screenshots
  aren't saved. Follow-up questions use the written review and a short description of
  the screen. To ask about visual details later, attach the screenshot again." If the
  tab still holds the image, the composer offers "Include the screenshot again" for the
  next question. That's opt-in, because it costs image tokens and counts toward the
  screenshot quota.
* **Graph change, kept small.** `ReviewState` gets an optional `history` field.
  * Triage gets the history so it can resolve "point 2" or "on mobile", and writes the
    retrieval query from the question in context.
  * Retrieval is unchanged.
  * Generation runs in follow-up mode: the same review schema, limited to 1–3 points,
    with the summary acting as the direct answer. That reuses the renderer, citations and
    verification as they are.
  * Verify gets the history too.
  * Still 3 model calls. Single-turn behaviour stays the same and is checked against the
    existing eval sets (`eval/system_eval.py`).
* Visual research runs automatically after the first review, as today. On follow-ups
  it's a **Find visual examples** button, to keep cost predictable.
* Titles: the first question or the review's first summary sentence, truncated in code.
  No extra model call. Users can rename.

### 3.3 UX Score (screenshot reviews only)

**Rubric (versioned, `rubric_version: 1`).** It's written from the knowledge base and
documented in `docs/UX_SCORE.md` with the KB units behind each dimension:

| Dimension | Assessed from a screenshot | Grounding (KB) |
|---|---|---|
| Clarity and content | labels, CTA wording, terminology, instructions | 02-01, 08-02, 05-01, 01-02 |
| Visual hierarchy and layout | primary action prominence, grouping, density, alignment | 03-06, 08-01, 08-04, 01-08 |
| Accessibility (visible aspects only) | contrast, text size, target size, colour-only meaning | 06-02, 06-03, 06-05, 07-02 |
| Navigation and wayfinding | current location, navigation structure, way back | 02-03, 02-04, 02-05, 07-03 |
| Interaction design | affordances and signifiers, visible states and feedback, error prevention | 03-07, 01-01, 01-05, 04-05 |

Anchors, the same for every dimension:
* 5: no visible issues, follows conventions
* 4: minor polish issues only
* 3: noticeable friction that slows or confuses some users
* 2: problems likely to cause errors or abandonment
* 1: blocks a key task or excludes users

**Rules enforced in schema and code, not only in the prompt:**
* Each dimension is either `assessed` or `not_assessed`, with a reason. A login modal
  has no navigation to judge, so navigation is not assessed there.
* An assessed dimension has an integer score, a confidence level (high, medium or low)
  and 1–3 factors. Each factor names a visible element. Basis is always "observed".
* **The overall score is computed in code**: the mean of the assessed dimensions,
  rounded to the nearest half star. With fewer than 3 assessed dimensions there's no
  overall score ("Not enough visible evidence for an overall score"). Integers per
  dimension and half stars overall avoid unsupported precision.
* Deterministic consistency checks go to the verifier as feedback:
  * a dimension scored 4–5 can't sit next to a high-priority observed problem in that
    dimension
  * a dimension scored 1–2 must have at least one matching point in the review
* The verifier model also checks that every factor is actually visible.
* Keyboard, screen-reader and behaviour aspects of accessibility are **never** scored
  from a screenshot. The breakdown says so.

**Pipeline.** The score is a field of the existing generation call, sent only when a
screenshot is attached and only on the first review of a conversation. The rubric is
static text at the start of the system prompt, so OpenAI prompt caching applies. It
costs about 250 more output tokens, roughly +$0.0004 per screenshot review.

**Presentation.** Stars and "3.5 / 5" sit at the top of the review, labelled **"AI
heuristic estimate, not a validated usability metric"**. A "How this is scored" link
opens the rubric. A disclosure holds the per-dimension stars, factors, confidence and
the dimensions that weren't assessed, with their reasons.

**Measuring consistency.** `eval/score_eval.py` runs N screenshots 3 times each and
reports the per-dimension spread and how often the overall score is stable. Target:
the overall score varies by at most half a star across runs. This needs a small set of
screenshots: 10–15 public UI screenshots, or synthetic screens rendered locally.

### 3.4 Admin dashboard and product analytics

**Access.** Admin users are listed in `ADMIN_EMAILS`, matched against Google's
*verified* email. `/admin` and `/admin/api/*` return **404** to everyone else, so the
dashboard's existence isn't revealed.

**Events, with no content.** One row per review, follow-up or research request:
* time
* user id, or `guest`
* mode: text, screenshot or follow-up
* outcome: completed, clarification, rejected or error
* error type
* category: the KB category of the top cited unit. This uses the knowledge base's 11
  categories and is better than today's 3-keyword detector.
* latency
* model calls, tokens, estimated cost

The cost figure already exists in `RequestMetrics`.

**Dashboard.** Server-rendered page, CSS and inline SVG charts, no chart library, so
the CSP stays unchanged. Windows of 7, 30 or 90 days:
* registered users and new sign-ups
* daily, weekly and monthly active users
* conversations
* reviews per day, split into text, screenshot and follow-up, and guest vs signed-in
* top question categories
* cost per day and per review
* p50/p95 latency
* error rate by type
* today's budget use

**Question text (optional, consent-based).**
* Off by default.
* In the account menu: "Help improve the Copilot: allow the product owner to read my
  questions (not screenshots) to improve answers. Questions are kept 90 days and
  deleted when you turn this off."
* Only questions asked while consent is on go into `question_samples`.
* Withdrawing consent deletes them.
* The admin view shows them without user identity.

### 3.5 Isolation, quotas, retention, deletion

* **Isolation.** Every conversation query goes through one data-access module that
  takes `user_id` as a required argument and always filters on it. Requests for
  someone else's conversation return 404. Tests cover listing, reading, renaming,
  deleting and continuing another user's conversation, plus guest and non-admin access
  to admin routes. (Postgres RLS was considered. With one server-side DB role it adds
  complexity without a real second line of defence.)
* **Sessions.**
  * Flask signed session cookie: `HttpOnly`, `Secure`, `SameSite=Lax`, 30 days.
  * `SECRET_KEY` comes from the environment.
  * Requests that change state also require a same-origin `Origin` header (CSRF defence
    in depth).
  * Only accounts with `email_verified` are accepted.
* **Quotas (proposed defaults, configurable).**
  * Guests: 3 reviews per day per IP, at most 1 with a screenshot.
  * Signed-in users: 15 per day, at most 8 with a screenshot.
  * Global daily caps and the OpenAI hard limit stay on top.
  * The global counters move from Qdrant `pdc_usage` to Postgres, which is one less
    special use of the vector store.
* **Retention (proposed).**
  * Conversations: deleted 180 days after their last activity.
  * Event rows: 180 days.
  * Consented question samples: 90 days.
  * A daily Vercel cron calls `/tasks/retention`, authorized with `CRON_SECRET`
    (Hobby allows daily crons).
* **Deletion.**
  * Deleting a conversation is immediate and cascades to its messages.
  * **Delete my account** removes the user, conversations, messages and question
    samples. Their event rows keep only anonymous counts (`user_id` set to NULL).
* **Privacy notice** at `/privacy`: what is stored, what isn't (screenshots), retention
  periods, how to delete.

---

## 4. Data model (Postgres)

```
users(id uuid pk, google_sub text unique, email, name, avatar_url,
      created_at, last_seen_at, analytics_consent bool, consent_at)
conversations(id uuid pk, user_id fk -> users ON DELETE CASCADE, title,
              created_at, updated_at, has_screenshot bool)
messages(id uuid pk, conversation_id fk ON DELETE CASCADE, user_id,
         role ('user'|'assistant'), kind ('review'|'followup'|'clarification'|'rejected'),
         content text, review jsonb, score jsonb, sources jsonb, research jsonb,
         screen_description text, had_screenshot bool, created_at)
events(id bigserial, ts, user_id fk ON DELETE SET NULL, actor ('guest'|'user'),
       route, mode, outcome, category, error_type, latency_ms, llm_calls,
       tokens, cost_usd)
question_samples(id, user_id fk ON DELETE CASCADE, text, category, created_at)
```

## 5. API additions (existing routes unchanged for guests)

```
GET  /auth/login, /auth/callback      Google OIDC redirect flow
POST /auth/logout
GET  /me                              {user | null, quotas, consent}
PATCH /me                             consent on/off
DELETE /me                            delete account and data
GET  /conversations                   own conversations only
POST /conversations                   {query, image?} -> first review (+score)
GET  /conversations/<id>              messages
PATCH /conversations/<id>             rename
DELETE /conversations/<id>
POST /conversations/<id>/messages     {query, image?} -> follow-up
POST /review, /visual-research        unchanged (guests; signed-in UI uses the above)
GET  /admin, /admin/api/metrics       admin only (404 otherwise)
GET  /tasks/retention                 cron only (CRON_SECRET)
```

## 6. Delivery plan

Each phase ends with passing tests and a commit on a feature branch
(`product-accounts`, from `ux-multimodal`).

| # | Phase | Main work | Verification |
|---|---|---|---|
| 0 | Setup (owner) | Google Cloud OAuth client; Neon project with `main` and `preview` branches; env vars | `/ready` reports `db: true` |
| 1 | Data and auth | schema, DB pool, Authlib login, sessions, `/me`, CSRF check, privacy page | unit tests with a fake OIDC provider; isolation tests |
| 2 | Conversations and follow-ups | conversation API, `history` in the graph, screen description, quotas in Postgres | graph tests; `eval/system_eval.py` shows no single-turn regression |
| 3 | UX Score | rubric doc, schema, code-computed overall, consistency checks | unit tests; `eval/score_eval.py` stability run |
| 4 | Screenshot-first UI | upload surface, sidebar, auth menu, score card, follow-up UX, limits messaging | browser run (desktop and mobile widths); keyboard and screen-reader pass |
| 5 | Admin and retention | events, dashboard, consent, retention cron, account deletion | admin authorization tests; retention tests |
| 6 | Docs and preview | ARCHITECTURE, DEPLOYMENT, RUNBOOK, UX_SCORE, privacy | **preview deployment** on a stable alias (for example `pdc-preview.vercel.app`, no DNS change) with the Neon `preview` branch; end-to-end checklist |
| 7 | Production | only after your approval of the preview | promote, smoke test, rollback plan documented |

## 7. Cost outlook

| Item | Monthly |
|---|---|
| Vercel Hobby, Neon Free, Google OAuth, Qdrant Free | $0 |
| OpenAI | bounded by the hard limit (today $5) |

Approximate cost per request at today's measured rates:
* text review: $0.003
* screenshot review with score: about $0.007
* follow-up: about $0.003 ($0.006 with the screenshot re-attached)
* visual research: $0.003

Note: the Vercel Hobby plan is for non-commercial use, which covers a portfolio
product. Charging users would require Vercel Pro.

## 8. Decisions needed before implementation

1. Approve the stack: **Neon Postgres (free) and a Google OAuth client**. Both need
   your accounts, and you create the OAuth client.
2. Quotas: guest and signed-in defaults (section 3.5), and whether the $5/month OpenAI
   hard limit stays or is raised for real users.
3. Retention periods (180 days for conversations and events, 90 days for question samples).
4. Question collection: ship the opt-in consent feature, or leave question text out
   entirely (analytics then use categories only).
5. Preview URL: a `*.vercel.app` alias (no DNS change) or `preview.copilot.michaelsheinberg.com`
   (one more Cloudflare CNAME).

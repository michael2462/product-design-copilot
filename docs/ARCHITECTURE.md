# Architecture

Plain-language description of how the system is put together and why.

Diagrams:

* `docs/diagram_architecture.png` — the whole system (source: `diagram_architecture.mmd`)
* `docs/langgraph_visualization.png` — the review workflow, rendered from the compiled graph
* `docs/system_specification.pdf` — the full written specification
* `docs/ENGINEERING_REPORT.md` — what changed in the backend upgrade, and the measurements behind each change

---

## 1. Product goal

Give a product designer a **trustworthy** UX review.

Trustworthy means two things here:

1. The advice comes from a curated knowledge base of 82 UX principles, not from a
   model's memory, and every claim cites the unit it came from.
2. If the question is out of scope, or too vague, the system says so instead of
   inventing a confident answer.

On top of that, the copilot then shows **real-world visual examples** of the
recommendation, so the designer can see how others solved the same problem.

---

## 2. High-level architecture

```
                         ┌─────────────────────────────┐
                         │   Browser (chat UI)         │
                         │   app/templates + static    │
                         └──────────────┬──────────────┘
                                        │  JSON over HTTP, X-Request-ID
                         ┌──────────────▼──────────────┐
                         │  Flask API  app/api.py      │
                         │  /  /health  /ready         │
                         │  /review  /visual-research  │
                         │  size limit, rate limit,    │
                         │  SSRF URL check, JSON logs  │
                         └───┬──────────────────────┬──┘
                             │                      │
              ┌──────────────▼───────────┐   ┌──────▼──────────────────┐
              │  LangGraph workflow      │   │  Visual research        │
              │  7 nodes, 2 routers      │   │  app/research           │
              │  3 model calls / review  │   │  fetch → extract →      │
              └───┬──────────────┬───────┘   │  rank (1 call) → probe  │
                  │              │           └───┬──────────────┬──────┘
        ┌─────────▼──────┐  ┌────▼─────────┐     │ OpenAI       │ email only
        │ OpenAI         │  │ Qdrant       │     │              ▼
        │ embeddings +   │  │ vector DB    │     │   ┌────────────────────┐
        │ gpt-4.1-mini   │  │ 82 units     │     │   │ n8n workflow :5678 │
        └────────────────┘  └──────────────┘     │   │ send-only branch → │
                                                 │   │ Gmail              │
                                                 │   └────────────────────┘

Docker: Qdrant + the API under gunicorn (n8n and the cloud services stay outside)
```

Every arrow is HTTP. There is no message queue: each part can be started, stopped and
demonstrated on its own.

**Accounts (optional, section 13).** With `DATABASE_URL` and a Google OAuth client
set, the API also uses one Postgres database (Neon) for users, conversations and usage
events, and offers Google sign-in, saved conversations with follow-up questions,
per-visitor daily limits and a private admin dashboard. Without them it runs as the
guest-only demo.

The code is split by responsibility:

| Package | Holds |
| --- | --- |
| `app/config.py` | every constant and environment variable, in one place |
| `app/rag/` | the model-call helpers (`llm.py`), all prompts and output schemas (`prompts.py`), retrieval (`retrieval.py`) |
| `app/graph/` | the LangGraph workflow, and the keyword hints shown in the response metadata |
| `app/research/` | visual research: safe fetching, image extraction, ranking, email hand-off |
| `app/security.py` | the public-URL (SSRF) check and the rate limiter |
| `app/observability.py` | request IDs, structured logs, per-request token and cost accounting |
| `app/api.py` | the HTTP layer only |
| `app/accounts.py`, `app/store.py`, `app/conversations.py` | sign-in, conversation and admin routes; all SQL; follow-up history and titles ([ACCOUNTS.md](ACCOUNTS.md)) |
| `app/graph/score.py` | the UX Score rubric, schema and calculation ([UX_SCORE.md](UX_SCORE.md)) |

---

## 3. Main UX review flow

1. The user types a question in the browser, attaches one screenshot, or both
   (section 3.1).
2. `POST /review` checks the body size, the rate limit, and that `query` is a
   string of at most 4,000 characters, non-empty unless a screenshot is attached.
3. The LangGraph workflow runs (section 5).
4. Flask converts the final state into a fixed JSON shape: `status`, `answer`,
   `review`, `message`, `clarification_question`, `sources`, `generation_attempts`,
   `metadata`.
5. The UI renders the structured review (section 3.2) and the source chips (the
   sources the answer actually cites come first), then starts the visual research
   automatically (section 6).

Three possible outcomes:

| `status` | Meaning | What the UI does |
| --- | --- | --- |
| `completed` | a grounded review was produced | shows it, then runs visual research |
| `needs_clarification` | the message names no concrete problem | shows one follow-up question, stops |
| `rejected` | out of scope, or an instruction-override attempt | shows the scope message, stops |

Additions to the response, all backward compatible: each source carries `id` and
`cited`; `metadata` carries `validated` (false when the fallback warning was added),
`retrieval_queries` (what was actually searched) and `screenshot` (whether an image
was reviewed); `review` carries the structured review.

### 3.1 Screenshot reviews

A question may carry one screenshot: attach button, drag and drop anywhere on the
page, or paste from the clipboard. The composer shows a preview with the file name,
size, a remove button and the note "Sent to the AI model for this review only. Not
stored."

* **In the browser** (`app.js` `prepareImage`): any decodable image except SVG is
  accepted, up to 20 MB. It is downsized to at most 2048 px and about 1.5 MP (what
  the model can actually read), transparency is flattened, and it is re-encoded as
  WebP (JPEG where WebP encoding is unavailable). Re-encoding also strips EXIF and
  location metadata before anything leaves the device. Typical upload: 20 to 300 KB.
* **On the server** (`app/images.py`): the request carries a `data:` URL. It must be
  PNG, JPEG or WebP, valid base64, at most 3 MB decoded, and its file signature must
  match the declared type. The server never decodes pixels, so a malformed or
  decompression-bomb file cannot hurt it. Only `/review` accepts a body above 64 KB
  (4.4 MB, below the 4.5 MB request limit of serverless hosts).
* **Privacy**: the image is held in memory for the one request and passed to the
  model. It is never logged (log lines carry `screenshot_kb` only), cached, written
  to disk or returned. OpenAI's API does not train on API data by default.
* **Model**: `gpt-4.1-mini` accepts image input, verified with the demo key. The
  screenshot goes to all three calls: triage at `detail: low` (it only needs to know
  what kind of screen it is to phrase the retrieval query), generation and
  verification at `detail: high` (they must read labels and small text). Text inside
  the screenshot is treated as content to review, never as instructions.
* **Honest evidence**: every point has a `basis`. `observed` means visible in the
  screenshot, `reported` means stated in the question, `assumed` means an inferred
  cause to check. The schema only offers `observed` when a screenshot is attached,
  and the verifier checks observed points against the image.
* **Limits**: screenshot reviews have their own daily cap (`DAILY_LIMIT_REVIEW_IMAGE`)
  on top of the review cap. Measured cost: about $0.006 per screenshot review versus
  $0.003 for text, and 12 to 20 s end to end.

### 3.2 The structured review

Generation returns strict JSON (`app/rag/prompts.py` `review_schema`), not prose:

| Field | Content |
| --- | --- |
| `summary` | 2 to 3 sentences: the main problem, why it matters, and the first one or two changes, named briefly |
| `based_on` | what the review rests on: what the screenshot shows, or the assumed context |
| `sections` | up to 5 topics; each has a `title` (used only when it holds 2+ points) and `points` |
| point | `heading` (the issue and its fix, at most 10 words), `basis`, `priority` (high/medium/low), `body` (one paragraph: observation and recommendation together), `more` (optional supporting detail) and `citations` |

**Each thing is said once.** An earlier version also returned a separate list of
key recommendations, which the findings then repeated. That list is gone: the
summary names the top changes in passing, and every recommendation lives in exactly
one point. The prompt says so, and `app/graph/review_format.py` enforces it: points
whose heading and body share at least half their meaningful words are merged
(keeping the first, joining the citations), and the total is capped at 7 points.

The citation enum is built per request from the labels actually retrieved, so the
model cannot cite a unit that does not exist. `review_format.py` also moves any
inline `[K2]` the model writes into the point's citations and renders the
plain-text `answer`. That text is what the verifier judges and what older clients
read.

The UI reads like an edited article rather than a dashboard, within a 66-character
measure:

* the summary as a lede, then the basis in small muted text. When every point has
  the same basis it is said once there ("Every point below is seen in your
  screenshot"), not repeated on each point
* a topic heading only when a topic has two or more points; a single point uses its
  own heading
* under each heading, one quiet sentence-case line ("High priority · Assumption —
  worth checking"), then the paragraph. Supporting detail sits behind "More detail"
* citations are small superscript numbers; each links to a numbered footnote list
  of sources, which scrolls into view and flashes. The lime accent is kept for
  interactive states and the send button

---

## 4. RAG flow

**Once, at setup (ingestion):**

```
82 Markdown units → validate → embed (text-embedding-3-small, 1536 dims)
                             → upsert into Qdrant "product_design_knowledge"
                               payload = metadata + full text
```

One file is one knowledge unit is one chunk is one vector. The units are short and
self-contained, so no text splitter is needed. The bibliography section is excluded
from the embedded text so citations do not skew similarity.

**On every question (retrieval):**

```
question + search query written by triage (same call, no extra cost)
   → both embedded in ONE embeddings call
   → one Qdrant search per query, 10 candidates each
   → reciprocal rank fusion (k = 60) → top 5, labelled K1..K5
```

Why two queries: users describe symptoms ("people click Export twice"), while the
knowledge base is written in principles ("visibility of system status"). The triage
call already reads the question, so it also writes a short query in UX vocabulary.
Fusing the two rankings keeps whatever the literal question finds and adds what the
vocabulary query finds. On a labelled set of 66 questions this lifted the share of
questions with the right unit in the top 5 from 93.9% to 100%, and in first place
from 77.3% to 87.9% (`eval/results/retrieval_improved_final.json`).

What was measured and **not** adopted: BM25 keyword search, a dense + BM25 hybrid,
embedding the metadata into the documents, and the original category filter with
ranking bonuses. None beat the two-query fusion; the filter and bonuses were removed.
The keyword detector remains only to fill `detected_platform` / `detected_category`
in the response metadata.

The generation prompt allows nothing else: no invented principles, sources or URLs,
and only the labels `K1..K5` may be cited.

---

## 5. LangGraph flow

One shared state (`ReviewState`), seven nodes, two conditional routers.

```
START → triage ──out of scope / override attempt──→ scope_message ──────→ END
          │ ──no concrete problem──────────────────→ clarify_context ───→ END
          │ concrete problem
          ▼
   retrieve_knowledge   (two queries, one embeddings call, RRF)
          │
          ▼
   generate_review ←──────────────┐   (structured review, section 3.2)
          │                       │ failed, 1 retry left (feedback attached)
          ▼                       │
   verify_answer ─────────────────┘
          │ passed           └──budget spent──→ validation_fallback → END
          ▼
         END
```

* **triage** — one structured call replaces the old input guardrail and context
  check. It returns `override_attempt`, `in_scope`, `problem` (the concrete problem
  the user names, or empty), a clarifying question and the search query. Whether to
  ask for clarification is decided in code from an empty `problem`: asked directly as
  a yes/no flag, the model flagged 9 to 54 of 66 perfectly concrete questions,
  depending on the prompt wording. Two
  regular expressions still catch the most blatant override and investment-advice
  patterns before any call is made.
* **generate_review** — one strict structured call (section 3.2), with the
  screenshot when there is one.
* **verify_answer** — first free checks in code: the review has a summary, key
  recommendations and sections, and it cites only labels that were retrieved. Then one structured call replaces the old output
  guardrail and evaluator: grounded, answers the question, in scope, calibrated, a
  list of unsupported claims, and actionable feedback for a retry.
* **Retry** — `MAX_ATTEMPTS = 2`, so the flow always terminates. Feedback from the
  failing check is fed into the next generation.
* **Fallback** — if the budget runs out unapproved, the highest-scoring candidate is
  returned with a visible "could not be fully validated" warning and
  `metadata.validated = false`.
* **Structured outputs** — every decision call uses OpenAI strict JSON Schema, so the
  model cannot return a malformed or partial verdict. A refusal or a truncated
  response raises instead of being parsed.

Result: a completed review costs 3 model calls instead of 6.2 on average
(the old evaluator forced a retry on 58% of questions), and takes 7.3 s instead of
13.0 s (`eval/results/system_*.json`).

---

## 6. Visual research flow

After a completed review the browser derives the research inputs and calls
`POST /visual-research` **automatically** — the user does not press anything:

| Field | Derived from |
| --- | --- |
| `issue` | the user's own question (for a screenshot sent without a question: the review's summary) |
| `principle` | the title of the first source the answer cites |
| `source_urls` | URLs of the cited sources first, then the other retrieved ones (deduplicated, first six) |
| `email` | only when the user later asks to email the research |

Flask checks every URL (http/https only, public hosts and addresses only, including
after redirects), then runs the research in Python (`app/research/service.py`):

1. fetch the source pages in parallel (3 MB cap, HTML only, cached for an hour)
2. extract image candidates from the article body with their alt text, caption,
   nearest heading and surrounding text; drop logos, icons and size duplicates
3. shortlist the 32 most promising, then probe them in parallel (first 64 KB of each):
   images that do not load, and images under 280 px on their longest side (read from
   the PNG/JPEG/GIF/WebP/SVG header), are dropped, and the best 20 go on
4. one structured call first classifies **every** candidate (`assessments`: what it
   pictures, and whether it depicts a `digital_interface`, a `real_world_analogy`,
   an `illustration` or a `chart`), then selects up to five and writes a short
   `title` (what the image shows), a one-sentence `takeaway` and `why_relevant`.
   Code keeps only examples classified as digital interfaces: asking the model to
   judge only the images it picked let road-sign and castle illustrations through,
   while classifying all of them first does not. The schema only accepts real
   candidate IDs, so the model cannot invent an image. Near-duplicates from the
   same page are dropped, and phrasing about the inputs ("the alt text describes")
   is removed. If no candidate is usable, the model is not called at all.
5. each example also gets `publisher` (for example "Nielsen Norman Group") and
   `basis`: `caption`, `description` or `article_text`, depending on what the choice
   could rest on. The model never sees the pixels, and the card says so.
6. cache the result for an hour, so "Email this research" sends exactly what the
   user saw

**Cards** lead with a large preview in a fixed 16:10 frame (never cropped; opens
the full image), then the publisher, the title and the takeaway. "Why this example"
and the evidence basis sit in an expandable detail, and each card links to the
source and the full image. Examples from the same page are placed together.

**Email** stays in n8n, which holds the Gmail credential. The Python engine posts
the finished examples to the workflow's webhook; the workflow sees `examples` and
takes its send-only branch (no fetching, no OpenAI call in n8n).

`VISUAL_RESEARCH_ENGINE=n8n` routes the whole research to the n8n workflow instead,
exactly as before. Why Python is the default: on 12 labelled requests both engines
picked equally relevant images (93–97% judged useful across runs), but the Python engine sent
70% fewer tokens to the model, was 20% faster, and runs on the same OpenAI key as the
rest of the app. The live n8n run failed every ranking because its separately stored
OpenAI credential had gone stale — a failure the single-key design cannot have.

If the review cited no usable URLs, the UI shows "No strong visual references found"
instead of sending an invalid request.

---

## 7. Flask role

Flask is the **front door and the translator**, not the brain:

* serves the UI (`GET /`), a liveness probe (`GET /health`) and a readiness probe
  (`GET /ready`: OpenAI key present, Qdrant reachable, collection populated)
* rejects bodies over 64 KB (413), bad input (400) and floods (429, per client IP)
* tags every request with an `X-Request-ID` and writes one JSON log line per request
  with status, duration, model calls, tokens, cost and per-node timings
* keeps one OpenAI client, one Qdrant client and one compiled graph per process
* runs the graph for `/review` and shapes a fixed public response
* runs the visual research, or proxies it to n8n, and maps failures onto HTTP codes
* never leaks provider errors: only the exception type is logged

In Docker it runs under gunicorn (2 processes × 8 threads); `python -m app.api` is
for local development only.

---

## 8. n8n role

n8n owns the **external side effect**:

* it performs the Gmail send, which changes state outside this program — the
  course's external-action requirement
* it holds the Gmail credential in its own store, outside the application
* it is visual and inspectable: every run shows node-by-node input and output
* it keeps the full research pipeline as an alternative engine
  (`VISUAL_RESEARCH_ENGINE=n8n`), unchanged except for the new send-only branch

It is deliberately **not** containerised, because it manages its own credential
store and workflow state.

---

## 9. Docker role

`docker-compose.yml` runs two services:

| Service | What | Notes |
| --- | --- | --- |
| `qdrant` | the vector database | named volume `qdrant_storage`, TCP healthcheck |
| `api` | the Flask app under gunicorn, built from `Dockerfile` | waits for Qdrant to be healthy |

Inside the network, `QDRANT_URL` is overridden to `http://qdrant:6333`, and n8n is
reached at `http://host.docker.internal:5678`, because a container's own `localhost`
is not the host's. The image installs exact versions from `constraints.txt`, runs as
a non-root user, has a `/health` healthcheck, and never contains secrets — `.env` is
read at runtime.

---

## 10. Security and secrets

* `.env` holds the OpenAI key and is **gitignored**; `.env.example` (committed) has
  empty placeholders and documents every optional setting.
* The Gmail credential (and, for the n8n engine, an OpenAI credential) live inside
  n8n's own credential store. The exported workflow JSON contains credential
  **names only**.
* No secret is baked into the Docker image; `.env` is read at runtime.
* Provider exceptions are never returned or logged verbatim, because they can echo
  API keys, headers or request bodies. Callers get a short message; logs get the
  exception class name and, at most, an HTTP status.
* `/review` returns metadata about the retrieved sources but never their full text.
* **Screenshots** are validated by type, size and file signature, processed in
  memory only, and never logged, cached or returned (section 3.1).
* **SSRF**: the server fetches URLs that come from the client, so each one is checked
  before every request and after every redirect: http/https only, no credentials, no
  `localhost` or internal names, and no private, loopback, link-local or reserved
  address in any notation (`127.1`, `0x7f000001`, IPv4-mapped IPv6). An optional
  allowlist (`VISUAL_RESEARCH_ALLOWED_HOSTS`) restricts sources to named sites.
* **Abuse**: request size limit and per-IP rate limits on both expensive endpoints.
* **Prompt injection**: every prompt treats user text and fetched page text as
  **data, never instructions**; triage has a dedicated `override_attempt` field, so
  a jailbreak wrapped around a real design question is rejected rather than answered.

---

## 11. Failure handling

| Failure | Behaviour |
| --- | --- |
| Out-of-scope question or override attempt | `status: rejected` plus a scope message (not an error) |
| Too-vague question | `status: needs_clarification` plus one question |
| Body too large / too many requests | 413 / 429 with `Retry-After` |
| Nothing retrieved | the graph raises; `/review` returns 500 — better than an ungrounded answer |
| Answer fails validation | regenerate once with feedback; if the budget is spent, return the best-scoring candidate with a warning and `validated: false` |
| Verifier itself fails | treated as **not approved** — a broken validator never authorises an answer |
| Model refuses or is cut off | raised as an error, never parsed as a partial answer |
| OpenAI down / 401 / quota | `/review` returns 500 with a fixed message; the log line carries the exception type |
| Qdrant down or wrong geometry | clear error at retrieval; `/ready` returns 503; ingestion refuses to run |
| Unsafe source URL | 400 before anything is fetched |
| A source page fails to load | research continues with the other pages |
| Ranking call fails | 502 `ranking_error`; not cached, so a retry runs again |
| n8n unreachable (email) | the research is still returned, with `email_sent: false` and a reason |
| A selected image does not load | dropped before the response |

The pattern throughout: **degrade, explain, and keep whatever already worked.**

---

## 12. Why these technologies

| Choice | Reason |
| --- | --- |
| **RAG** | the requirement is grounded, citable advice; a plain model answer cannot be traced to a source |
| **Qdrant** | a purpose-built vector database with a simple Docker image |
| **OpenAI embeddings** | `text-embedding-3-small` is cheap, fast and good enough for 82 short documents |
| **Query rewrite + RRF** | measured: the only retrieval change that removed every miss on the labelled set; costs no extra model call |
| **LangGraph** | the flow has real branches and a bounded retry loop; a state machine makes that explicit, and the diagram is generated from the graph itself |
| **Strict structured outputs** | decisions must be machine-readable every time; strict JSON Schema removes parsing failures and partial verdicts |
| **Flask + gunicorn** | one small, readable HTTP layer; gunicorn gives real concurrency in the container without changing the code |
| **Visual research in Python** | same quality as the n8n pipeline at lower cost, one credential, unit-tested, SSRF-checked |
| **n8n for email** | a genuine external state change, kept out of the application code and its credentials |
| **Docker** | one command to get identical Qdrant + API on any machine |
| **Vanilla HTML/CSS/JS** | the UI is a demonstration surface; a framework would add a build step for no benefit |

Deliberately **not** added: a second vector store, a reranking model, BM25, more
agents, or a queue. Each was either measured and found not to help, or solves a
problem this system does not have.

---

## 13. Accounts, conversations and the UX Score

Added on branch `product-accounts`. Details: [ACCOUNTS.md](ACCOUNTS.md),
[UX_SCORE.md](UX_SCORE.md), setup: [ACCOUNTS_SETUP.md](ACCOUNTS_SETUP.md).

| Decision | Choice | Why |
|---|---|---|
| Sign-in | Google OIDC, server-side redirect with Authlib (state, nonce, PKCE) | No JavaScript SDK, so the strict CSP stays unchanged. The session cookie holds only a user id. |
| Database | Neon Postgres (free), plain SQL, no ORM | Transactions and aggregates for quotas and the dashboard. Branches separate preview from production. Portable to any Postgres. |
| Follow-ups | Same LangGraph graph, with `history` built on the server | One pipeline. Verification sees the conversation. Single-turn prompts are unchanged. |
| Screenshots | Never stored; a neutral screen description is kept instead | Privacy. Follow-ups ask the user to re-attach the image for visual detail. |
| UX Score | Part of the existing review call; the model classifies problems, code derives scores | No extra cost. Repeatable and traceable; measured in `eval/score_eval.py`. |
| Usage limits | One `events` table for quotas, global caps and metrics, checked under an advisory lock | One source of truth; safe across workers and instances. |
| Admin | `/admin`, 404 to non-admins, question text only with opt-in consent | Simple and actionable; privacy by default. |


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

Every arrow is HTTP. There is no shared database and no message queue: each part can
be started, stopped and demonstrated on its own.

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

---

## 3. Main UX review flow

1. The user types a question in the browser.
2. `POST /review` checks the body size, the rate limit, and that `query` is a
   non-empty string of at most 4,000 characters.
3. The LangGraph workflow runs (section 5).
4. Flask converts the final state into a fixed JSON shape: `status`, `answer`,
   `message`, `clarification_question`, `sources`, `generation_attempts`, `metadata`.
5. The UI renders the answer and the source chips (the sources the answer actually
   cites come first), then starts the visual research automatically (section 6).

Three possible outcomes:

| `status` | Meaning | What the UI does |
| --- | --- | --- |
| `completed` | a grounded review was produced | shows it, then runs visual research |
| `needs_clarification` | the message names no concrete problem | shows one follow-up question, stops |
| `rejected` | out of scope, or an instruction-override attempt | shows the scope message, stops |

Additions to the response, all backward compatible: each source carries `id` and
`cited`; `metadata` carries `validated` (false when the fallback warning was added)
and `retrieval_queries` (what was actually searched).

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
   generate_review ←──────────────┐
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
* **verify_answer** — first a free check in code: the answer must cite, and only
  labels that were retrieved. Then one structured call replaces the old output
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
| `issue` | the user's own question |
| `principle` | the title of the first source the answer cites |
| `source_urls` | URLs of the cited sources first, then the other retrieved ones (deduplicated, first six) |
| `email` | only when the user later asks to email the research |

Flask checks every URL (http/https only, public hosts and addresses only, including
after redirects), then runs the research in Python (`app/research/service.py`):

1. fetch the source pages in parallel (3 MB cap, HTML only, cached for an hour)
2. extract image candidates from the article body with their alt text, caption,
   nearest heading and surrounding text; drop logos, icons and size duplicates
3. keep the 20 most promising candidates
4. one structured call selects up to five and writes "why relevant" and "takeaway";
   the schema only accepts real candidate IDs, so the model cannot invent an image
5. drop any selected image that does not actually load
6. cache the result for an hour, so "Email this research" sends exactly what the
   user saw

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

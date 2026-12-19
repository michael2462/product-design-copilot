# Code Guide

A plain-English tour of the code. Read this first if you are opening the repository
for the first time, or if you need to explain the project out loud.

If you only remember one sentence: **the app answers UX questions using only a
curated knowledge base, and every answer must cite the sources it used.**

---

## A. Folder structure

```
.
├── app/                     the running application
│   ├── api.py               Flask API: /, /health, /ready, /review, /visual-research
│   ├── config.py            every constant and environment variable
│   ├── security.py          public-URL (SSRF) check, rate limiter
│   ├── observability.py     request IDs, JSON logs, token and cost accounting
│   ├── rag/                 the review's building blocks
│   │   ├── llm.py           model-call helpers: text, strict structured output
│   │   ├── prompts.py       every prompt and JSON schema of the review flow
│   │   └── retrieval.py     embed, search Qdrant, reciprocal rank fusion
│   ├── graph/               the UX review "brain"
│   │   ├── product_design_graph.py   LangGraph state machine (7 nodes, 2 routers)
│   │   ├── retrieval_metadata.py     keyword hints for the response metadata
│   │   ├── GUARDRAILS.md             design notes on the guardrails
│   │   └── METADATA_RETRIEVAL.md     retrieval design and measurements
│   ├── research/            visual research
│   │   ├── fetch.py         safe page and image fetching, caches
│   │   ├── extract.py       image candidates from HTML
│   │   └── service.py       shortlist, rank, email hand-off
│   ├── templates/           index.html  (the chat UI page)
│   └── static/              styles.css + app.js  (the chat UI code)
├── knowledge-base/          82 Markdown UX knowledge units, in 11 categories
├── tests/                   offline unit and integration tests (fake clients)
├── eval/                    evaluation harness, labelled datasets, results
├── scripts/                 ingestion, CLIs, legacy and live tests, exporters
├── n8n/                     exported visual-research workflow (JSON)
├── docs/                    diagrams, specification, these guides, engineering report
├── Dockerfile               image for the API (gunicorn)
├── docker-compose.yml       Qdrant + API together
├── requirements.txt         Python dependencies (compatible ranges)
├── constraints.txt          the exact versions tested
└── .env.example             template for your secrets file
```

**Note on the frontend folders.** The UI lives in `app/templates/` and
`app/static/`, **not** in a top-level `templates/` and `static/`. That is because
`app/api.py` creates Flask with `Flask(__name__)`, which makes the `app` package the
root for templates and static files. It also means `COPY app/ ./app/` in the
Dockerfile picks the UI up automatically.

**Note on two file names.** `scripts/test_retrieval.py` and
`scripts/test_rag_answer.py` used to be production code that the application
imported. That logic now lives in `app/rag/`. The two scripts remain as command-line
tools and still export their old names (`retrieve_units`, `PROJECT_ROOT`,
`LLM_MODEL`, `SYSTEM_INSTRUCTION`, `build_context`), so anything that imported them
keeps working.

---

## B. Important files

### `app/api.py`
* **Purpose** — the only HTTP entry point. Checks size, rate and input, runs the
  graph or the visual research, and shapes the JSON response.
* **Input** — HTTP requests.
* **Output** — JSON, plus the HTML page on `GET /`.
* **Depends on** — Flask, the graph, `app/research`, `app/security.py`,
  `app/observability.py`.
* **When it runs** — whenever the server is up: gunicorn in Docker,
  `python -m app.api` for local development.
* **Contains no business logic.** `create_app(review_runner=..., research_runner=...)`
  accepts replacements for the two expensive operations, which is how the tests run
  the real HTTP layer without network calls.

### `app/config.py`
* **Purpose** — one place for every constant (collection name, model names, top-k,
  attempt budget, size limits) and every environment variable, with defaults.

### `app/rag/llm.py`
* **Purpose** — two ways to call the chat model: `text()` for the review itself and
  `structured()` for every decision. `structured()` uses OpenAI's strict JSON Schema
  mode, so the reply always has every field with the right type.
* **Errors** — a refusal, a truncated reply or an empty reply raises `LLMError`
  instead of being parsed. Every call records its token usage for the request log.

### `app/rag/prompts.py`
* **Purpose** — the triage, generation and verification prompts and their schemas.
  Prompt text is product behaviour, so it lives in one reviewable file.

### `app/rag/retrieval.py`
* **Purpose** — retrieval. Embeds the question and the triage search query in one
  call, searches Qdrant once per query, fuses the rankings and labels the top 5
  `K1..K5`.
* **Checks** — the collection exists with the expected vector size; every vector and
  every payload has the expected shape. Read-only: it never writes to the collection.

### `app/graph/product_design_graph.py`
* **Purpose** — the UX review workflow: triage, retrieval, generation, verification,
  one bounded retry, fallback.
* **Input** — `initial_state(query)` plus an OpenAI client and a Qdrant client.
* **Output** — the final state: `answer`, `retrieved_knowledge`, `validated`,
  `retrieval_queries` and diagnostics.
* **When it runs** — on every `POST /review`; also standalone from the CLI.

### `app/graph/retrieval_metadata.py`
* **Purpose** — detect explicit platform or category words (mobile, accessibility,
  dashboards, AI) for the response metadata. **Regular expressions, not AI.** It no
  longer changes retrieval; see `METADATA_RETRIEVAL.md` for why.

### `app/research/`
* **Purpose** — visual research, the default engine for `POST /visual-research`.
* `fetch.py` — downloads pages and probes images through one HTTP client that
  re-checks every redirect against the SSRF rules, caps page size, and caches.
* `extract.py` — reads the HTML with Python's built-in parser: images inside the
  article, with their alt text, caption, nearest heading and surrounding text; skips
  navigation, logos, icons, tracking pixels and size duplicates.
* `service.py` — shortlist, one ranking call, availability probe, result cache, and
  the email hand-off to n8n.

### `app/security.py`
* **Purpose** — `check_public_url()` (http/https only, no internal hosts or private
  addresses in any notation, DNS checked, optional allowlist) and `RateLimiter`
  (sliding one-minute window per client).

### `app/observability.py`
* **Purpose** — request IDs, one JSON log line per request, and per-request
  accounting of model calls, tokens, cost and time per graph node.

### `scripts/ingest_knowledge_base.py`
* **Purpose** — load the knowledge base into Qdrant.
* **Input** — the Markdown files in `knowledge-base/`.
* **Output** — 82 points in the Qdrant collection `product_design_knowledge`.
* **When it runs** — manually, once at setup and again after editing the knowledge
  base. Re-running is safe: ids come from file paths, so it updates in place.

### `app/templates/index.html`, `app/static/app.js`, `app/static/styles.css`
* **Purpose** — the chat interface: one question in, one combined answer out.
* **Output** — `POST /review`, then automatically `POST /visual-research`.
* Sources the answer actually cites are shown first; the details drawer shows
  whether the answer was validated and what was searched for.
* **Depends on** — nothing. No framework, no build step.

### `n8n/product-design-visual-research.json`
* **Purpose** — the exported workflow (18 nodes). With the default Python engine it
  only sends the email; with `VISUAL_RESEARCH_ENGINE=n8n` it runs the whole research.
* **Input** — `issue`, `principle`, `source_urls`, optional `email`, and, from the
  Python engine, `examples` (which selects the send-only branch).
* **Output** — JSON: `status`, `topic`, `issue`, `principle`, `examples[]`,
  `email_sent`, `email_reason`.

### Tests

| Where | What it covers | Needs services? |
| --- | --- | --- |
| `tests/test_graph.py` | every route of the graph, retry with feedback, citation checks, fail-closed verification | no |
| `tests/test_rag.py` | model-call helpers, retrieval and fusion, cost accounting | no |
| `tests/test_api.py` | HTTP contract, limits, rate limiting, request IDs, error mapping | no |
| `tests/test_research.py` | extraction, ranking, caching, email reasons, the real fetch path (redirect re-checks, size cap) over a mock transport | no |
| `tests/test_security.py` | SSRF rules (addresses, DNS, allowlist, length), rate limiter | no |
| `scripts/test_api.py`, `test_visual_research_api.py`, `test_metadata_retrieval_rules.py` | the original offline suites, kept as regression tests | no |
| `scripts/test_api_live.py` | real review through OpenAI + Qdrant | yes |
| `scripts/test_metadata_retrieval.py` | real triage + retrieval | yes |
| `scripts/test_visual_research_live.py` | real Flask → research round trip | yes |

`tests/` holds 77 tests, the legacy offline suites 19; none needs an API key, Qdrant,
n8n or network access. `eval/` measures quality and cost against labelled data; see
`eval/README.md`.

---

## C. The full code flow

```
 user types a question in the browser
        |
        v
 app/static/app.js            sends POST /review
        |
        v
 app/api.py  /review          size limit, rate limit, validates {"query": str}
        |
        v
 LangGraph (product_design_graph.py)
        |
        |-- triage               regex pre-check, then ONE structured call:
        |                          override attempt? in scope? the concrete problem,
        |                          a clarifying question, a search query
        |        override / out of scope -----------> scope_message ---> END
        |        no concrete problem ---------------> clarify_context --> END
        |        concrete problem
        |-- retrieve_knowledge -> embed question + search query (one call)
        |                      -> search Qdrant once per query
        |                      -> reciprocal rank fusion -> top 5, K1..K5
        |-- generate_review    -> answer from the 5 units only, cites [K1]..[K5]
        |-- verify_answer      -> citation check in code, then ONE structured call:
        |                          grounded? answers it? in scope? calibrated?
        |        failed, 1 retry left --> generate_review (with feedback)
        |        failed, budget spent --> validation_fallback (warning) --> END
        v
 app/api.py                   returns status, answer, sources, metadata
        |
        v
 app/static/app.js            renders the review, then AUTOMATICALLY sends
        |                     POST /visual-research with
        |                       issue       = the user's question
        |                       principle   = title of the first cited source
        |                       source_urls = cited sources' URLs first
        v
 app/api.py  /visual-research validates, checks every URL (SSRF)
        |
        v
 app/research/service.py
        |-- fetch the pages in parallel (cached 1 h)
        |-- extract image candidates, dedupe, keep the 20 most promising
        |-- ONE structured call picks up to 5, writes why_relevant + takeaway
        |-- drop images that do not load; cache the result 1 h
        |-- email requested? --> POST to the n8n webhook with the examples
        |                        --> send-only branch --> Gmail
        v
 app/static/app.js            appends the visual references to the same answer
```

Clarification and rejection stop the flow early: the browser only calls
`/visual-research` when the review came back `completed`.

---

## D. What is AI and what is not

**AI / machine learning**

| Where | What it does |
| --- | --- |
| `text-embedding-3-small` | turns text into 1536-number vectors, at ingestion and for every question |
| triage | one call: scope, override attempt, the concrete problem, a clarifying question, a search query |
| generation | writes the review from the retrieved units |
| verification | judges grounding, relevance, scope and calibration, and writes retry feedback |
| visual ranking | picks and explains the best visual candidates |

**Not AI — ordinary software**

| Where | What it really is |
| --- | --- |
| Flask routing and validation | HTTP plumbing and `if` statements |
| Qdrant | a vector database: it stores vectors and does cosine similarity maths |
| reciprocal rank fusion | adding `1 / (60 + rank)` across two ranked lists |
| needs-clarification decision | `problem == ""` |
| citation-label check | a regex comparing `K#` labels against the retrieved set |
| metadata hints, override pre-check | regular expressions |
| chunking | one file = one unit, no model involved |
| image extraction, SSRF checks, caching, rate limiting | plain Python |
| Gmail send | an API call from n8n |
| Docker | packaging and process management |
| the frontend | HTML, CSS, JavaScript |

Two clarifications worth saying out loud:

* **Qdrant is not AI.** The *embeddings* are the AI part; Qdrant just stores those
  numbers and finds the nearest ones quickly.
* **No model was trained.** The project uses pre-trained OpenAI models through their
  API. There is no training and no fine-tuning. The labelled datasets in `eval/`
  are for measuring, not training.

---

## E. RAG in this project

RAG = Retrieval-Augmented Generation. Instead of trusting the model's memory, you
retrieve real documents first and make the model answer from those.

```
 82 Markdown units          knowledge-base/**/NN-NN-*.md
        |  ingestion (run once)
        v
 chunking                   1 unit = 1 file = 1 chunk
        |                   (units are short and self-contained, so no splitter)
        v
 embeddings                 OpenAI text-embedding-3-small -> 1536 numbers per unit
        |
        v
 Qdrant collection          "product_design_knowledge", cosine distance
                            payload = all metadata + the full body text
- - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - - -
 question                   "users click Export and nothing happens for 20 s"
 + search query             "visibility of system status, loading feedback"
        |  same embedding model (both sides must match), one call
        v
 vector search              10 candidates per query
        |  reciprocal rank fusion
        v
 prompt context             the top 5 units as JSON, labelled K1..K5
        |
        v
 grounded answer            cites [K1], [K2]... and nothing else
        |
        v
 verification               unknown labels are caught in code; unsupported claims by the verifier
```

Why each piece matters, in one line each:

* **Knowledge base** — the answer can only be as good as the curated source material.
* **Chunks** — the retrievable unit; here deliberately one whole readable document.
* **Embeddings** — turn meaning into geometry, so "signup drop-off" can match
  "form abandonment" without sharing a single word.
* **The second query** — bridges the remaining gap between how users describe a
  symptom and how the knowledge base names the principle; on 66 labelled questions it
  took top-5 hits from 62 to 66.
* **Prompt context** — the only material the model is allowed to use.
* **Grounded answer** — traceable claims, real citations, no invented research.

---

## F. LangGraph in this project

LangGraph runs a workflow as a **state machine**: a shared state, nodes that change
it, and edges that decide what runs next.

**State** — one `ReviewState` dictionary flows through everything (the question, the
triage verdict, the search queries, the retrieved units, the answer, the attempt
counter, the verification result). Each node returns only the keys it changed.

**Nodes** (7):

| Node | Job |
| --- | --- |
| `triage` | in scope? an override attempt? a concrete problem? also writes the search query |
| `scope_message` | polite refusal, then stop |
| `clarify_context` | ask exactly one question, then stop |
| `retrieve_knowledge` | two queries, one embeddings call, fused (the RAG step) |
| `generate_review` | write the answer from the retrieved units |
| `verify_answer` | citation check in code, then one judgment call |
| `validation_fallback` | out of attempts: the answer plus a visible warning |

**Conditional edges** (2 routers) — after triage (three ways) and after
verification (done, retry, or fallback).

**Retry** — `MAX_ATTEMPTS = 2`. `retry_count` counts completed generations, so a
weak answer gets at most one revision, with concrete feedback, and the flow always
terminates. In the evaluation the retry is rarely needed (12 of 12 answers passed
first time); before the upgrade 58% of answers were regenerated because the old
evaluator rejected the missing "uncertainty" wording without saying what to change.

**Why fewer nodes than before** — the original had separate input-guardrail,
context-analysis, output-guardrail and evaluator nodes, each with its own model call.
Each pair asked the model about the same text twice. Merging them halved the model
calls per review (6.2 → 3) and the latency (13.0 s → 7.3 s) with no loss on the
labelled sets. See `docs/ENGINEERING_REPORT.md`.

The diagram in `docs/langgraph_visualization.png` is generated from the compiled
graph itself.

---

## G. n8n in this project

n8n is a workflow-automation tool. It runs as a separate local service on port 5678
and owns one workflow: **Product Design Copilot - Visual UX Research** (18 nodes).

Its jobs:

1. **The external state change** — sending a real email through Gmail is a side
   effect beyond this program, and the Gmail credential stays in n8n's own store.
2. **An alternative research engine** — `VISUAL_RESEARCH_ENGINE=n8n` sends the whole
   research to the workflow, as the original design did.

| Step | Node(s) | Notes |
| --- | --- | --- |
| receive | `POST Webhook` | path `product-design-visual-research` |
| validate | `Normalize Input`, `Input Valid?` | invalid input answers immediately |
| branch | `Examples Supplied?` | **yes**: `Use Supplied Examples` → email; **no**: full research |
| fetch | `Prepare Sources`, `Fetch Source Page` | one HTTP request per source URL |
| extract | `Collect Source Results`, `Extract Visual Candidates`, `Normalize Candidates` | finds image candidates and captions in the HTML |
| rank | `Has Candidates?`, `Rank with OpenAI` | the n8n engine's AI step |
| assemble | `Build Final Response` | the JSON contract |
| email | `Prepare Email`, `Send Email?`, `Send Research Email`, `Record Email Result` | only when an `email` field was sent |
| reply | `Respond to Webhook` | one JSON response |

Why the research moved to Python by default: the same quality on 12 labelled requests,
70% fewer tokens, 20% faster, unit-tested, SSRF-checked, and one OpenAI key instead of
two. The live n8n run failed because its own OpenAI credential had gone stale while
the app's key worked.

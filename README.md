# Product Design Copilot

A grounded Product Design / UX review assistant. It answers **only from a curated
knowledge base** of 82 UX principles — never from unconstrained model memory — and
every claim it makes must be traceable to a retrieved source.

**Live product:** [copilot.michaelsheinberg.com](https://copilot.michaelsheinberg.com)

![A review of a sign-up form, with prioritised recommendations](docs/images/review.png)

**Why I built it:** general chatbots give confident UX advice without saying where it comes from. As a product designer, I wanted feedback I could check. This started as the final project of my AI development course, and I kept developing it into a live product.

New here? Read **[docs/CODE_GUIDE.md](docs/CODE_GUIDE.md)**.
Just want to run it? Follow **[docs/RUNBOOK.md](docs/RUNBOOK.md)**.
What changed in the backend upgrade, and the numbers behind it:
**[docs/ENGINEERING_REPORT.md](docs/ENGINEERING_REPORT.md)**.

---

## What it does

Ask one UX question in the chat UI and you get one answer containing:

1. a **UX review** — what seems problematic, why it matters, what to improve
2. the **sources** it used, cited inline as `[K1]`, `[K2]` and linked
3. **visual references** — real-world examples of the recommendation, fetched
   automatically, with why each one is relevant and what to take away
4. an optional **email** of that research

A question that is out of scope gets a scope message. A question that is too vague
gets one clarifying question. Neither invents an answer.

---

## Core features

* **RAG over a curated knowledge base** — 82 Markdown UX units, 11 categories,
  embedded into Qdrant; the 5 most relevant are retrieved per question.
* **Two-query retrieval** — the question itself plus a search query in UX vocabulary,
  written by the triage call at no extra cost, fused with reciprocal rank fusion.
  On 66 labelled questions the right unit is in the top 5 every time.
* **LangGraph state machine** — 7 nodes, 2 conditional routers, bounded retry;
  3 model calls per completed review.
* **Guardrails** — one triage call for scope, prompt injection and vagueness on the
  way in; a citation check in code plus one verification call (grounding, relevance,
  scope, calibration) on the way out. All decisions use strict structured outputs.
* **Automatic visual research** — fetches the cited source pages (SSRF-checked),
  extracts image candidates and ranks them with one structured model call.
* **External action** — the research can be emailed through Gmail from n8n.
* **Operable** — readiness probe, request IDs, one JSON log line per request with
  tokens, cost and node timings, rate limits, gunicorn in Docker.
* **Measured** — an evaluation harness in `eval/` with labelled datasets for retrieval,
  triage, end-to-end answers and visual research.
* **Conversation UI** — plain HTML/CSS/JS, no build step.

---

## Architecture

```
Browser (chat UI)
      │  JSON over HTTP
      ▼
Flask API  app/api.py ─────────────┐
      │  /review                   │  /visual-research
      ▼                            ▼
LangGraph workflow            app/research (Python)
      │                            │                    email only
 ┌────┴────┐                       ├──────────────► n8n workflow (:5678) → Gmail
 ▼         ▼                       ▼
OpenAI   Qdrant                 OpenAI
(embed + (82 units,             (ranking)
 chat)   cosine search)
```

Full detail, including the graph diagram and failure handling:
**[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**

| Endpoint | What it does |
|---|---|
| `GET /` | the chat UI |
| `GET /health` | liveness probe, always `{"status":"ok"}` |
| `GET /ready` | readiness: OpenAI key present, Qdrant reachable, collection populated (503 otherwise) |
| `GET /email-status` | `{"available": bool}` — is the email service (n8n) up; the UI disables "Email this research" when it is not |
| `POST /review` | runs the LangGraph workflow: triage → two-query retrieval from Qdrant → generation → verification, with one bounded retry |
| `POST /visual-research` | fetches the cited source pages, extracts visual candidates, ranks them with one model call, optionally emails the result through n8n + Gmail, and returns structured JSON (`VISUAL_RESEARCH_ENGINE=n8n` runs the whole research in n8n instead) |

---

## Tech stack

| Layer | Choice |
|---|---|
| Orchestration | LangGraph (LangChain ecosystem) |
| Vector database | Qdrant 1.19 (Docker) |
| Embeddings | OpenAI `text-embedding-3-small`, 1536 dims, cosine |
| Language model | OpenAI `gpt-4.1-mini` |
| API | Flask 3, served by gunicorn in Docker |
| Automation / external action | n8n + Gmail |
| Frontend | HTML, CSS, vanilla JS (no framework, no build) |
| Packaging | Docker + Docker Compose |
| Tests | `unittest` — 90 offline tests in `tests/`, 19 legacy offline tests, live checks |
| Evaluation | `eval/` — labelled datasets, retrieval metrics, LLM judge, before/after results |

---

## Project structure

```
app/
  api.py                      Flask API: /, /health, /ready, /email-status, /review, /visual-research
  config.py                   every constant and environment variable
  security.py                 public-URL (SSRF) check, rate limiter
  observability.py            request IDs, JSON logs, token and cost accounting
  rag/
    llm.py                    model-call helpers (text, strict structured output)
    prompts.py                every prompt and output schema of the review flow
    retrieval.py              embed, search Qdrant, reciprocal rank fusion
  graph/
    product_design_graph.py   LangGraph state machine (7 nodes, 2 routers)
    retrieval_metadata.py     keyword hints shown in the response metadata
  research/
    fetch.py                  safe page and image fetching, caches
    extract.py                image candidates from HTML
    service.py                shortlist, rank, email hand-off, email availability
    result_cache.py           finished-research cache shared by all worker processes (files)
  templates/index.html        chat UI page
  static/                     styles.css, app.js
knowledge-base/               82 UX knowledge units in 11 categories
tests/                        offline unit and integration tests (fakes, no network)
eval/                         evaluation harness, datasets, results
scripts/
  ingest_knowledge_base.py    Markdown → embeddings → Qdrant
  test_retrieval.py           retrieval CLI (thin wrapper over app.rag.retrieval)
  test_rag_answer.py          plain-RAG CLI (no graph)
  test_*.py                   legacy offline tests and live checks
  export_*.py                 regenerate the diagrams and the specification PDF
n8n/                          exported visual-research workflow (JSON)
docs/                         guides, diagrams, specification, engineering report
```

> `scripts/test_retrieval.py` and `scripts/test_rag_answer.py` used to be production
> code that the app imported. The logic now lives in `app/rag/`; the two scripts are
> thin command-line wrappers that keep their old names and exports working.
>
> The UI lives in `app/templates/` and `app/static/` (not at the repo root) because
> `Flask(__name__)` roots those folders inside the `app` package.

Where to change what: **[docs/PROJECT_MAP.md](docs/PROJECT_MAP.md)**

---

## Quick start

Requires Python 3.12, Docker Desktop, n8n, and an OpenAI API key.

```powershell
pip install -r requirements.txt -c constraints.txt
Copy-Item .env.example .env          # then add your OPENAI_API_KEY

docker compose up -d qdrant          # vector database

# first run only - create the collection, then ingest
curl -Method PUT http://localhost:6333/collections/product_design_knowledge `
  -ContentType "application/json" `
  -Body '{"vectors":{"size":1536,"distance":"Cosine"}}'
python scripts/ingest_knowledge_base.py

npx n8n                              # separate terminal; only needed for email
python -m app.api                    # separate terminal
```

Then open <http://127.0.0.1:5000/>.

Step-by-step, with troubleshooting: **[docs/RUNBOOK.md](docs/RUNBOOK.md)**

---

## Environment variables

Copy `.env.example` to `.env` and fill it in. **`.env` is gitignored and must never be
committed.**

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `OPENAI_API_KEY` | yes | — | embeddings and all model calls |
| `QDRANT_URL` | no | `http://localhost:6333` | Qdrant endpoint |
| `OPENAI_CHAT_MODEL` | no | `gpt-4.1-mini` | chat model for every call |
| `OPENAI_TIMEOUT_SECONDS` | no | `60` | per-request timeout for OpenAI |
| `VISUAL_RESEARCH_ENGINE` | no | `python` | `python`, or `n8n` to run the whole research in the workflow |
| `VISUAL_RESEARCH_ALLOWED_HOSTS` | no | — | comma-separated allowlist of source sites (subdomains included) |
| `N8N_VISUAL_RESEARCH_WEBHOOK_URL` | no | `http://localhost:5678/webhook/product-design-visual-research` | n8n production webhook (email, or the n8n engine) |
| `N8N_VISUAL_RESEARCH_TIMEOUT_SECONDS` | no | `120` | timeout for n8n calls |
| `RESEARCH_CACHE_DIR` | no | `<temp>/pdc-research-cache` | finished research, cached 1 h, shared by all worker processes |
| `RATE_LIMIT_REVIEW_PER_MINUTE` | no | `20` | per client IP; `0` disables |
| `RATE_LIMIT_VISUAL_RESEARCH_PER_MINUTE` | no | `10` | per client IP; `0` disables |
| `HOST` / `PORT` | no | `127.0.0.1` / `5000` | development server bind; the container sets `0.0.0.0` |

---

## Run locally

```powershell
python -m app.api                    # http://127.0.0.1:5000 (development server)
curl http://127.0.0.1:5000/health    # {"status":"ok"}
curl http://127.0.0.1:5000/ready     # {"status":"ready","checks":{...}}
```

Useful single-purpose commands:

```powershell
python scripts/test_retrieval.py "How can I improve a signup flow?"   # retrieval only
python scripts/test_rag_answer.py "How can I improve a signup flow?"  # plain RAG, no triage or verification
python -m app.graph.product_design_graph "My checkout has 4 steps"    # the full graph, no Flask
```

---

## Docker

Runs the API (gunicorn, 2 processes × 8 threads) and Qdrant. OpenAI and Gmail are
cloud services and are not containerised; n8n stays external because it owns its own
credential store.

```powershell
docker compose up -d --build
docker compose ps                    # both services should report healthy
docker compose logs -f api
docker compose down                  # add -v to also drop the Qdrant volume
```

First run only, inside the stack:

```powershell
curl -Method PUT http://localhost:6333/collections/product_design_knowledge `
  -ContentType "application/json" `
  -Body '{"vectors":{"size":1536,"distance":"Cosine"}}'
docker compose exec api python scripts/ingest_knowledge_base.py
```

Notes:

* If you already run a standalone Qdrant on port 6333, **stop it first** — the stack
  starts its own and the ports collide.
* The container reaches host n8n at `host.docker.internal:5678`. Override with
  `N8N_WEBHOOK_URL_FOR_CONTAINER` (deliberately a different name from
  `N8N_VISUAL_RESEARCH_WEBHOOK_URL`, which Compose would otherwise interpolate from
  `.env` with the host-only `localhost` value).
* The compose project name is pinned to `product-design-copilot` because the directory
  name is non-ASCII.

---

## n8n

n8n is needed only to **email** the research (and for `VISUAL_RESEARCH_ENGINE=n8n`).
Without it, reviews and visual references work; the UI shows a disabled
"Email unavailable" button (from `GET /email-status`).

```powershell
npx n8n                              # UI at http://localhost:5678
```

Then, in the n8n UI:

1. **Import** `n8n/product-design-visual-research.json` (Workflows → Import from File).
2. **Attach credentials** — the export ships credential *names* only, never secrets:
   * `Send Research Email` → a **Gmail OAuth2** credential
   * `Rank with OpenAI` → an **OpenAI** credential (only used by the n8n engine)
3. **Activate** the workflow, so the production webhook goes live at
   `http://localhost:5678/webhook/product-design-visual-research`.

The workflow must stay **Active** — Flask always calls the production path.
Re-import the JSON after pulling changes: the send-only branch (`Examples Supplied?`)
that the Python engine relies on for email was added in the upgrade. The file carries a
fixed `webhookId` on its webhook node; without it n8n shows the workflow as active but
answers 404 "webhook is not registered". If the email reports "Gmail send failed", open
the **Gmail account** credential in n8n and reconnect it (Google sign-ins expire).
The command-line route (backup, import, publish) is in `docs/RUNBOOK.md`.

---

## Testing

Offline (no OpenAI, no Qdrant, no n8n, no network):

```powershell
python -m unittest discover -s tests -t .                                                       # 90 tests
python -m unittest scripts.test_api scripts.test_visual_research_api scripts.test_metadata_retrieval_rules   # 19 legacy tests
node --check app/static/app.js
```

Live (needs the real services running):

```powershell
python -m scripts.test_api_live                   # real graph: OpenAI + Qdrant
python -m scripts.test_metadata_retrieval         # real retrieval quality
python -m scripts.test_visual_research_live       # real Flask on :5000 -> research
```

Evaluation (real services, costs a few cents; see [eval/README.md](eval/README.md)):

```powershell
python eval/retrieval_eval.py --strategies production,production_rewrite
python eval/system_eval.py --label my-run
python eval/visual_eval.py --engines python
```

---

## Documentation

| Document | What it is for |
|---|---|
| [docs/TECHNICAL_WALKTHROUGH.md](docs/TECHNICAL_WALKTHROUGH.md) | start here to understand the code: architecture, a request end to end, every graph node, RAG, visual research and n8n, design decisions, interview questions |
| [docs/ENGINEERING_REPORT.md](docs/ENGINEERING_REPORT.md) | the backend upgrade: original weaknesses, decisions, before/after measurements, limitations |
| [docs/CODE_GUIDE.md](docs/CODE_GUIDE.md) | what every folder and file does, the full code flow, what is AI and what is not, and RAG / LangGraph / n8n explained for this project |
| [docs/RUNBOOK.md](docs/RUNBOOK.md) | step-by-step setup and run guide for Windows + PowerShell, with troubleshooting |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | architecture, flows, security, failure handling, and why each technology was chosen |
| [docs/DEMO_GUIDE.md](docs/DEMO_GUIDE.md) | a 3–5 minute demo script plus prepared answers to likely questions |
| [docs/PROJECT_MAP.md](docs/PROJECT_MAP.md) | "if I want to change X, where do I go?" |
| [docs/SUBMISSION_CHECKLIST.md](docs/SUBMISSION_CHECKLIST.md) | pre-submission checks |
| [docs/system_specification.pdf](docs/system_specification.pdf) | the full written specification (source: `system_specification.md`) |
| [docs/diagram_architecture.png](docs/diagram_architecture.png) | system diagram (source: `diagram_architecture.mmd`) |
| [docs/langgraph_visualization.png](docs/langgraph_visualization.png) | the review workflow, rendered from the compiled graph |
| `app/graph/GUARDRAILS.md` | guardrail design notes |
| `app/graph/METADATA_RETRIEVAL.md` | retrieval design notes: what was measured, what was kept |
| [eval/README.md](eval/README.md) | how to run the evaluation and read its results |
| `knowledge-base/ALL_KB_REVIEW.md` | the full review record of all 82 knowledge units |

Regenerate the artifacts:

```powershell
python -m scripts.export_graph_diagram          # docs/langgraph_visualization.png
python -m scripts.export_architecture_diagram   # docs/diagram_architecture.png
pip install markdown                            # doc tooling only, not a runtime dependency
python -m scripts.export_specification_pdf      # docs/system_specification.pdf
```

---

## Security

* No secrets in the repository. `.env` is gitignored; `.env.example` carries keys with
  no values.
* `.dockerignore` keeps `.env` out of the image; secrets reach the container only at
  run time.
* The exported n8n workflow contains credential **names** only — no tokens, no OAuth
  material.
* API errors never return stack traces, provider messages or upstream response bodies;
  only the exception *type* is logged.
* Every prompt treats user text and fetched page text as data, never as instructions.
* Source URLs are checked against private, loopback, link-local and internal
  addresses before every fetch and every redirect (SSRF).
* Request bodies are capped at 64 KB; both expensive endpoints are rate-limited.

---

## Known limitations

* **Knowledge base size** — 82 units. Very niche questions retrieve loosely related
  material rather than nothing, so the answer can be generic.
* **No conversation memory** — each question is independent; follow-ups do not inherit
  context, and nothing is persisted between page loads.
* **Latency** — a review makes three model calls and takes about 7–9 seconds
  (12 labelled questions: mean 7.3 s, max 8.2 s), plus a few seconds for the
  visual references.
* **Visual extraction is best-effort** — it depends on how each source page is built,
  and some sites block image hotlinking (the UI then shows the link without a
  preview).
* **n8n must be running and Active, with a connected Gmail credential,** to email the
  research; without it the review and the visual references still work. The
  availability check sees whether n8n is up, not whether its Gmail sign-in is still valid.
* **No authentication** — this is a local demo, not a deployed multi-user service. The
  rate limiter counts per process, so under gunicorn the effective limit is per
  worker.
* **Small evaluation sets** — 66 retrieval questions, 42 triage questions, 12
  end-to-end and 12 visual requests. Enough to catch regressions and compare designs,
  not to claim precise rates.

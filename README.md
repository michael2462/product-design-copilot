# Product Design Copilot

A grounded Product Design / UX review assistant. It answers **only from a curated
knowledge base** of 82 UX principles — never from unconstrained model memory — and
every claim it makes must be traceable to a retrieved source.

New here? Read **[docs/CODE_GUIDE.md](docs/CODE_GUIDE.md)**.
Just want to run it? Follow **[docs/RUNBOOK.md](docs/RUNBOOK.md)**.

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
* **Metadata-aware retrieval** — keyword hints (accessibility, dashboards, human-AI,
  mobile) add a Qdrant filter and small ranking bonuses, without ever hiding the best
  semantic match.
* **LangGraph state machine** — 9 nodes, 4 conditional routers, bounded retry.
* **Input and output guardrails** — scope and prompt-injection control on the way in;
  empty-answer, citation-label, grounding and nuance checks on the way out.
* **Automatic visual research** — an n8n workflow fetches the cited source pages,
  extracts image candidates and ranks them with OpenAI.
* **External action** — the research can be emailed through Gmail from n8n.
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
LangGraph workflow            n8n workflow (:5678)
      │                            │
 ┌────┴────┐                  ┌────┴────┐
 ▼         ▼                  ▼         ▼
OpenAI   Qdrant            OpenAI     Gmail
(embed + (82 units,        (ranking)  (send)
 chat)   cosine search)
```

Full detail, including the graph diagram and failure handling:
**[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**

| Endpoint | What it does |
|---|---|
| `GET /` | the chat UI |
| `GET /health` | liveness probe |
| `POST /review` | runs the LangGraph workflow: guardrail → context analysis → RAG retrieval from Qdrant → generation → output guardrail → evaluation, with a bounded retry loop |
| `POST /visual-research` | forwards to the n8n workflow, which fetches source pages, extracts visual candidates, ranks them with OpenAI, optionally emails the result via Gmail, and returns structured JSON |

---

## Tech stack

| Layer | Choice |
|---|---|
| Orchestration | LangGraph (LangChain ecosystem) |
| Vector database | Qdrant 1.19 (Docker) |
| Embeddings | OpenAI `text-embedding-3-small`, 1536 dims, cosine |
| Language model | OpenAI `gpt-4.1-mini` |
| API | Flask 3 |
| Automation / external action | n8n + Gmail |
| Frontend | HTML, CSS, vanilla JS (no framework, no build) |
| Packaging | Docker + Docker Compose |
| Tests | `unittest` — 20 offline tests, plus live checks |

---

## Project structure

```
app/
  api.py                      Flask API: /, /health, /review, /visual-research
  graph/
    product_design_graph.py   LangGraph state machine (9 nodes, 4 routers)
    retrieval_metadata.py     keyword hints + soft ranking (no model calls)
  templates/index.html        chat UI page
  static/                     styles.css, app.js
knowledge-base/               82 UX knowledge units in 11 categories
scripts/
  ingest_knowledge_base.py    Markdown → embeddings → Qdrant
  test_retrieval.py           retrieval layer (imported by the app)
  test_rag_answer.py          generation layer (imported by the app)
  test_*.py                   offline and live tests
  export_*.py                 regenerate the diagrams and the specification PDF
n8n/                          exported visual-research workflow (JSON)
docs/                         guides, diagrams, specification
```

> **Two names to know.** `scripts/test_retrieval.py` and `scripts/test_rag_answer.py`
> are **production code**, not throwaway tests — the app imports `retrieve_units`,
> `PROJECT_ROOT`, `LLM_MODEL`, `SYSTEM_INSTRUCTION` and `build_context` from them. The
> names are historical and are kept so nothing breaks. Do not rename them.
>
> The UI lives in `app/templates/` and `app/static/` (not at the repo root) because
> `Flask(__name__)` roots those folders inside the `app` package.

Where to change what: **[docs/PROJECT_MAP.md](docs/PROJECT_MAP.md)**

---

## Quick start

Requires Python 3.12, Docker Desktop, n8n, and an OpenAI API key.

```powershell
pip install -r requirements.txt
Copy-Item .env.example .env          # then add your OPENAI_API_KEY

docker compose up -d qdrant          # vector database

# first run only - create the collection, then ingest
curl -Method PUT http://localhost:6333/collections/product_design_knowledge `
  -ContentType "application/json" `
  -Body '{"vectors":{"size":1536,"distance":"Cosine"}}'
python scripts/ingest_knowledge_base.py

npx n8n                              # separate terminal; import + activate the workflow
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
| `N8N_VISUAL_RESEARCH_WEBHOOK_URL` | no | `http://localhost:5678/webhook/product-design-visual-research` | n8n production webhook |
| `N8N_VISUAL_RESEARCH_TIMEOUT_SECONDS` | no | `120` | timeout before `/visual-research` returns 504 |
| `HOST` / `PORT` | no | `127.0.0.1` / `5000` | server bind; the container sets `0.0.0.0` |

---

## Run locally

```powershell
python -m app.api                    # http://127.0.0.1:5000
curl http://127.0.0.1:5000/health    # {"status":"ok"}
```

Useful single-purpose commands:

```powershell
python scripts/test_retrieval.py "How can I improve a signup flow?"   # retrieval only
python scripts/test_rag_answer.py "How can I improve a signup flow?"  # plain RAG, no graph
python -m app.graph.product_design_graph "My checkout has 4 steps"    # the full graph, no Flask
```

---

## Docker

Runs the Flask API and Qdrant. OpenAI and Gmail are cloud services and are not
containerised; n8n stays external because it owns its own credential store.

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

`/visual-research` needs a local n8n instance on port 5678.

```powershell
npx n8n                              # UI at http://localhost:5678
```

Then, in the n8n UI:

1. **Import** `n8n/product-design-visual-research.json` (Workflows → Import from File).
2. **Attach credentials** — the export ships credential *names* only, never secrets:
   * `Rank with OpenAI` → an **OpenAI** credential
   * `Send Research Email` → a **Gmail OAuth2** credential
3. **Activate** the workflow, so the production webhook goes live at
   `http://localhost:5678/webhook/product-design-visual-research`.

The workflow must stay **Active** — Flask always calls the production path.

---

## Testing

Offline (no OpenAI, no Qdrant, no n8n) — **20 tests**:

```powershell
python -m unittest scripts.test_api scripts.test_visual_research_api scripts.test_metadata_retrieval_rules -v
```

Live (needs the real services running):

```powershell
python -m scripts.test_api_live                   # real graph: OpenAI + Qdrant
python -m scripts.test_metadata_retrieval         # real retrieval quality
python -m scripts.test_visual_research_live       # real Flask -> n8n
```

---

## Documentation

| Document | What it is for |
|---|---|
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
| `app/graph/METADATA_RETRIEVAL.md` | metadata retrieval design notes |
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
* Both guardrails treat user text as data, never as instructions.

---

## Known limitations

* **Knowledge base size** — 82 units. Very niche questions retrieve loosely related
  material rather than nothing, so the answer can be generic.
* **No conversation memory** — each question is independent; follow-ups do not inherit
  context, and nothing is persisted between page loads.
* **Latency** — a review makes several model calls, so it takes roughly 10–30 seconds.
* **Visual extraction is best-effort** — it depends on how each source page is built,
  and some sites block image hotlinking (the UI then shows the link without a
  preview).
* **n8n must be running and Active** for visual research; without it the review still
  works and the UI says the references could not be loaded.
* **No authentication** — this is a local demo, not a deployed multi-user service.
* **No automated retrieval-quality metric** — retrieval is checked by live scripts and
  by reading the output, not scored against a fixed evaluation set.

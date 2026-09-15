# Product Design Copilot

A grounded Product Design / UX review assistant. It answers **only from a curated knowledge base**
of 82 UX principles — never from unconstrained model memory — and every claim it makes must be
traceable to a retrieved source.

Two capabilities:

| Endpoint | What it does |
|---|---|
| `POST /review` | Runs a **LangGraph** state machine: input guardrail, context analysis, RAG retrieval from **Qdrant**, generation, output guardrail, evaluation, with a bounded retry loop. |
| `POST /visual-research` | Delegates to an **n8n** workflow that fetches trusted UX source pages, extracts visual candidates, ranks them with OpenAI, optionally emails the result via **Gmail**, and returns structured JSON. |

---

## Architecture

```
User / Client
   |  JSON over HTTP
   v
Flask API  (app/api.py)
   |-- GET  /health
   |-- POST /review           --> LangGraph StateGraph --> Qdrant (RAG)
   +-- POST /visual-research  --> n8n webhook --> OpenAI ranking --> Gmail
```

The LangGraph has **9 nodes** and **4 conditional routers**:

```
input_guardrail --(rejected)--> scope_message --> END
        |
     (allowed)
        v
  analyze_input --(insufficient)--> clarify_context --> END
        |
   (sufficient)
        v
 retrieve_knowledge --> generate_review --> output_guardrail
                              ^                   |
                              |              (passed)
                       (failed, retry)            v
                              |            evaluate_answer --> END
                              +-------------------+
                                                  |
                                          (budget spent)
                                                  v
                                          validation_fallback --> END
```

Diagrams:

* `docs/diagram_architecture.png` — full system (source: `docs/diagram_architecture.mmd`)
* `docs/langgraph_visualization.png` — rendered **from the compiled graph itself**
* `docs/system_specification.pdf` / `.md` — full specification

---

## Project structure

```
.
├── app/
│   ├── api.py                          Flask API: /health, /review, /visual-research
│   └── graph/
│       ├── product_design_graph.py     LangGraph StateGraph: state, 9 nodes, 4 routers
│       ├── retrieval_metadata.py       Metadata detection, filtering, soft reranking
│       ├── GUARDRAILS.md               Guardrail design notes
│       └── METADATA_RETRIEVAL.md       Metadata retrieval design notes
├── knowledge-base/                     82 Markdown UX knowledge units in 11 categories
├── scripts/
│   ├── ingest_knowledge_base.py        Markdown -> embedding -> Qdrant
│   ├── test_retrieval.py               CLI retrieval + retrieve_units() used by the app
│   ├── test_rag_answer.py              CLI answer + SYSTEM_INSTRUCTION/build_context used by the app
│   ├── test_api.py                     Offline API tests
│   ├── test_visual_research_api.py     Offline /visual-research tests
│   ├── test_metadata_retrieval_rules.py  Offline metadata rule tests
│   ├── test_api_live.py                Live /review checks
│   ├── test_visual_research_live.py    Live Flask -> n8n checks
│   ├── test_metadata_retrieval.py      Live retrieval checks
│   ├── export_graph_diagram.py         Renders docs/langgraph_visualization.png
│   ├── export_architecture_diagram.py  Renders docs/diagram_architecture.png
│   └── export_specification_pdf.py     Renders docs/system_specification.pdf
├── n8n/product-design-visual-research.json   Exported workflow (import into n8n)
├── docs/
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── .env.example
```

> **Note:** `scripts/test_retrieval.py` and `scripts/test_rag_answer.py` are **not** throwaway
> tests. `app/` imports production helpers from them (`retrieve_units`, `build_context`,
> `SYSTEM_INSTRUCTION`, `PROJECT_ROOT`). Do not delete them.

---

## Requirements

* Python **3.12**
* **Qdrant** (Docker)
* **n8n** running locally, for `/visual-research` only
* An **OpenAI API key**
* A **Gmail** credential configured inside n8n, for the optional email step
* Docker Desktop, to run the containerised stack

---

## Environment variables

Copy `.env.example` to `.env` and fill it in. **`.env` is gitignored and must never be committed.**

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `OPENAI_API_KEY` | yes | — | Embeddings and all LLM calls |
| `QDRANT_URL` | no | `http://localhost:6333` | Qdrant endpoint |
| `N8N_VISUAL_RESEARCH_WEBHOOK_URL` | no | `http://localhost:5678/webhook/product-design-visual-research` | n8n production webhook |
| `N8N_VISUAL_RESEARCH_TIMEOUT_SECONDS` | no | `120` | Timeout before `/visual-research` returns `504` |
| `HOST` / `PORT` | no | `127.0.0.1` / `5000` | Server bind; the container sets `0.0.0.0` |

```bash
cp .env.example .env
```

---

## Install

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS / Linux
pip install -r requirements.txt
```

---

## Start Qdrant

```bash
docker run -d --name qdrant -p 6333:6333 -p 6334:6334 \
  -v qdrant_storage:/qdrant/storage qdrant/qdrant:v1.19.0
```

**Then create the collection.** The ingestion script deliberately never creates or reconfigures a
collection — it only validates an existing one — so this step is required exactly once:

```bash
curl -X PUT http://localhost:6333/collections/product_design_knowledge \
  -H "Content-Type: application/json" \
  -d '{"vectors":{"size":1536,"distance":"Cosine"}}'
```

---

## Ingest the knowledge base

```bash
python scripts/ingest_knowledge_base.py
```

Expected output:

```
Files discovered: 82
Files successfully embedded: 82
Points written to Qdrant (confirmed): 82
Skipped/failed files: 0
```

Re-running is safe: point IDs are derived from the file path, so ingestion is an idempotent
upsert.

---

## Run Flask

```bash
python -m app.api          # http://127.0.0.1:5000
curl http://127.0.0.1:5000/health
```

---

## Start and configure n8n

`/visual-research` needs a local n8n instance. n8n is intentionally **not** part of the Docker
stack — it manages its own credential store and workflow state.

```bash
npx n8n                    # or your usual n8n launcher; UI at http://localhost:5678
```

Then, in the n8n UI:

1. **Import** `n8n/product-design-visual-research.json` (Workflows → Import from File).
2. **Attach credentials** — the export ships credential *names* only, never secrets:
   * `Rank with OpenAI` → an **OpenAI** credential
   * `Send Research Email` → a **Gmail OAuth2** credential
3. **Activate** the workflow, so the production webhook path goes live at
   `POST http://localhost:5678/webhook/product-design-visual-research`.

Without an active workflow, `/visual-research` returns `502` (unreachable) — which is the
correct, documented behaviour.

---

## Test `/review`

```bash
curl -X POST http://127.0.0.1:5000/review \
  -H "Content-Type: application/json" \
  -d '{"query":"My mobile signup flow has 7 steps and users abandon it. What should I improve?"}'
```

```json
{
  "status": "completed",
  "answer": "What seems problematic ...",
  "sources": [{"label": "K1", "title": "Break Complex Flows into Meaningful Steps", "...": "..."}],
  "generation_attempts": 1,
  "metadata": {"detected_platform": "mobile", "filters_applied": [{"field": "applies_to", "match": {"text": "mobile"}}]}
}
```

Other statuses: `needs_clarification` (too little context) and `rejected` (out of scope).

---

## Test `/visual-research`

```bash
curl -X POST http://127.0.0.1:5000/visual-research \
  -H "Content-Type: application/json" \
  -d '{
        "issue": "The signup flow asks for too much information upfront",
        "principle": "Progressive disclosure",
        "source_urls": [
          "https://www.nngroup.com/articles/progressive-disclosure/",
          "https://baymard.com/blog/checkout-flow-average-form-fields"
        ]
      }'
```

Add `"email": "you@example.com"` to also receive the research by Gmail. Omit it and the response
reports `email_sent: false`, `email_reason: "No email provided"`.

| Situation | Status |
|---|---|
| Invalid input | `400` |
| n8n unreachable / non-2xx / unreadable body | `502` |
| n8n timeout | `504` |

---

## Run the tests

Offline (no OpenAI, no Qdrant, no n8n) — **20 tests**:

```bash
python -m unittest scripts.test_api scripts.test_visual_research_api scripts.test_metadata_retrieval_rules -v
```

Live (needs the real services running):

```bash
python -m scripts.test_api_live                   # real graph: OpenAI + Qdrant
python -m scripts.test_metadata_retrieval         # real retrieval only
python -m scripts.test_visual_research_live       # Flask must already be running
python -m scripts.test_visual_research_live you@example.com   # also exercises the Gmail send
```

---

## Docker

Brings up the Flask API and Qdrant. OpenAI and Gmail are cloud services and are not
containerised; n8n stays external (see above).

```bash
cp .env.example .env        # then add your OPENAI_API_KEY
docker compose up -d --build
```

First run only — create the collection and ingest:

```bash
curl -X PUT http://localhost:6333/collections/product_design_knowledge \
  -H "Content-Type: application/json" \
  -d '{"vectors":{"size":1536,"distance":"Cosine"}}'

docker compose exec api python scripts/ingest_knowledge_base.py
```

Verify and use:

```bash
curl http://127.0.0.1:5000/health
docker compose ps           # both services should report "healthy"
docker compose logs -f api
docker compose down         # add -v to also drop the Qdrant volume
```

Notes:

* If you already run a standalone Qdrant on port 6333, **stop it first** — the stack starts its
  own and the ports will collide.
* The container reaches host n8n at `host.docker.internal:5678`. Override with
  `N8N_WEBHOOK_URL_FOR_CONTAINER` (deliberately a different name from
  `N8N_VISUAL_RESEARCH_WEBHOOK_URL`, which Compose would otherwise interpolate from `.env`
  with the host-only `localhost` value).
* The compose project name is pinned to `product-design-copilot` because the directory name is
  non-ASCII.

---

## Regenerating the documentation artifacts

```bash
python -m scripts.export_graph_diagram          # docs/langgraph_visualization.png
python -m scripts.export_architecture_diagram   # docs/diagram_architecture.png
pip install markdown                            # doc tooling only, not a runtime dependency
python -m scripts.export_specification_pdf      # docs/system_specification.pdf
```

---

## Security

* No secrets in the repository. `.env` is gitignored; `.env.example` carries keys with no values.
* `.dockerignore` keeps `.env` out of the image; secrets reach the container only at run time.
* The exported n8n workflow contains credential **names** only — no tokens, no OAuth material.
* API errors never return stack traces, provider messages, or upstream response bodies; only the
  exception *type* is logged.

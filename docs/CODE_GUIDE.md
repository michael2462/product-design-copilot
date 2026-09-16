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
│   ├── api.py               Flask API: /, /health, /review, /visual-research
│   ├── graph/               the UX review "brain"
│   │   ├── product_design_graph.py   LangGraph state machine (9 nodes, 4 routers)
│   │   ├── retrieval_metadata.py     keyword hints + soft ranking for retrieval
│   │   ├── GUARDRAILS.md             design notes on the guardrails
│   │   └── METADATA_RETRIEVAL.md     design notes on metadata retrieval
│   ├── templates/           index.html  (the chat UI page)
│   └── static/              styles.css + app.js  (the chat UI code)
├── knowledge-base/          82 Markdown UX knowledge units, in 11 categories
├── scripts/                 ingestion, retrieval, generation, tests, exporters
├── n8n/                     exported visual-research workflow (JSON)
├── docs/                    diagrams, specification, and these guides
├── Dockerfile               image for the Flask API
├── docker-compose.yml       Qdrant + API together
├── requirements.txt         Python dependencies
└── .env.example             template for your secrets file
```

**Note on the frontend folders.** The UI lives in `app/templates/` and
`app/static/`, **not** in a top-level `templates/` and `static/`. That is because
`app/api.py` creates Flask with `Flask(__name__)`, which makes the `app` package the
root for templates and static files. It is not a mistake and it should not be moved:
it also means `COPY app/ ./app/` in the Dockerfile picks the UI up automatically.

**Note on two file names.** `scripts/test_retrieval.py` and
`scripts/test_rag_answer.py` sound like throwaway tests. They are **production
code** that the application imports:

| The app imports | From |
| --- | --- |
| `PROJECT_ROOT`, `retrieve_units`, `display_value` | `scripts/test_retrieval.py` |
| `LLM_MODEL`, `SYSTEM_INSTRUCTION`, `build_context` | `scripts/test_rag_answer.py` |

They began as command-line checks and grew into the retrieval and generation layers.
The names are kept so nothing breaks. Do not rename or delete them.

---

## B. Important files

### `app/api.py`
* **Purpose** — the only HTTP entry point. Validates input, calls either the graph
  or the n8n workflow, and shapes the JSON response.
* **Input** — HTTP requests.
* **Output** — JSON, plus the HTML page on `GET /`.
* **Depends on** — Flask, `app/graph/product_design_graph.py`, `httpx` (to reach
  n8n), `scripts/test_retrieval.py` (for `PROJECT_ROOT`).
* **When it runs** — whenever the server is up (`python -m app.api`).
* **Contains no business logic.** The review is in the graph; the research is in n8n.

### `app/graph/product_design_graph.py`
* **Purpose** — the UX review workflow: guardrails, context analysis, retrieval,
  generation, output validation, evaluation, bounded retry.
* **Input** — `initial_state(query)` plus an OpenAI client and a Qdrant client.
* **Output** — the final state, including `answer`, `retrieved_knowledge`, and the
  retrieval diagnostics.
* **Depends on** — `langgraph`, `retrieval_metadata.py`, `scripts/test_retrieval.py`,
  `scripts/test_rag_answer.py`.
* **When it runs** — on every `POST /review`; also standalone from the CLI.

### `app/graph/retrieval_metadata.py`
* **Purpose** — decide whether the question hints at a platform (mobile) or a
  category (accessibility, dashboards, human-AI), build a Qdrant filter for those
  hints, and gently re-rank the results.
* **Input** — the question text, then the detected hints.
* **Output** — hints dict, Qdrant filter, merged result list.
* **Depends on** — only `re`. **No model calls. Not AI.**
* **When it runs** — inside retrieval, on every completed review.

### `scripts/ingest_knowledge_base.py`
* **Purpose** — load the knowledge base into Qdrant.
* **Input** — the Markdown files in `knowledge-base/`.
* **Output** — 82 points in the Qdrant collection `product_design_knowledge`, plus a
  printed summary.
* **Depends on** — OpenAI (embeddings), Qdrant, PyYAML.
* **When it runs** — manually, once at setup and again after editing the knowledge
  base. Re-running is safe: ids come from file paths, so it updates in place.

### `scripts/test_retrieval.py`
* **Purpose** — retrieval. Embeds the question and returns the 5 best units.
* **Input** — question text, OpenAI client, Qdrant client, optional metadata hints.
* **Output** — 5 Qdrant points with payloads (and optional diagnostics).
* **Depends on** — OpenAI, Qdrant, `retrieval_metadata.py`.
* **When it runs** — inside every review; also as a CLI to check ingestion.
* **Read-only** — it never writes to the collection.

### `scripts/test_rag_answer.py`
* **Purpose** — generation. Owns the system prompt, the model name, and the context
  builder that labels units `K1..K5`.
* **Input** — question plus retrieved units.
* **Output** — the answer text (CLI), or the reusable prompt/context pieces (import).
* **Depends on** — OpenAI, `test_retrieval.py`.
* **When it runs** — its pieces run inside every review; the CLI runs plain RAG with
  no guardrails, which is a good way to demonstrate RAG on its own.

### `app/templates/index.html`, `app/static/app.js`, `app/static/styles.css`
* **Purpose** — the chat interface: one question in, one combined answer out.
* **Input** — what the user types.
* **Output** — `POST /review`, then automatically `POST /visual-research`.
* **Depends on** — nothing. No framework, no build step, plain HTML/CSS/JS.
* **When it runs** — in the browser, at `http://127.0.0.1:5000/`.

### `n8n/product-design-visual-research.json`
* **Purpose** — the exported visual-research workflow (16 nodes). Import it into n8n.
* **Input** — the webhook body from Flask: `issue`, `principle`, `source_urls`,
  optional `email`.
* **Output** — JSON: `status`, `topic`, `issue`, `principle`, `examples[]`,
  `email_sent`, `email_reason`.
* **When it runs** — on every `POST /visual-research`.
* Edit it in the n8n editor and re-export. Do not hand-edit the JSON.

### Test files

| File | What it covers | Needs services? |
| --- | --- | --- |
| `scripts/test_api.py` | `/health`, `/review` shapes and validation | no |
| `scripts/test_visual_research_api.py` | `/visual-research` gateway and error mapping | no |
| `scripts/test_metadata_retrieval_rules.py` | keyword detection and ranking rules | no |
| `scripts/test_api_live.py` | real review through OpenAI + Qdrant | yes |
| `scripts/test_visual_research_live.py` | real Flask → n8n round trip | yes |
| `scripts/test_metadata_retrieval.py` | real retrieval quality | yes |

The three offline files are **20 tests** and need no API key, no Qdrant and no n8n.

---

## C. The full code flow

```
 user types a question in the browser
        |
        v
 app/static/app.js            sends POST /review
        |
        v
 app/api.py  /review          validates {"query": str}
        |
        v
 LangGraph (product_design_graph.py)
        |
        |-- input_guardrail       in scope? ---- no --> scope_message ---> END
        |        yes
        |-- analyze_input         enough context? -- no --> clarify_context --> END
        |        yes
        |-- retrieve_knowledge -> embed question (OpenAI)
        |                      -> search Qdrant (cosine, top 5)
        |                      -> metadata filter + soft re-rank
        |-- generate_review    -> answer from the 5 units only, cites [K1]..[K5]
        |-- output_guardrail      safe and grounded? -- no --> regenerate (max 2)
        |        yes
        |-- evaluate_answer       good answer? -- no --> regenerate (same budget)
        |        yes
        v
 app/api.py                   returns status, answer, sources, metadata
        |
        v
 app/static/app.js            renders the review, then AUTOMATICALLY sends
        |                     POST /visual-research with
        |                       issue     = the user's question
        |                       principle = title of the top source
        |                       source_urls = URLs cited by the retrieved units
        v
 app/api.py  /visual-research validates, forwards to the n8n webhook
        |
        v
 n8n workflow (16 nodes)
        |-- Normalize Input / Input Valid?
        |-- Prepare Sources -> Fetch Source Page (HTTP) for each URL
        |-- Extract Visual Candidates -> Normalize Candidates
        |-- Has Candidates? -- yes --> Rank with OpenAI
        |-- Build Final Response
        |-- Send Email? -- yes --> Send Research Email (Gmail) -> Record Email Result
        v
 Respond to Webhook           JSON back to Flask, passed through untouched
        |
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
| input guardrail | LLM classifies the question as in scope or out of scope |
| context analysis | LLM decides whether there is enough context |
| clarification | LLM writes the one follow-up question |
| generation | LLM writes the review from the retrieved units |
| output guardrail | LLM checks scope, attribution, grounding, nuance |
| evaluation | LLM scores the answer and produces revision feedback |
| n8n "Rank with OpenAI" | LLM picks and explains the best visual candidates |

**Not AI — ordinary software**

| Where | What it really is |
| --- | --- |
| Flask routing and validation | HTTP plumbing and `if` statements |
| Qdrant | a vector database: it stores vectors and does cosine similarity maths |
| metadata detection | regular expressions over the question text |
| soft re-ranking | adding small constants to a similarity score |
| chunking | one file = one unit, no model involved |
| citation-label check | a regex comparing `Kn` labels against the retrieved set |
| n8n branching | `if` nodes in a workflow tool |
| fetching source pages | plain HTTP requests |
| Gmail send | an API call |
| Docker | packaging and process management |
| the frontend | HTML, CSS, JavaScript |

Two clarifications worth saying out loud:

* **Qdrant is not AI.** The *embeddings* are the AI part; Qdrant just stores those
  numbers and finds the nearest ones quickly.
* **No model was trained.** The project uses pre-trained OpenAI models through their
  API. There is no training, no fine-tuning and no dataset of examples.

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
 question                   "my checkout has 4 steps..."
        |  same embedding model (this matters - both sides must match)
        v
 vector search              top 5 most similar units
        |  + metadata filter and small ranking bonuses
        v
 prompt context             the 5 units as JSON, labelled K1..K5
        |
        v
 grounded answer            cites [K1], [K2]... and nothing else
        |
        v
 verification               output guardrail rejects any label it does not recognise
```

Why each piece matters, in one line each:

* **Knowledge base** — the answer can only be as good as the curated source material.
* **Chunks** — the retrievable unit; here deliberately one whole readable document.
* **Embeddings** — turn meaning into geometry, so "signup drop-off" can match
  "form abandonment" without sharing a single word.
* **Vectors / Qdrant** — storage plus fast nearest-neighbour search.
* **Retrieval** — narrows 82 units down to the 5 that matter.
* **Prompt context** — the only material the model is allowed to use.
* **Grounded answer** — traceable claims, real citations, no invented research.

---

## F. LangGraph in this project

LangGraph runs a workflow as a **state machine**: a shared state, nodes that change
it, and edges that decide what runs next.

**State** — one `ReviewState` dictionary flows through everything (the question, the
guardrail verdicts, the retrieved units, the answer, the attempt counter, the best
candidate so far). Each node returns only the keys it changed.

**Nodes** (9) — each is one step:

| Node | Job |
| --- | --- |
| `input_guardrail` | is this a product design / UX question? |
| `scope_message` | polite refusal, then stop |
| `analyze_input` | is there enough context? also attaches metadata hints |
| `clarify_context` | ask exactly one question, then stop |
| `retrieve_knowledge` | embed + search Qdrant + merge (the RAG step) |
| `generate_review` | write the answer from the retrieved units |
| `output_guardrail` | may this answer be shown at all? |
| `evaluate_answer` | is it actually a good answer? |
| `validation_fallback` | out of attempts: best answer + a visible warning |

**Edges** — fixed steps, e.g. `retrieve_knowledge → generate_review`.

**Conditional edges** (4) — branches that read the state and choose the next node:
after the input guardrail, after context analysis, after the output guardrail, and
after evaluation.

**Retry** — `MAX_ATTEMPTS = 2`. `retry_count` counts completed generations. The
output guardrail and the evaluator **share** that one budget, so a weak answer gets
at most one revision, with concrete feedback, and the flow always terminates.

**Guardrails** — two of them, and they are different jobs:

* *Input* — keeps out-of-scope and prompt-injection attempts out. A small regex for
  a few unambiguous attacks, plus an LLM classifier that is deliberately tolerant of
  vague design questions (vagueness is handled later by asking a question).
* *Output* — before anything is shown: no empty answer, no citation label that was
  not retrieved (a regex check), and an LLM check of scope, attribution, grounding,
  respect for context, and acknowledged uncertainty. If the validator itself fails,
  the answer is treated as **not** approved.

Why a graph instead of one big function: the branches, the shared retry budget, and
the "which node produced this?" traceability are all explicit, and the diagram in
`docs/langgraph_visualization.png` is generated from the compiled graph itself.

---

## G. n8n in this project

n8n is a workflow-automation tool. It runs as a separate local service on port 5678
and owns one workflow: **Product Design Copilot - Visual UX Research** (16 nodes).

Why it exists:

1. **External workflow automation** — the job is a chain of I/O steps (fetch pages,
   parse HTML, rank, email). A visual workflow shows that chain better than code and
   can be re-run and inspected node by node.
2. **It changes state in the outside world** — sending a real email through Gmail is
   a side effect beyond this program. That satisfies the course's external
   state-change requirement, and it is the reason Gmail lives here and not in Flask.
3. **Separation of concerns** — Flask stays a thin gateway; if the workflow changes,
   no Python changes.

What it does, in order:

| Step | Node(s) | Notes |
| --- | --- | --- |
| receive | `POST Webhook` | path `product-design-visual-research` |
| validate | `Normalize Input`, `Input Valid?` | invalid input answers immediately |
| fetch | `Prepare Sources`, `Fetch Source Page` | one HTTP request per source URL |
| extract | `Collect Source Results`, `Extract Visual Candidates`, `Normalize Candidates` | finds image candidates and captions in the HTML |
| rank | `Has Candidates?`, `Rank with OpenAI` | **the AI step**: picks the best examples and writes "why relevant" and "takeaway" |
| assemble | `Build Final Response` | the JSON contract Flask passes through |
| email | `Prepare Email`, `Send Email?`, `Send Research Email`, `Record Email Result` | only when an `email` field was sent |
| reply | `Respond to Webhook` | one JSON response back to Flask |

Flask never parses or rebuilds that JSON — it validates the request, forwards it, and
passes the answer through. See the error-mapping comment in `app/api.py`.

# Architecture

Plain-language description of how the system is put together and why.

Diagrams:

* `docs/diagram_architecture.png` — the whole system (source: `diagram_architecture.mmd`)
* `docs/langgraph_visualization.png` — the review workflow, rendered from the compiled graph
* `docs/system_specification.pdf` — the full written specification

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
                                        │  JSON over HTTP
                         ┌──────────────▼──────────────┐
                         │   Flask API  app/api.py     │
                         │   /  /health                │
                         │   /review  /visual-research │
                         └───┬──────────────────────┬──┘
                             │                      │
              ┌──────────────▼───────────┐          │
              │  LangGraph workflow      │          │
              │  9 nodes, 4 routers      │          │
              │  guardrails, RAG, retry  │          │
              └───┬──────────────┬───────┘          │
                  │              │                  │
        ┌─────────▼──────┐  ┌────▼─────────┐   ┌────▼─────────────────┐
        │ OpenAI         │  │ Qdrant       │   │ n8n workflow (:5678) │
        │ embeddings +   │  │ vector DB    │   │ 16 nodes             │
        │ chat models    │  │ 82 units     │   │ fetch → extract →    │
        └────────────────┘  └──────────────┘   │ rank → email         │
                                               └────┬───────┬─────────┘
                                                    │       │
                                            ┌───────▼──┐ ┌──▼──────┐
                                            │ OpenAI   │ │ Gmail   │
                                            │ ranking  │ │ send    │
                                            └──────────┘ └─────────┘

Docker: Qdrant + Flask API (n8n and the cloud services stay outside)
```

Every arrow is HTTP. There is no shared database and no message queue: each part can
be started, stopped and demonstrated on its own.

---

## 3. Main UX review flow

1. The user types a question in the browser.
2. `POST /review` validates that `query` is a non-empty string.
3. The LangGraph workflow runs (section 5).
4. Flask converts the final state into a fixed JSON shape: `status`, `answer`,
   `clarification_question`, `sources`, `generation_attempts`, `metadata`.
5. The UI renders the answer, the source chips, and then automatically starts the
   visual research (section 6).

Three possible outcomes:

| `status` | Meaning | What the UI does |
| --- | --- | --- |
| `completed` | a grounded review was produced | shows it, then runs visual research |
| `needs_clarification` | not enough context | shows one follow-up question, stops |
| `rejected` | out of scope | shows the scope message, stops |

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
question → embed with the SAME model → cosine search in Qdrant → top 5
         → optional metadata filter (category / mobile) and small ranking bonuses
         → 5 units labelled K1..K5, full text, passed as the prompt context
```

The generation prompt allows nothing else: no invented principles, sources or URLs,
and only the labels `K1..K5` may be cited.

---

## 5. LangGraph flow

One shared state (`ReviewState`), nine nodes, four conditional edges.

```
START → input_guardrail ──rejected──→ scope_message ─────────────→ END
             │ allowed
             ▼
        analyze_input ──not enough context──→ clarify_context ───→ END
             │ enough
             ▼
      retrieve_knowledge   (embed + Qdrant search + merge)
             │
             ▼
      generate_review ←──────────────┐←───────────────────┐
             │                       │                    │
             ▼                       │                    │
      output_guardrail ──failed, budget left──────────────┘
             │ passed                                      │
             ▼                                             │
      evaluate_answer ──failed, budget left────────────────┘
             │ passed              │
             ▼                     └─budget spent─→ validation_fallback → END
            END
```

* **Guardrails** — input (scope and prompt injection) and output (empty answer,
  unknown citation labels, scope, attribution, grounding, nuance).
* **Retry** — `MAX_ATTEMPTS = 2`, shared by the output guardrail and the evaluator,
  so the flow always terminates. Feedback from the failing check is fed into the next
  generation.
* **Fallback** — if the budget runs out unapproved, the best candidate so far is
  returned with a visible "could not be fully validated" warning, rather than an
  error.

---

## 6. Visual research flow

After a completed review the browser derives the research inputs and calls
`POST /visual-research` **automatically** — the user does not press anything:

| Field | Derived from |
| --- | --- |
| `issue` | the user's own question |
| `principle` | the title of the top-ranked retrieved unit |
| `source_urls` | URLs cited by the retrieved units (deduplicated, first six) |
| `email` | only when the user later asks to email the research |

Flask validates, forwards to the n8n webhook, and passes the answer straight back.
Inside n8n: fetch each source page → extract image candidates and captions → rank
them with OpenAI (adding "why relevant" and "takeaway") → build the response →
optionally send the Gmail email → respond.

If the review cited no usable URLs, the UI shows "No strong visual references found"
instead of sending an invalid request.

---

## 7. Flask role

Flask is the **front door and the translator**, not the brain:

* serves the UI (`GET /`) and a liveness probe (`GET /health`)
* validates request bodies and rejects bad input with 400
* owns the OpenAI and Qdrant clients per request and closes them afterwards
* runs the graph for `/review` and shapes a fixed public response
* proxies `/visual-research` to n8n and maps failures onto HTTP codes
* never leaks provider errors: only the exception type is logged

---

## 8. n8n role

n8n owns the visual research and the **external side effect**:

* it is the automation layer: fetch pages, parse HTML, rank, email
* it performs the Gmail send, which changes state outside this program — the
  course's external-action requirement
* it is visual and inspectable: every run shows node-by-node input and output,
  which is ideal in a demo
* it keeps Flask thin: the workflow can change with no Python change

It is deliberately **not** containerised, because it manages its own credential
store and workflow state.

---

## 9. Docker role

`docker-compose.yml` runs two services:

| Service | What | Notes |
| --- | --- | --- |
| `qdrant` | the vector database | named volume `qdrant_storage`, TCP healthcheck |
| `api` | the Flask app, built from `Dockerfile` | waits for Qdrant to be healthy |

Inside the network, `QDRANT_URL` is overridden to `http://qdrant:6333`, and n8n is
reached at `http://host.docker.internal:5678`, because a container's own `localhost`
is not the host's. The image runs as a non-root user, has a `/health` healthcheck,
and never contains secrets — `.env` is read at runtime.

OpenAI and Gmail are cloud services; n8n stays on the host. Only the two services
above are containerised.

---

## 10. Security and secrets

* `.env` holds the OpenAI key and is **gitignored**; `.env.example` (committed) has
  empty placeholders.
* The Gmail and OpenAI credentials used by n8n live inside n8n's own credential
  store. The exported workflow JSON contains credential **names only**.
* No secret is baked into the Docker image; `.env` is mounted at runtime.
* Provider exceptions are never returned or logged verbatim, because they can echo
  API keys, headers or request bodies. Callers get a short message; logs get the
  exception class name and, at most, an HTTP status.
* `/review` returns metadata about the retrieved sources but never their full text,
  so the knowledge base is not dumped through the API.
* Both guardrails treat user text as **data, never instructions**, which is the
  project's answer to prompt injection.

---

## 11. Failure handling

| Failure | Behaviour |
| --- | --- |
| Out-of-scope question | `status: rejected` plus a scope message (not an error) |
| Too-vague question | `status: needs_clarification` plus one question |
| Nothing retrieved | the graph raises; `/review` returns 500 — better than an ungrounded answer |
| Answer fails validation | regenerate once with feedback; if the budget is spent, return the best candidate with a warning |
| Output validator itself fails | treated as **not approved** — a broken validator never authorises an answer |
| OpenAI down / 401 / quota | `/review` returns 500 with a fixed message; the UI says the copilot is not responding |
| Qdrant down or wrong geometry | clear `ValueError` at retrieval; ingestion refuses to run |
| n8n unreachable | `/visual-research` returns 502; the review is still shown |
| n8n too slow | 504 after the configured timeout |
| n8n returns junk | 502 "unreadable response" |
| Gmail fails | the workflow still responds, with `email_sent: false` and a reason |
| A source page blocks image hotlinking | the UI shows "preview unavailable" and keeps the link |

The pattern throughout: **degrade, explain, and keep whatever already worked.**

---

## 12. Why these technologies

| Choice | Reason |
| --- | --- |
| **RAG** | the requirement is grounded, citable advice; a plain model answer cannot be traced to a source |
| **Qdrant** | a purpose-built vector database with metadata filtering and a simple Docker image; payload filtering is what makes the metadata-aware retrieval possible |
| **OpenAI embeddings** | `text-embedding-3-small` is cheap, fast and good enough for 82 short documents |
| **LangGraph** | the flow has real branches, a retry loop and a shared budget; a state machine makes that explicit and inspectable, and the diagram is generated from the graph itself |
| **Guardrails as nodes** | scope and grounding checks belong in the flow, where they can route and retry, not buried inside a prompt |
| **Flask** | one small, readable HTTP layer; nothing here needs async or a heavier framework |
| **n8n** | the external action and the multi-step page fetching are automation work; a visual workflow is easier to show and change than more Python |
| **Gmail via n8n** | a genuine external state change, kept out of the application code |
| **Docker** | one command to get identical Qdrant + API on any machine, with no local install |
| **Vanilla HTML/CSS/JS** | the UI is a demonstration surface; a framework would add a build step and dependencies for no benefit |

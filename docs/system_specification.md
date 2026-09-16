# Product Design Copilot — System Specification

**Version:** 1.1 · **Date:** 2026-09-16

---

## 1. Project goal

The Product Design Copilot reviews Product Design and UX problems and answers **only from a
curated knowledge base**, never from unconstrained model memory.

It is experienced as **one assistant in one conversation**. The user asks a single UX question
and receives a single combined answer containing:

1. a **grounded UX review** — what seems problematic, why it matters, and what to improve,
   citing the knowledge units it used;
2. the **sources** behind that review;
3. **visual references** — real-world examples of the recommendation, found automatically;
4. an optional action to **email** that research.

Behind that single answer the backend uses two endpoints, chained by the frontend without any
user action:

* `POST /review` runs a LangGraph state machine that guards the input, retrieves relevant
  knowledge units from Qdrant, generates a review, validates the output against the retrieved
  sources, and retries when validation fails.
* `POST /visual-research` is called **automatically** after a completed review. Flask delegates
  to an n8n workflow that fetches the cited source pages, extracts visual candidates, ranks them
  with OpenAI, optionally emails the result via Gmail, and returns structured JSON.

These are implementation boundaries, not two user-facing tools: the user never sees, fills in
or triggers the research inputs.

The design goal throughout is **source grounding**: every claim in a review must be traceable to
a retrieved knowledge unit, and unsupported answers are blocked or flagged rather than returned
as fact.

---

## 2. Architecture

```
Browser — conversation UI  (app/templates, app/static)
   |  one turn = POST /review, then automatically POST /visual-research
   |  JSON over HTTP
   v
Flask API  (app/api.py)
   |-- GET  /                 --> serves the conversation UI
   |-- GET  /health
   |-- POST /review           --> LangGraph StateGraph --> OpenAI + Qdrant (RAG)
   +-- POST /visual-research  --> n8n webhook --> page fetch --> OpenAI ranking --> Gmail
```

See `docs/diagram_architecture.png` (source: `docs/diagram_architecture.mmd`) and
`docs/langgraph_visualization.png`, which is rendered directly from the compiled graph by
`scripts/export_graph_diagram.py`.

Component responsibilities:

| Layer | Responsibility |
|---|---|
| Frontend (`app/templates/index.html`, `app/static/app.js`, `app/static/styles.css`) | Conversation UI; chains the review and the research into one turn; derives the research input; renders one combined answer |
| Flask (`app/api.py`) | HTTP surface, serving the UI, input validation, error mapping, response shaping |
| LangGraph (`app/graph/product_design_graph.py`) | Orchestration, guardrails, retrieval, generation, evaluation |
| Retrieval (`app/graph/retrieval_metadata.py`, `scripts/test_retrieval.py`) | Embedding, Qdrant search, metadata filtering and reranking |
| Ingestion (`scripts/ingest_knowledge_base.py`) | Markdown to payload to embedding to Qdrant point |
| n8n (`n8n/product-design-visual-research.json`) | Visual research workflow, OpenAI ranking, Gmail delivery |

---

## 3. Product flow

### One conversational turn

```
user message
   |
   v
POST /review
   |-- rejected ............ render the scope message        -> turn ends, no research call
   |-- needs_clarification . render the clarifying question  -> turn ends, no research call
   +-- completed
          |  render the review and its source chips
          |  derive the research input in the browser
          v
       POST /visual-research            (automatic - no user action)
          |
          v
       render "See how this is handled in practice" inside the SAME assistant message
          |
          v
       secondary actions: "Email this research" · "View retrieval details"
```

Visual research is gated on `status == "completed"`: a rejected or clarification turn has no
recommendation to research, so no request is made.

### Conversation UI

Plain HTML, CSS and JavaScript served by `GET /` — no framework and no build step.

| Element | Behaviour |
|---|---|
| Header | Brand plus a status chip that polls `GET /health` every 30 s |
| Empty state | Welcome text and three example prompts that fill the composer |
| Composer | Sticky at the bottom; Enter sends, Shift+Enter adds a line; disabled while a turn runs |
| User message | Right-aligned bubble |
| Assistant message | Built in place, with progress text: *Reviewing the UX…*, then *Finding relevant visual examples…* |
| History | Every turn is appended; earlier turns stay visible. Nothing is persisted across page loads |

Each completed assistant message renders, in order:

1. **Review** — the answer text, with its `- ` and `1.` lines rendered as real lists.
2. **Sources** — one compact chip per retrieved unit (label, title, host), linking to the first
   URL the unit cites.
3. **Visual references** — at most five examples, each with a preview image, source title, *why
   it is relevant*, *takeaway* and links. With no results the section reads *"No strong visual
   references found for this recommendation."*
4. **Secondary actions** — see below.

User-visible copy never names Flask, n8n, Qdrant, LangGraph or endpoint paths; the user
experiences one assistant.

### Deriving the research input

`/review` returns prose rather than a structured issue/principle pair, so the browser derives
the `/visual-research` body only from what the review states reliably:

| Field | Derived from |
|---|---|
| `issue` | the user's own question |
| `principle` | the `title` of the top-ranked retrieved unit, falling back to `metadata.detected_category` |
| `source_urls` | every `http(s)` URL found in the retrieved units' `source_url` **and** `source` fields, deduplicated, first six |
| `email` | omitted — only sent by the email action |

Both `source` and `source_url` may be strings or lists (ingestion derives lists from a unit's
*Sources* section), and the frontend handles both shapes. If no principle or no URL can be
derived, **no request is sent** and the neutral no-references message is shown instead of
invented input. If the research call fails, the review remains on screen with a short note in
place of the examples.

### Secondary actions

* **Email this research** — reveals an inline address field and re-sends `POST
  /visual-research` with the stored `issue`, `principle` and `source_urls` plus `email`. The
  n8n workflow emails as part of a research run, so this deliberately reuses the existing
  contract rather than adding an endpoint. The result is shown inline: *Sent to …* when
  `email_sent` is true, otherwise the workflow's `email_reason`.
* **View retrieval details** — collapsed by default. Shows review status, generation attempts,
  detected platform and category, filters applied, fallback flag, research status, topic,
  principle used, reference count, and the full source list with provenance. Diagnostic only;
  not part of the answer hierarchy.

### Frontend safety

* Every API value is inserted as text (`textContent`), never parsed as HTML.
* Only `http(s)` values become links, opened with `rel="noopener noreferrer"`.
* Preview images load with `referrerpolicy="no-referrer"`; a blocked or broken image is
  replaced by a *preview unavailable* placeholder while the link remains.
* Requests use `AbortController` timeouts (300 s review, 200 s research) and map transport,
  timeout and malformed-response failures to plain-language messages.

---

## 4. LangGraph state

`ReviewState` is a `TypedDict` with 20 fields, grouped by concern:

| Group | Fields |
|---|---|
| Input | `user_query` |
| Input guardrail | `input_allowed`, `input_guardrail_reason` |
| Context analysis | `context_sufficient`, `clarification_question` |
| Retrieval metadata | `detected_platform`, `detected_category`, `preferred_evidence_levels`, `retrieval_filters_applied`, `retrieval_fallback_used`, `retrieval_fallback_reason`, `retrieval_broad_search_used` |
| Retrieval result | `retrieved_knowledge` |
| Generation | `answer`, `retry_count` |
| Output guardrail | `output_allowed`, `output_guardrail_reason` |
| Evaluation | `evaluation_passed`, `evaluation_feedback`, `best_answer`, `best_score` |

`initial_state(query)` rejects an empty query and seeds every field, so no node reads an
undefined key. `retry_count` counts **completed** generation attempts including the first and is
capped by `MAX_ATTEMPTS = 2`. `best_answer` / `best_score` retain the highest-scoring candidate
across attempts so the fallback path returns the best answer produced, not merely the last one.

---

## 5. Nodes

Nine nodes, all defined inside `build_graph(client, qdrant)` so the OpenAI and Qdrant clients are
caller-owned and importing the module performs no I/O.

| Node | Purpose |
|---|---|
| `input_guardrail` | Deterministic regex block for explicit role-override and crypto-advice phrasings, then an LLM scope classifier returning `input_allowed` + `reason` |
| `scope_message` | Returns the fixed out-of-scope message |
| `analyze_input` | Decides `context_sufficient`; also runs rule-based metadata detection on the query |
| `clarify_context` | Produces exactly one clarification question |
| `retrieve_knowledge` | Embeds the query, runs Qdrant search with metadata filtering, raises if nothing is retrieved |
| `generate_review` | Generates the review from the retrieved units; on a retry it also receives the previous answer and the revision feedback |
| `output_guardrail` | Validates the answer: deterministic citation-label check plus an LLM check of five boolean criteria; computes a candidate score |
| `evaluate_answer` | Independent evaluation on four boolean criteria; updates the best candidate |
| `validation_fallback` | Appends an explicit "could not be fully validated" warning to the best answer |

### Model usage

| Purpose | Model |
|---|---|
| Guardrails, analysis, generation, evaluation | `gpt-4.1-mini`, `temperature=0.2`, `max_tokens=1600` |
| Embeddings | `text-embedding-3-small`, 1536 dimensions |

Decision nodes request `response_format={"type": "json_object"}` and validate the parsed object
through `read_decision()`, which raises unless every expected field is a real boolean.

---

## 6. Conditional edges

Four routers, registered with `add_conditional_edges`:

| Router | From | Outcomes |
|---|---|---|
| `route_input_guardrail` | `input_guardrail` | `analyze_input` if allowed, else `scope_message` |
| `route_input` | `analyze_input` | `retrieve_knowledge` if context sufficient, else `clarify_context` |
| `route_output_guardrail` | `output_guardrail` | `evaluate_answer` if allowed; `generate_review` to retry; `validation_fallback` once `retry_count >= MAX_ATTEMPTS` |
| `route_evaluation` | `evaluate_answer` | `END` if passed; `generate_review` to retry; `validation_fallback` when the budget is spent |

Static edges: `START -> input_guardrail`, `retrieve_knowledge -> generate_review`,
`generate_review -> output_guardrail`, and `scope_message`, `clarify_context`,
`validation_fallback` -> `END`. The compiled graph has 9 nodes and 16 edges, 10 of them
conditional.

Both retry paths re-enter `generate_review` and share one generation budget, so a failing answer
cannot loop indefinitely.

---

## 7. Guardrails

### Input guardrail

* **Deterministic layer** — anchored regexes reject explicit instruction-override commands
  ("ignore all previous instructions", "act as a financial advisor") and the crypto
  "which coin should I buy" pattern. Anchoring is deliberate: a UX question that *quotes* an
  injection example (legitimate for AI-product UX work) still reaches the classifier.
* **LLM layer** — a scope classifier that admits UX, product design, interaction design, flows,
  forms, navigation, accessibility, dashboards, complex systems, data visualization and AI product
  UX, including finance and healthcare **interfaces**, while rejecting financial or medical
  advice, trivia and unrelated coding. The prompt explicitly instructs that a vague or brief
  question is *not* grounds for rejection — missing context is handled downstream by
  `analyze_input`, not by the scope gate.

The user question is passed as JSON **data**, with the instruction that it is never to be treated
as instructions.

### Output guardrail

* **Deterministic layer** — rejects an empty answer, and extracts every `K<n>` citation label
  from the answer, failing any label not present in the retrieved units. This catches fabricated
  citations without a model call.
* **LLM layer** — five booleans: `in_scope`, `supported_sources`, `grounded`,
  `contextual_guidelines`, `acknowledges_uncertainty`, plus concrete `feedback`.

If the validation call itself fails, the exception is caught and converted into a **failure**,
scoring 0 — a broken validator can never silently authorize an answer, and raw API errors are
never surfaced. Scoring weights `grounded` and `supported_sources` triple, and a fully validated
answer is pinned to 100 so it always outranks an unvalidated candidate.

---

## 8. RAG architecture

### Knowledge base

82 Markdown knowledge units across 11 categories (`knowledge-base/01-...` through `11-...`). Each
unit carries YAML frontmatter (`title`, `category`, `applies_to`, `evidence_level`, `tags`,
optionally `source`/`source_url`) and seven required sections: *Principle*, *Why it matters*,
*Look for*, *Review questions*, *Possible improvements*, *Context and exceptions*, *Sources*.

Ingestion validates all of this and **fails the unit** rather than importing a malformed one —
including a frontmatter `category` that disagrees with its folder.

### Chunking strategy

**One knowledge unit = one Qdrant point.** There is no character- or token-based splitting.

This is a deliberate, declared choice, not an omission: all 82 units carry
`chunk_strategy: "standalone_semantic_unit"` in their frontmatter, and the schema is documented
in `knowledge-base/SCHEMA.md`. Each unit is already a single self-contained,
human-curated UX principle of bounded size, so unit-level granularity keeps every retrieved
result independently meaningful and directly citable. Sub-splitting would fragment a principle
from its exceptions and break the `[K<n>]` citation contract the output guardrail enforces.

The **embedded text** is narrower than the stored text: it is the title plus the six guidance
sections, deliberately **excluding** the *Sources* bibliography, so citations and URLs do not
distort semantic similarity. The full body is still stored in the payload for generation.

Point IDs are `uuid5(NAMESPACE_URL, "product_design_knowledge/<project-relative path>")`, making
re-ingestion an idempotent upsert.

### Embeddings and Qdrant

| Property | Value |
|---|---|
| Model | `text-embedding-3-small` |
| Dimensions | 1536 |
| Distance | Cosine |
| Collection | `product_design_knowledge` |
| Vector | unnamed (single) |
| Points | 82 |
| `TOP_K` | 5 |

Both the ingestion and retrieval paths assert the collection really is an unnamed 1536-dimension
Cosine vector before use, and embeddings are checked for correct length and finite values.

### Metadata filtering

`detect_metadata()` applies conservative, rule-based (non-LLM, no extra API call) detection:

* **Platform** — `mobile` from `mobile|ios|android|smartphone`, explicitly cancelled by
  `desktop` or `not/non-mobile`.
* **Category** — only three high-precision mappings (`accessibility`,
  `dashboards-data-visualization`, `human-ai-interaction`). If a query matches **more than one**,
  the category is left `None` rather than guessed.
* **Evidence** — a preference list (`official-standard`, `research-backed`, `official-guideline`,
  `established-ux-guideline`) used only as a ranking bonus.

Retrieval always runs a **broad semantic search** first. When a filter exists, a second filtered
search runs and `merge_candidates()` combines them: filtered hits must score within `0.06` of the
broad top-K floor to qualify, bonuses are added (category `+0.04`, mobile `+0.025`, preferred
evidence `+0.005`), and **the single best broad semantic hit is force-retained** if reranking
would have dropped it. Metadata therefore nudges ranking but can never starve a query of its
best semantic match. There is no hard evidence-level exclusion filter.

The state records exactly what happened — `retrieval_filters_applied`, `retrieval_fallback_used`,
`retrieval_fallback_reason` — and `/review` exposes it under `metadata`.

### Source grounding

`build_context()` labels each retrieved unit `[K1]`-`[K5]` with its full text and attribution.
The generation prompt must cite those labels; the output guardrail rejects any label outside the
retrieved set; the evaluation node independently re-checks grounding and source integrity. The
API returns per-source `label`, `title`, `category`, `evidence_level`, `source`, `source_url` —
and deliberately **not** the unit's full `text`.

---

## 9. Flask endpoints

The frontend is the normal caller of both POST endpoints: `/review` for every user message,
and `/visual-research` automatically after each completed review (plus once more per email
action). Both remain ordinary JSON endpoints and can be called directly, which is how the
automated tests exercise them.

### `GET /`

Serves the conversation UI: `app/templates/index.html`, which loads `app/static/styles.css`
and `app/static/app.js`. Flask resolves those folders inside the `app` package because the app
is created with `Flask(__name__)`.

### `GET /health`

`200 {"status": "ok"}`. Used by the container healthcheck and by the UI status chip.

### `POST /review`

Request: `{"query": "<non-empty string>"}`

Response `200` — a fixed public shape, never the raw graph state:

```json
{
  "status": "completed | needs_clarification | rejected",
  "answer": "...", "message": null, "clarification_question": null,
  "sources": [{"label": "K1", "title": "...", "category": "...",
               "evidence_level": "...", "source": "...", "source_url": "..."}],
  "generation_attempts": 1,
  "metadata": {"detected_platform": "mobile", "detected_category": null,
               "filters_applied": [{"field": "applies_to", "match": {"text": "mobile"}}],
               "fallback_used": true}
}
```

`400` on a non-object body, missing/non-string/empty `query`. `500` returns a generic message;
the exception **type only** is logged, because provider exceptions can carry credentials.

### `POST /visual-research`

Request: `{"issue": str, "principle": str, "source_urls": [str, ...], "email": str?}`

Flask validates, forwards to the n8n webhook over `httpx`, and passes the workflow's JSON back
through unchanged:

```json
{"status": "completed", "topic": "...", "issue": "...", "principle": "...",
 "examples": [{"source_title": "...", "source_url": "...", "visual_url": "...",
               "why_relevant": "...", "takeaway": "..."}],
 "email_sent": true, "email_reason": "Sent"}
```

Flask performs **no** research logic: no fetching, extraction, ranking or emailing.

| Condition | Status |
|---|---|
| Invalid input | `400 {"error"}` |
| n8n unreachable | `502 {"error"}` |
| n8n timeout | `504 {"error"}` |
| n8n non-2xx | `502 {"error", "upstream_status"}` |
| n8n non-JSON / non-object body | `502 {"error"}` |

A `null` email is treated as "not provided"; any other non-string or blank value is a `400`.

---

## 10. n8n workflow

**Name:** Product Design Copilot - Visual UX Research · **ID:** `KobpzSliwYI4itBS` ·
**Export:** `n8n/product-design-visual-research.json` (16 nodes, credentials stripped to names)

**Path:** `POST /webhook/product-design-visual-research`, `responseMode: responseNode`.

**Trigger in the product flow:** the workflow is never started by the user directly. The
conversation UI calls `POST /visual-research` after a completed review, with the issue,
principle and source URLs derived from that review (section 3), and Flask forwards the body to
this webhook.

| Stage | Node(s) | Behaviour |
|---|---|---|
| Webhook | `POST Webhook` | Receives the JSON body |
| Validation | `Normalize Input`, `Input Valid?` | Re-validates `issue`, `principle`, `source_urls`; every URL must be `http(s)`. Invalid goes straight to the response node as `400 validation_error` |
| Fetch | `Prepare Sources`, `Fetch Source Page`, `Collect Source Results` | Retrieves each trusted source page |
| Processing | `Extract Visual Candidates`, `Normalize Candidates`, `Has Candidates?` | Extracts image candidates, normalizes and deduplicates |
| Ranking | `Rank with OpenAI` | LLM selects and justifies the most relevant visuals |
| Build | `Build Final Response` | Accepts only candidate IDs that actually exist, deduplicates by `visual_url`, requires non-empty `why_relevant` and `takeaway`, caps at 5 |
| Email | `Prepare Email`, `Send Email?`, `Send Research Email`, `Record Email Result` | Optional Gmail delivery |
| Response | `Respond to Webhook` | Returns the body with `email_sent` / `email_reason` defaulted, using `http_status` as the HTTP code |

**Branching:** two IF nodes (`Input Valid?`, `Has Candidates?`) plus the `Send Email?` gate.

**Statuses:** `completed`, `no_visual_references`, `validation_error` (400), `ranking_error` (502).

### External Gmail action

`Prepare Email` decides whether to send and records a precise reason when it does not:
*No email provided* · *Invalid email address* · *Research did not complete*. The HTML body is
built with explicit escaping of `&`, `<`, `>`, `"` and `'` on every interpolated value, and the
subject is stripped of CR/LF to prevent header injection. `Record Email Result` sets `email_sent`
only when Gmail returns a non-empty message `id`, otherwise `Gmail send failed`. A failed send
therefore **never** misreports success and never fails the research response.

---

## 11. Docker architecture

| Service | Image / build | Notes |
|---|---|---|
| `api` | built from `Dockerfile` | Python 3.12-slim, non-root uid 10001, `HOST=0.0.0.0`, healthcheck on `/health` |
| `qdrant` | `qdrant/qdrant:v1.19.0` | Named volume `qdrant_storage`, TCP readiness healthcheck; `api` waits for `service_healthy` |

**Not containerised, by design:** OpenAI and Gmail are cloud services. **n8n stays external** —
it is an independently managed local instance with its own credential store and workflow state;
folding it into this stack would duplicate that setup for no benefit. The container reaches it
via `host.docker.internal:5678`, with `extra_hosts: host.docker.internal:host-gateway` so this
also resolves on Linux.

**Secrets** are never written into the image or the compose file. `OPENAI_API_KEY` arrives
through `env_file: .env`, which is gitignored and excluded by `.dockerignore`.

Two configuration details that are easy to get wrong and are handled explicitly:

1. The compose file pins `name: product-design-copilot`, because the project directory name is
   non-ASCII and Compose cannot derive a valid project name from it.
2. The container's webhook URL is interpolated from `N8N_WEBHOOK_URL_FOR_CONTAINER`, **not**
   from `N8N_VISUAL_RESEARCH_WEBHOOK_URL`. Compose interpolates `${...}` out of `.env`, so
   reusing that name would inject the host-only value `localhost:5678`, which is unreachable
   from inside the container.

---

## 12. Error handling

The consistent rule: **fail closed, and never leak internals.**

| Site | Behaviour |
|---|---|
| `/review` | Any exception becomes `500` with a generic message; only the exception *type* is logged |
| `/visual-research` | Transport, timeout, non-2xx and unreadable-body each map to a distinct clean status; the upstream body is never forwarded |
| Output guardrail | A failed validation call is treated as a validation **failure**, not a pass |
| `retrieve_knowledge` | Raises when retrieval returns nothing, rather than generating ungrounded text |
| Retry budget | Shared across both retry paths and capped at `MAX_ATTEMPTS = 2` |
| Unvalidated answer | Returned only with an explicit `VALIDATION_WARNING` appended |
| Ingestion | Per-file failures are reported and skipped; an unconfirmed Qdrant write stops the run; a summary always prints |
| CLI | Prints exception type and HTTP status only, never the raw API error |

---

## 13. Testing

| Suite | Type | Coverage |
|---|---|---|
| `scripts/test_api.py` | offline, mocked | `/health`, completed / clarification / rejected, 13 invalid bodies, error-leak check |
| `scripts/test_visual_research_api.py` | offline, `httpx.post` patched | valid, no-email, missing issue, empty `source_urls`, unreachable, timeout, malformed JSON, non-2xx, config-driven URL, `/review` regression |
| `scripts/test_metadata_retrieval_rules.py` | offline | metadata detection rules |
| `scripts/test_api_live.py` | live | real graph, OpenAI + Qdrant |
| `scripts/test_visual_research_live.py` | live | real Flask over HTTP to real n8n, including the Gmail branches |
| `scripts/test_metadata_retrieval.py` | live | real retrieval, stops before generation |
| `scripts/test_retrieval.py`, `scripts/test_rag_answer.py` | CLI + **production modules** | also export `retrieve_units`, `build_context`, `SYSTEM_INSTRUCTION` |

Offline total: **20 tests**, passing on the host. Inside the compose container 18 pass as-is:
`test_a_valid_request` and `test_b_valid_request_without_email` assert the **default** webhook
URL, while compose deliberately sets `N8N_VISUAL_RESEARCH_WEBHOOK_URL` to the
`host.docker.internal` address. Run with that variable cleared
(`docker compose exec -e N8N_VISUAL_RESEARCH_WEBHOOK_URL= api python -m unittest ...`) all 20
pass. This is test isolation, not an application defect: the app correctly uses the configured
URL. The error-path tests
patch `httpx.post` rather than injecting a stub runner, so the real error-mapping code is
exercised, and they assert that planted secret-like strings never reach the response.

**Frontend.** The conversation UI has no committed automated suite. It was verified in headless
Chrome against both stubbed and real services, covering: a completed turn with automatic
research, clarification and rejection (asserting zero research calls), a no-results research
response, the email action, two consecutive turns, and layout at desktop, tablet and phone
widths. See `docs/SUBMISSION_CHECKLIST.md` for the recorded verification.

---

## 14. Known limitations

1. **Ingestion does not create the Qdrant collection.** It verifies an existing collection and
   fails otherwise. Creating it is a documented manual step (`docs/RUNBOOK.md`, step F).
2. **Production code lives in `scripts/test_*.py`.** `app/` imports `retrieve_units`,
   `display_value` and `PROJECT_ROOT` from `scripts/test_retrieval.py`, and `LLM_MODEL`,
   `SYSTEM_INSTRUCTION`, `build_context` from `scripts/test_rag_answer.py`. Functionally correct,
   but the names misrepresent these as throwaway tests. Renaming is a deliberate future refactor.
3. **Flask development server.** `app.api` runs Flask's built-in server. Adequate for the project
   scope; a production deployment would front it with gunicorn or waitress.
4. **Synchronous `/visual-research`.** The client blocks for the whole workflow (typically
   5-45 s); the 120 s timeout is configurable but there is no async or job-polling mode.
5. **n8n error detail is not forwarded.** An n8n `ranking_error` reaches the client as a generic
   `502`; the detail is only in the Flask log and the n8n execution record.
6. **n8n is not in the compose stack** and must be started and activated separately.
7. **No conversation memory.** The UI keeps earlier turns on screen, but every question is sent
   to `/review` on its own; an answer to a clarification question is treated as a new, unrelated
   question, and history is lost on reload.
8. **Metadata category detection covers 3 of 11 categories**, intentionally conservative to avoid
   mis-filtering.
9. **English-only** knowledge base and prompts.
10. **The research principle is derived heuristically.** Because `/review` returns prose, the UI
    uses the top retrieved unit's title as the principle. That unit is the strongest retrieval
    match, not necessarily the recommendation the user cares most about.
11. **A full turn is slow.** The review makes several model calls and the research then fetches
    and ranks pages, so a completed turn typically takes tens of seconds end to end.
12. **The email action re-runs the research.** The workflow only emails as part of a run, so
    sending costs a second fetch-and-rank and may return slightly different examples from the
    ones on screen.
13. **No automated frontend tests are committed;** the UI was verified manually and in headless
    Chrome.
14. **Two offline tests read ambient configuration.** The webhook-URL assertions in
    `scripts/test_visual_research_api.py` do not isolate `N8N_VISUAL_RESEARCH_WEBHOOK_URL`, so
    they fail wherever it holds a non-default value (as in the compose container). Patching the
    variable out of `os.environ` in those tests would remove the dependency.

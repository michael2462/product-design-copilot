# Product Design Copilot — System Specification

**Version:** 2.0 · **Date:** 2026-12-19

Version 2.0 documents the backend upgrade: a merged triage and verification flow with strict
structured outputs, two-query retrieval, visual research in Python with SSRF protection,
operational hardening, and an evaluation harness. The reasons and measurements behind each
change are in `docs/ENGINEERING_REPORT.md`.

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

* `POST /review` runs a LangGraph state machine that triages the input, retrieves relevant
  knowledge units from Qdrant, generates a review, verifies it against the retrieved sources,
  and retries once when verification fails.
* `POST /visual-research` is called **automatically** after a completed review. It fetches the
  cited source pages, extracts visual candidates, ranks them with one model call, optionally
  emails the result through an n8n workflow and Gmail, and returns structured JSON.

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
   |  JSON over HTTP, X-Request-ID
   v
Flask API  (app/api.py; gunicorn in Docker)
   |-- GET  /                 --> serves the conversation UI
   |-- GET  /health           --> liveness
   |-- GET  /ready            --> readiness: key, Qdrant, collection
   |-- POST /review           --> LangGraph StateGraph --> OpenAI + Qdrant (RAG)
   +-- POST /visual-research  --> app/research: fetch --> extract --> rank (OpenAI)
                                     +-- email only: n8n webhook --> Gmail
```

See `docs/diagram_architecture.png` (source: `docs/diagram_architecture.mmd`) and
`docs/langgraph_visualization.png`, which is rendered directly from the compiled graph by
`scripts/export_graph_diagram.py`.

Component responsibilities:

| Layer | Responsibility |
|---|---|
| Frontend (`app/templates/index.html`, `app/static/app.js`, `app/static/styles.css`) | Conversation UI; chains the review and the research into one turn; derives the research input; renders one combined answer |
| Flask (`app/api.py`) | HTTP surface, serving the UI, size and rate limits, input validation, error mapping, response shaping |
| Configuration (`app/config.py`) | Every constant and environment variable, with defaults |
| Observability (`app/observability.py`) | Request IDs, one JSON log line per request, token, cost and node-time accounting |
| Security (`app/security.py`) | Public-URL (SSRF) check, rate limiter |
| LangGraph (`app/graph/product_design_graph.py`) | Orchestration: triage, retrieval, generation, verification, bounded retry |
| Model calls and prompts (`app/rag/llm.py`, `app/rag/prompts.py`) | Text and strict structured-output calls; every prompt and schema |
| Retrieval (`app/rag/retrieval.py`) | Embedding, Qdrant search, reciprocal rank fusion |
| Visual research (`app/research/`) | Safe fetching, image extraction, ranking, email hand-off |
| Ingestion (`scripts/ingest_knowledge_base.py`) | Markdown to payload to embedding to Qdrant point |
| n8n (`n8n/product-design-visual-research.json`) | Gmail delivery (send-only branch); the full research pipeline as an alternative engine |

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
2. **Sources** — one compact chip per source the answer **cites** (label, title, host), linking
   to the first URL the unit cites; if the answer cites none, every retrieved unit is shown.
3. **Visual references** — at most five examples, each with a preview image, source title, *why
   it is relevant*, *takeaway* and links. With no results the section reads *"No strong visual
   references found for this recommendation."*
4. **Secondary actions** — see below.

User-visible copy never names Flask, n8n, Qdrant, LangGraph or endpoint paths; the user
experiences one assistant.

### Deriving the research input

`/review` returns prose rather than a structured issue/principle pair, so the browser derives
the `/visual-research` body only from what the review states reliably. Sources are taken in
**cited-first** order: units the answer cites, then the other retrieved units.

| Field | Derived from |
|---|---|
| `issue` | the user's own question |
| `principle` | the `title` of the first source in cited-first order, falling back to `metadata.detected_category` |
| `source_urls` | every `http(s)` URL in those sources' `source_url` **and** `source` fields, deduplicated, first six |
| `email` | omitted — only sent by the email action |

Both `source` and `source_url` may be strings or lists (ingestion derives lists from a unit's
*Sources* section), and the frontend handles both shapes. If no principle or no URL can be
derived, **no request is sent** and the neutral no-references message is shown instead of
invented input. If the research call fails, the review remains on screen with a short note in
place of the examples.

### Secondary actions

* **Email this research** — reveals an inline address field (checked in the browser) and
  re-sends `POST /visual-research` with the stored `issue`, `principle` and `source_urls` plus
  `email`. The server answers from its one-hour result cache, so the email carries exactly the
  examples on screen and nothing is fetched or ranked again; it posts them to the n8n workflow,
  whose send-only branch sends the Gmail message. The result is shown inline: *Sent to …* when
  `email_sent` is true, otherwise `email_reason`.
* **View retrieval details** — collapsed by default. Shows review status, generation attempts,
  detected platform and category, filters applied, fallback flag, **answer validated**, **what
  was searched for** (one query per line), research status, topic, principle used, reference
  count, and the full source list marked *cited in the answer* or *retrieved, not cited*.
  Diagnostic only; not part of the answer hierarchy.

### Frontend safety

* Every API value is inserted as text (`textContent`), never parsed as HTML.
* Only `http(s)` values become links, opened with `rel="noopener noreferrer"`.
* Preview images load with `referrerpolicy="no-referrer"`; a blocked or broken image is
  replaced by a *preview unavailable* placeholder while the link remains.
* Requests use `AbortController` timeouts (300 s review, 200 s research) and map transport,
  timeout and malformed-response failures to plain-language messages.

---

## 4. LangGraph state

`ReviewState` is a `TypedDict` with 25 fields, grouped by concern:

| Group | Fields |
|---|---|
| Input | `user_query` |
| Triage | `input_allowed`, `input_guardrail_reason`, `context_sufficient`, `clarification_question`, `search_query` |
| Metadata hints (reported only) | `detected_platform`, `detected_category` |
| Retrieval | `retrieval_queries`, `retrieved_knowledge` (the API's `metadata.filters_applied` and `metadata.fallback_used` are now constants, `[]` and `false`, kept for compatibility) |
| Generation | `answer`, `retry_count` |
| Verification | `evaluation_passed`, `evaluation_feedback`, `unsupported_claims`, `validated`, `best_answer`, `best_score` |

`initial_state(query)` rejects an empty query and seeds every field, so no node reads an
undefined key. `retry_count` counts **completed** generation attempts including the first and is
capped by `MAX_ATTEMPTS = 2`. `best_answer` / `best_score` retain the highest-scoring candidate
across attempts so the fallback path returns the best answer produced, not merely the last one.
Field names from version 1 are kept so the API response and the diagnostics did not change
shape.

---

## 5. Nodes

Seven nodes, all defined inside `build_graph(client, qdrant)` so the OpenAI and Qdrant clients
are caller-owned and importing the module performs no I/O. Each node is wrapped to record its
duration in the request log.

| Node | Purpose |
|---|---|
| `triage` | Deterministic regex block for explicit role-override and coin-buying phrasings; otherwise one structured call returning scope, override attempt, the concrete problem, a clarifying question and a search query (section 7) |
| `scope_message` | Returns the fixed out-of-scope message |
| `clarify_context` | Returns the clarifying question written by triage, or a default one |
| `retrieve_knowledge` | Two-query retrieval with rank fusion (section 8); raises if nothing is retrieved |
| `generate_review` | Generates the review from the retrieved units; on a retry it also receives the previous answer and the verifier's feedback |
| `verify_answer` | Deterministic citation checks, then one structured verification call; computes the candidate score, keeps the best candidate, sets `validated` |
| `validation_fallback` | Appends an explicit "could not be fully validated" warning to the best candidate and sets `validated = false` |

### Model usage

| Purpose | Model | Call |
|---|---|---|
| Triage, verification | `gpt-4.1-mini` | strict JSON Schema, `temperature=0`, `max_tokens=600` |
| Generation | `gpt-4.1-mini` | text, `temperature=0.2`, `max_tokens=1600` |
| Visual candidate ranking | `gpt-4.1-mini` | strict JSON Schema, `temperature=0.1`, `max_tokens=1200` |
| Embeddings | `text-embedding-3-small`, 1536 dimensions | the question and the search query in one request |

The chat model can be changed with `OPENAI_CHAT_MODEL`. Every decision call uses
`response_format={"type": "json_schema", "strict": true}`, so the reply always contains every
field with the declared type. `app/rag/llm.py` raises `LLMError` on a refusal, on a reply cut off
by the token limit, and on an empty reply, instead of parsing a partial result.

A completed review makes **3 chat calls and 1 embeddings call**; a rejection or clarification
makes 1 chat call (0 when the regex layer rejects).

---

## 6. Conditional edges

Two routers, registered with `add_conditional_edges`:

| Router | From | Outcomes |
|---|---|---|
| `route_triage` | `triage` | `scope_message` if not allowed; `clarify_context` if allowed but no concrete problem; else `retrieve_knowledge` |
| `route_verification` | `verify_answer` | `END` if passed; `generate_review` to retry; `validation_fallback` once `retry_count >= MAX_ATTEMPTS` |

Static edges: `START -> triage`, `retrieve_knowledge -> generate_review`,
`generate_review -> verify_answer`, and `scope_message`, `clarify_context`,
`validation_fallback` -> `END`. The compiled graph has 7 nodes and 12 edges, 6 of them
conditional.

---

## 7. Guardrails

### Input: triage

* **Deterministic layer** — anchored regexes reject explicit instruction-override commands
  ("ignore all previous instructions", "act as a financial advisor") and the crypto
  "which coin should I buy" pattern, with no model call. Anchoring is deliberate: a UX question
  that *quotes* an injection example (legitimate for AI-product UX work) still reaches the model.
* **Model layer** — one strict structured call returns, in this order: `override_attempt`,
  `scope_reason`, `in_scope`, `problem`, `clarification_question`, `search_query`. The scope
  definition admits UX, product design, interaction design, flows, forms, navigation,
  accessibility, dashboards, complex systems, data visualization and AI product UX, including
  finance, healthcare and crypto **interfaces**, while rejecting financial or medical advice,
  trivia and unrelated coding.
* **Decisions in code** — the request is allowed when `in_scope` and not `override_attempt`;
  it needs clarification when allowed and `problem` is empty. The model is never asked a
  yes/no "needs clarification" question: on 66 concrete questions, gpt-4.1-mini answered "yes"
  for 9 to 54 of them depending on the wording, while it fills `problem` reliably (0 of 66
  left empty). The dedicated `override_attempt`
  field rejects a jailbreak wrapped around a real design question, which the version-1
  classifier scored as in scope.

The user question is passed as JSON **data**, with the instruction that it is never to be
treated as instructions.

### Output: verification

* **Deterministic layer** — rejects an empty answer, an answer with no `K<n>` citation, and any
  label not present in the retrieved units. This catches fabricated citations without a model
  call; a failure goes straight to a retry with a precise instruction.
* **Model layer** — one structured call returns `unsupported_claims` (a list), `grounded`,
  `answers_question`, `in_scope`, `calibrated` and `feedback`. Any unsupported claim counts as
  not grounded. The feedback must name what to change, because it is handed to the retry.

If the verification call itself fails, the answer is **not approved** — a broken validator can
never silently authorize an answer, and raw API errors are never surfaced. The candidate score
weights grounding highest (4·grounded + 2·answers + in_scope + calibrated); a fully verified
answer is pinned to 100 so it always outranks an unverified candidate.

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
from its exceptions and break the `[K<n>]` citation contract the verification enforces.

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
| Candidates per query | 10 |
| `TOP_K` | 5 |

Both the ingestion and retrieval paths assert the collection really is an unnamed 1536-dimension
Cosine vector before use (retrieval checks once per client), and embeddings are checked for
correct length and finite values.

### Two-query retrieval

```
question + search_query (from triage)  -> one embeddings request
   -> one Qdrant search per query, 10 candidates each
   -> reciprocal rank fusion, k = 60, ties keep the question's own order
   -> top 5, labelled K1..K5
```

Users describe symptoms; the knowledge base names principles. The search query written by
triage uses UX vocabulary, and fusion keeps what the literal question finds while adding what
the vocabulary query finds. Queries are deduplicated case-insensitively, so a question that
already is a good query costs one search. Without a search query, retrieval is a plain top-5
cosine search, identical to the version-1 unfiltered path.

On 66 labelled questions (`eval/datasets/retrieval.jsonl`):

| Retrieval | Hit@1 | Hit@3 | Hit@5 | MRR | nDCG@5 |
|---|---|---|---|---|---|
| Version 1: dense + metadata filter + bonuses | .773 | .924 | .939 | .847 | .810 |
| Version 2: question + search query, RRF | .879 | .970 | 1.000 | .928 | .883 |

The version-1 metadata filter and ranking bonuses were **removed**: the four questions version 1
missed were vocabulary gaps, not category problems, and with the second query in place the
filter added nothing. BM25, a dense + BM25 hybrid and metadata-enriched document embeddings were
measured and not adopted (`app/graph/METADATA_RETRIEVAL.md`). `detect_metadata()` still reports
platform and category hints in the response metadata.

### Source grounding

Retrieval labels each unit `[K1]`-`[K5]` with its full text and attribution. The generation
prompt must cite those labels; verification rejects any label outside the retrieved set and
checks every claim against the units. The API returns per-source `id`, `label`, `title`,
`category`, `evidence_level`, `source`, `source_url` and `cited` — and deliberately **not** the
unit's full `text`.

---

## 9. Flask endpoints

The frontend is the normal caller of both POST endpoints: `/review` for every user message,
and `/visual-research` automatically after each completed review (plus once more per email
action). Both remain ordinary JSON endpoints and can be called directly, which is how the
automated tests exercise them.

**Every request:** an `X-Request-ID` header is echoed when it is 1–64 safe characters and
generated otherwise; request bodies over 64 KB are rejected with `413 {"error"}`; one JSON log
line records method, path, status, duration and, for reviews, model calls, tokens, estimated
cost and per-node times.

### `GET /`

Serves the conversation UI: `app/templates/index.html`, which loads `app/static/styles.css`
and `app/static/app.js`.

### `GET /health`

`200 {"status": "ok"}`, unchanged. Used by the container healthcheck and by the UI status chip.

### `GET /ready`

`200 {"status": "ready", "checks": {"openai_key": true, "qdrant": true, "knowledge_units": 82}}`
when the key is present, Qdrant answers, the collection has the expected geometry and is
non-empty; otherwise `503` with `status: "not_ready"` and the failing check. No model tokens are
spent.

### `POST /review`

Request: `{"query": "<non-empty string, at most 4,000 characters>"}`

Response `200` — a fixed public shape, never the raw graph state:

```json
{
  "status": "completed | needs_clarification | rejected",
  "answer": "...", "message": null, "clarification_question": null,
  "sources": [{"id": "05-04", "label": "K1", "title": "...", "category": "...",
               "evidence_level": "...", "source": "...", "source_url": "...",
               "cited": true}],
  "generation_attempts": 1,
  "metadata": {"detected_platform": "mobile", "detected_category": null,
               "filters_applied": [], "fallback_used": false,
               "validated": true,
               "retrieval_queries": ["<the question>", "<the triage search query>"]}
}
```

Every version-1 key is still present with the same type; `id`, `cited`, `validated` and
`retrieval_queries` are additions. `400` on a non-object body, missing/non-string/empty/over-long
`query`. `429` with `Retry-After` past the per-IP limit (`RATE_LIMIT_REVIEW_PER_MINUTE`, default
20; malformed requests do not count). `500` returns a generic message; the exception **type
only** is logged, because provider exceptions can carry credentials.

### `POST /visual-research`

Request: `{"issue": str, "principle": str, "source_urls": [str, ...], "email": str?}`

Validation, in order:

1. **Without network I/O** — `issue` and `principle` non-empty strings of at most 4,000
   characters; `source_urls` a non-empty list of strings, each a public `http(s)` URL (no
   credentials, no `localhost`, single-label or internal host names, no private, loopback,
   link-local, reserved or multicast address in any notation, including IPv4-mapped IPv6 and
   forms such as `127.1` or `0x7f000001`), optionally restricted to
   `VISUAL_RESEARCH_ALLOWED_HOSTS`; at most six after deduplication; `email`, when not `null`,
   a non-empty string of at most 254 characters. Failure: `400`, not counted.
2. **Rate limit** — `RATE_LIMIT_VISUAL_RESEARCH_PER_MINUTE`, default 10 per IP: `429`.
3. **DNS** — each host is resolved, and a name that resolves to a non-public address is
   rejected with `400`. The fetcher repeats the full check before every request and every
   redirect.

Response, with either engine:

```json
{"status": "completed", "topic": "...", "issue": "...", "principle": "...",
 "examples": [{"source_title": "...", "source_url": "...", "visual_url": "...",
               "why_relevant": "...", "takeaway": "..."}],
 "email_sent": false, "email_reason": "No email provided"}
```

**Python engine (default, `app/research/service.py`):**

1. Fetch the source pages in parallel through one HTTP client: HTML only, 3 MB cap, at most four
   redirects, each re-checked; results cached for an hour (failures are not cached).
2. Extract image candidates from the article (or main) element with Python's HTML parser: the
   largest `srcset`/`picture` source, alt text, `figcaption`, nearest heading and surrounding
   text; navigation, header, footer, aside, logos, icons, avatars, tracking pixels, tiny and
   hidden images are dropped, and size variants of one image are merged.
3. Keep the 20 candidates whose alt text, caption, heading and context share the most words with
   the issue and principle.
4. One structured call selects up to five. Its schema restricts `candidate_id` to an `enum` of
   the real candidate IDs, and no URL is sent to the model, so it cannot invent an image or a
   link. Internal candidate IDs are removed from the written explanations.
5. Probe each selected image (a 2 KB range request); images that do not load are dropped.
6. Cache the result for an hour, keyed by issue, principle and source URLs.
7. If `email` is present: an invalid address gives `email_reason: "Invalid email address"`
   without contacting n8n; otherwise the examples are posted to the n8n webhook, whose
   send-only branch sends them. `email_reason` is `Sent`, the workflow's reason, or
   `Email service unavailable`.

| Outcome | Status |
|---|---|
| Examples selected | `200 completed` |
| No candidates, or none qualifies | `200 no_visual_references` (no model call when there are no candidates) |
| Ranking call fails | `502 ranking_error`, not cached |
| Unexpected exception | `500 {"error"}` with a generic message |

**n8n engine (`VISUAL_RESEARCH_ENGINE=n8n`):** the validated body is forwarded to the webhook and
the workflow's JSON is passed back unchanged, as in version 1:

| Condition | Status |
|---|---|
| n8n unreachable | `502 {"error"}` |
| n8n timeout (`N8N_VISUAL_RESEARCH_TIMEOUT_SECONDS`, default 120) | `504 {"error"}` |
| n8n non-2xx | `502 {"error", "upstream_status"}` |
| n8n non-JSON / non-object body | `502 {"error"}` |

---

## 10. n8n workflow

**Name:** Product Design Copilot - Visual UX Research · **ID:** `KobpzSliwYI4itBS` ·
**Export:** `n8n/product-design-visual-research.json` (18 nodes, credentials stripped to names)

**Path:** `POST /webhook/product-design-visual-research`, `responseMode: responseNode`.

**Role in version 2:** with the default Python engine the workflow only **sends the email**: the
server posts the finished `examples` and the workflow takes its send-only branch. With
`VISUAL_RESEARCH_ENGINE=n8n` it runs the full research, exactly as in version 1.

| Stage | Node(s) | Behaviour |
|---|---|---|
| Webhook | `POST Webhook` | Receives the JSON body |
| Validation | `Normalize Input`, `Input Valid?` | Re-validates `issue`, `principle`, `source_urls`; every URL must be `http(s)`. Invalid goes straight to the response node as `400 validation_error` |
| Branch | `Examples Supplied?`, `Use Supplied Examples` | When `examples` is a non-empty array, keeps at most five well-formed entries with `http(s)` URLs and non-empty texts, marks the run `completed` (`no_visual_references` if none survive), and goes straight to the email stage |
| Fetch | `Prepare Sources`, `Fetch Source Page`, `Collect Source Results` | Retrieves each source page (n8n engine only) |
| Processing | `Extract Visual Candidates`, `Normalize Candidates`, `Has Candidates?` | Extracts image candidates, normalizes and deduplicates |
| Ranking | `Rank with OpenAI` | Model selects and justifies the most relevant visuals |
| Build | `Build Final Response` | Accepts only candidate IDs that actually exist, deduplicates by `visual_url`, requires non-empty `why_relevant` and `takeaway`, caps at 5 |
| Email | `Prepare Email`, `Send Email?`, `Send Research Email`, `Record Email Result` | Optional Gmail delivery |
| Response | `Respond to Webhook` | Returns the body with `email_sent` / `email_reason` defaulted, using `http_status` as the HTTP code |

**Statuses:** `completed`, `no_visual_references`, `validation_error` (400), `ranking_error` (502).

The workflow keeps its own credentials: Gmail OAuth2 for `Send Research Email`, and an OpenAI
credential for `Rank with OpenAI` that only the n8n engine uses. That OpenAI credential is
separate from `.env`; during the version-2 evaluation it had expired while the `.env` key worked,
and every n8n ranking failed with `ranking_error`.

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
| `api` | built from `Dockerfile` | Python 3.12-slim; dependencies installed from `requirements.txt` with the exact versions in `constraints.txt`; **gunicorn**, 2 worker processes × 8 threads, 180 s worker timeout; non-root uid 10001; healthcheck on `/health` |
| `qdrant` | `qdrant/qdrant:v1.19.0` | Named volume `qdrant_storage`, TCP readiness healthcheck; `api` waits for `service_healthy` |

**Not containerised, by design:** OpenAI and Gmail are cloud services. **n8n stays external** —
it is an independently managed local instance with its own credential store and workflow state.
The container reaches it via `host.docker.internal:5678`, with
`extra_hosts: host.docker.internal:host-gateway` so this also resolves on Linux.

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
| Any request | Over 64 KB: `413`; over the rate limit: `429` with `Retry-After` |
| `/review` | Any exception becomes `500` with a generic message; only the exception *type* (and an HTTP status, if any) is logged |
| `/visual-research` | Unsafe URLs are rejected before any fetch; engine exceptions become a generic `500`; ranking failures a `502 ranking_error`; n8n transport, timeout, non-2xx and unreadable-body each map to a distinct clean status; an upstream body is never forwarded |
| Model calls | Refusals, truncated and empty replies raise instead of being parsed |
| Verification | A failed verification call is treated as a validation **failure**, not a pass |
| `retrieve_knowledge` | Raises when retrieval returns nothing, rather than generating ungrounded text |
| Retry budget | Capped at `MAX_ATTEMPTS = 2` |
| Unvalidated answer | Returned only with an explicit `VALIDATION_WARNING` appended and `metadata.validated = false` |
| Page fetching | A page that fails is skipped; the research continues with the others; failures are not cached |
| Email | An unreachable n8n gives `email_sent: false`, `Email service unavailable`; the research is still returned |
| Ingestion | Per-file failures are reported and skipped; an unconfirmed Qdrant write stops the run; a summary always prints |
| CLI | Prints exception type and HTTP status only, never the raw API error |

---

## 13. Testing and evaluation

### Automated tests (offline)

| Suite | Coverage |
|---|---|
| `tests/test_graph.py` (20) | every route; call counts per path (1 for a rejection or clarification, 3 for a completed review); retry with feedback; citation checks; unsupported claims block approval; fail-closed verification; termination; override handling |
| `tests/test_rag.py` (12) | strict schema requests; refusal, truncation and empty replies raise; usage accounting; rank fusion and tie order; collection geometry; embedding validation; unit labelling |
| `tests/test_api.py` (17) | original keys unchanged (`filters_applied`/`fallback_used` as constants); `/email-status`; `id`/`cited`/`validated`; length, size and rate limits (including that the limit precedes DNS lookups); request IDs; `/health` unchanged; `/ready`; SSRF rejection before any fetch; engine failure and status pass-through |
| `tests/test_research.py` (29) | extraction (article scope, `srcset`/`picture`, junk filtering, size variants, malformed HTML); shortlist; ranking enum and deduplication; candidate IDs never shown; contract; unavailable images; result cache reused by email; email reasons; ranking failure not cached; the real fetch path over a mock transport (decoding, caching, redirect re-checks, non-HTML, size cap, image probe); the file result cache (shared between instances, expiry, corrupt or missing files, keys never used as paths, unwritable folder, pruning); the email availability check (cached, unreachable, unhealthy) |
| `tests/test_n8n_workflow.py` (3) | the committed workflow: webhook `webhookId`, POST and path; send-only branch wiring; no credential IDs |
| `tests/test_security.py` (9) | public URLs and normalization; markdown links; internal targets in every notation; DNS to private addresses; unresolvable hosts; allowlist; length; sliding window; disabled limit |

`python -m unittest discover -s tests -t .` runs these **90 tests** with fake OpenAI and Qdrant
clients and no network.

The version-1 suites are kept as regression tests: `scripts/test_api.py` (6),
`scripts/test_visual_research_api.py` (10, run with `VISUAL_RESEARCH_ENGINE=n8n`) and
`scripts/test_metadata_retrieval_rules.py` (3). Offline total: **19 tests**, passing on the host
and inside the container. The error-path tests patch `httpx.post` rather than injecting a stub
runner, so the real error-mapping code is exercised, and they assert that planted secret-like
strings never reach the response. (Version 1 had 20: three rule tests covered the removed
metadata filter and ranking bonuses and were replaced by two tests of the fusion that replaced
them.)

### Live checks

| Script | Coverage |
|---|---|
| `scripts/test_api_live.py` | real graph, OpenAI + Qdrant: completed, clarification, rejection, invalid body |
| `scripts/test_metadata_retrieval.py` | real triage + retrieval, stops before generation |
| `scripts/test_visual_research_live.py` | real Flask over HTTP: research, email reasons, validation |

### Evaluation (`eval/`)

| Harness | Data | Measures |
|---|---|---|
| `retrieval_eval.py` | 66 questions with primary and secondary gold units | Hit@1/3/5, recall, MRR, graded nDCG@5, for several retrieval strategies |
| `system_eval.py` | 26 triage questions, 16 held-out triage questions (never used for tuning), 12 end-to-end questions with gold units | triage accuracy per class; latency, calls, tokens, cost; citation validity; gold units retrieved and cited; a `gpt-4.1` judge's 1–5 scores and fabricated-source count |
| `visual_eval.py` | 12 research requests built from gold units | success, examples, image availability, duplicates, relevance judged by a vision model from the downloaded image bytes, latency, ranking tokens and cost — for the Python engine, the live n8n workflow, and the n8n design run with a working key |

Results are in `eval/results/`; the comparison with version 1 is in
`docs/ENGINEERING_REPORT.md`. Headline: on the same 12 questions a completed review takes 7.3 s
instead of 13.0 s, 3 chat calls instead of 6.2, and $0.0025 instead of $0.0042, with judge
scores unchanged; held-out triage accuracy 100% instead of 87.5%.

**Frontend.** The conversation UI has no committed automated suite. Version 1 was verified in
headless Chrome against stubbed and real services. Version 2 was verified by running `app.js`
against a minimal DOM and the live server: completed, clarification and rejection turns, cited-
first chips, visual examples, the email action and the details drawer.

---

## 14. Known limitations

1. **Ingestion does not create the Qdrant collection.** It verifies an existing collection and
   fails otherwise. Creating it is a documented manual step (`docs/RUNBOOK.md`, step F).
2. **Synchronous `/visual-research`.** The client blocks for the research (typically 1–8 s with
   the Python engine); there is no async or job-polling mode.
3. **n8n is not in the compose stack** and must be started and activated separately for email.
4. **No conversation memory.** The UI keeps earlier turns on screen, but every question is sent
   to `/review` on its own; an answer to a clarification question is treated as a new, unrelated
   question, and history is lost on reload.
5. **Metadata hints cover 3 of 11 categories** and are reported only; they no longer influence
   retrieval.
6. **English-only** knowledge base and prompts.
7. **The research principle is derived heuristically**: the title of the first cited source.
8. **Per-process rate limiter.** The rate limiter lives in each gunicorn worker's memory, so the
   effective limit is per worker. The research result cache is shared by the workers through
   files (`RESEARCH_CACHE_DIR`), on one host only.
9. **DNS rebinding.** URLs are checked before each request, but the address the HTTP client
   connects to is resolved again; a host that changes its DNS answer between the check and the
   connection is not caught. An allowlist (`VISUAL_RESEARCH_ALLOWED_HOSTS`) closes this.
10. **Small evaluation sets.** Enough to compare designs and catch regressions, not to quote
    precise rates. The end-to-end judge scores almost every answer 5/5 in both versions, so it
    cannot separate good answers from very good ones.
11. **Triage tuning.** The triage prompt was tuned on the 26-question set; the 16 held-out
    questions, written afterwards, are the unbiased measure.
12. **No automated frontend tests are committed.**

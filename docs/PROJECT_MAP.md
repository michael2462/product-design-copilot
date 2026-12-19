# Project Map

"If I want to change X, where do I go?"

---

## Quick lookup

| I want to change... | Go to | Then |
| --- | --- | --- |
| The API: routes, validation, response shape | `app/api.py` | restart Flask |
| The review workflow: nodes, guardrails, retries | `app/graph/product_design_graph.py` | restart Flask |
| Any prompt or output schema of the review | `app/rag/prompts.py` | restart Flask, re-run `eval/system_eval.py` |
| Model name, timeouts, top-k, limits | `app/config.py` (or `OPENAI_CHAT_MODEL` etc. in `.env`) | restart Flask |
| Retrieval: how units are searched and fused | `app/rag/retrieval.py` | re-run `eval/retrieval_eval.py` |
| Metadata hints shown in the response | `app/graph/retrieval_metadata.py` | restart Flask |
| Visual research (default engine) | `app/research/` | re-run `eval/visual_eval.py --engines python` |
| SSRF rules, rate limits | `app/security.py`, `RATE_LIMIT_*` in `.env` | restart Flask |
| Logging, cost accounting | `app/observability.py` (prices in `PRICES`) | restart Flask |
| Knowledge base content | `knowledge-base/<category>/NN-NN-*.md` | **re-ingest** |
| Re-ingest the knowledge base | `python scripts/ingest_knowledge_base.py` | — |
| The frontend (chat UI) | `app/templates/index.html`, `app/static/app.js`, `app/static/styles.css` | hard-refresh the browser |
| The n8n engine (`VISUAL_RESEARCH_ENGINE=n8n`) | the n8n workflow at <http://localhost:5678> | re-export the JSON |
| Email content or recipient logic | n8n nodes `Prepare Email` / `Send Research Email` | re-export the JSON |
| Environment config and secrets | `.env` (template: `.env.example`) | restart Flask |
| Container setup | `Dockerfile`, `docker-compose.yml` | `docker compose up -d --build` |
| Dependencies | `requirements.txt` (ranges) and `constraints.txt` (tested versions) | `pip install -r requirements.txt -c constraints.txt` |
| Tests | `tests/` (and the legacy `scripts/test_*.py`) | `python -m unittest discover -s tests -t .` |
| Evaluation data and harness | `eval/` | see `eval/README.md` |
| Diagrams | `scripts/export_*.py` | re-run the exporter |
| Documentation | `README.md`, `docs/*.md` | — |

---

## By task, with detail

### Change what the API accepts or returns
`app/api.py`. Validation is at the top of each route; the `/review` response shape is
built in `review_response()`; the `/visual-research` request shape is built in
`visual_research_payload()`.
**Careful:** the offline tests assert both shapes, including that every original
key is still present. Run `python -m unittest discover -s tests -t .` and
`python -m unittest scripts.test_api scripts.test_visual_research_api` after editing.

### Change the review logic
`app/graph/product_design_graph.py` holds the flow; the words the model sees are in
`app/rag/prompts.py`. The graph file is divided by banner comments: STATE, DETERMINISTIC CHECKS, ROUTING,
GRAPH BUILD (triage → retrieval → generation → verification → fallback → wiring), CLI.

* add a step → write a node function, register it in the `for node in (...)` loop, and
  add an edge
* change a branch → edit `route_triage` or `route_verification`
* change the retry budget → `MAX_ATTEMPTS` in `app/config.py`
* change the refusal text → `SCOPE_MESSAGE` in `app/rag/prompts.py`
* change the "not validated" warning → `VALIDATION_WARNING` in `app/rag/prompts.py`
* change a decision field → edit the schema **and** the prompt together; strict
  structured output requires every property to be listed in `required`

Prompt changes move behaviour in ways unit tests cannot see. Re-run
`python eval/system_eval.py --label <name>` and compare with
`eval/results/system_improved.json`; for triage changes, also run the held-out set
(`--triage-file triage_holdout.jsonl`), which was never used for tuning.

After changing the graph, regenerate the diagram:
`python -m scripts.export_graph_diagram`

### Change retrieval quality
* `app/rag/retrieval.py` — the search and the fusion; `TOP_K`, `CANDIDATE_K`,
  `EMBEDDING_MODEL` and `EMBEDDING_DIMENSIONS` are in `app/config.py`. If you change
  the embedding model or dimensions, you must re-create the collection and re-ingest,
  because old vectors become incompatible.
* The search query itself is written by the triage prompt (`search_query` in
  `app/rag/prompts.py`).
* Measure every change: `python eval/retrieval_eval.py --strategies production,production_rewrite`
  scores it on 66 labelled questions in under a minute (embeddings are cached).
  `app/graph/METADATA_RETRIEVAL.md` lists what was already tried.

### Add or edit knowledge
`knowledge-base/<category>/NN-NN-slug.md`. Every unit needs YAML frontmatter
(`id`, `title`, `category`, `applies_to`, `tags`, `chunk_strategy`, `evidence_level`)
and all seven sections: Principle, Why it matters, Look for, Review questions,
Possible improvements, Context and exceptions, Sources. The frontmatter `category`
must match the folder name, and the file name must start with the folder's number.

Then re-ingest: `python scripts/ingest_knowledge_base.py`. Re-running is safe — ids
come from file paths, so units are updated in place. **Renaming a file creates a new
point**, and the old one stays behind until you delete it from Qdrant.

Reference docs inside `knowledge-base/` (`ALL_KB_REVIEW.md`, `README.md`,
`SOURCES.md`, `SCHEMA.md`, the JSON manifests) are documentation, not units, and are
deliberately never ingested. Keep them.

### Change the frontend
`app/templates/index.html` (markup), `app/static/styles.css` (theme and layout),
`app/static/app.js` (the conversation logic: one turn calls `/review`, then
automatically `/visual-research`, then renders both into one answer).

Not in a top-level `templates/` or `static/`: `Flask(__name__)` in `app/api.py` roots
those folders inside the `app` package. Do not move them.

No build step. Edit and hard-refresh (Ctrl+F5).

### Change the visual research
The default engine is Python, in `app/research/`: `extract.py` decides what counts as
an image candidate, `service.py` holds the ranking prompt (`RANK_PROMPT`), the
shortlist size and the caches. Keep the response keys (`status`, `topic`, `issue`,
`principle`, `examples[]`, `email_sent`, `email_reason`) — the frontend reads them by
name. Re-run `python eval/visual_eval.py --engines python` to compare.

For the n8n engine, or the email content, edit the workflow in the n8n editor, then
export it over
`n8n/product-design-visual-research.json` (Workflows → ⋯ → Download). Do not hand-edit
the JSON. Keep the webhook path `product-design-visual-research`, and keep the response
keys. Keep the `Examples Supplied?` branch: the Python engine relies on it to send
email without re-running the research.

### Change configuration
`.env`, using `.env.example` as the template, which documents every variable.
Defaults live in `app/config.py`. A change needs only a restart — never a code edit.
`.env` is gitignored; keep it that way.

### Regenerate documentation artifacts

Run these as modules (`-m`), not as file paths — they import from `app` and
`scripts`, so they need the project root on the import path:

```powershell
python -m scripts.export_graph_diagram          # docs/langgraph_visualization.png
python -m scripts.export_architecture_diagram   # docs/diagram_architecture.png
pip install markdown                            # doc tooling only, not a runtime dependency
python -m scripts.export_specification_pdf      # docs/system_specification.pdf
```

---

## Do not touch without a good reason

| File | Why |
| --- | --- |
| `scripts/test_retrieval.py`, `scripts/test_rag_answer.py` | thin CLIs now, but they keep their old exported names for anything that imported them |
| `eval/datasets/*.jsonl` | labelled gold data; editing it after seeing results makes the numbers meaningless |
| The `Examples Supplied?` branch in the n8n workflow | the Python engine's email path depends on it |
| `knowledge-base/ALL_KB_REVIEW.md` | the full review record of the knowledge base; part of the submission |
| The collection name `product_design_knowledge` | `COLLECTION` in `app/config.py`, shared by ingestion and retrieval |
| `EMBEDDING_DIMENSIONS = 1536` / cosine distance | validated at ingestion and on every search; a mismatch means re-creating the collection |

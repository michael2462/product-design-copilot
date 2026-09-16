# Project Map

"If I want to change X, where do I go?"

---

## Quick lookup

| I want to change... | Go to | Then |
| --- | --- | --- |
| The API: routes, validation, response shape | `app/api.py` | restart Flask |
| The review workflow: nodes, guardrails, retries | `app/graph/product_design_graph.py` | restart Flask |
| The prompts used by the graph | `app/graph/product_design_graph.py` (inside each node) | restart Flask |
| The generation prompt / model name | `scripts/test_rag_answer.py` (`SYSTEM_INSTRUCTION`, `LLM_MODEL`) | restart Flask |
| Retrieval: how many units, how they are searched | `scripts/test_retrieval.py` (`TOP_K`, `retrieve_units`) | restart Flask |
| Metadata hints and ranking bonuses | `app/graph/retrieval_metadata.py` | restart Flask |
| Knowledge base content | `knowledge-base/<category>/NN-NN-*.md` | **re-ingest** |
| Re-ingest the knowledge base | `python scripts/ingest_knowledge_base.py` | — |
| The frontend (chat UI) | `app/templates/index.html`, `app/static/app.js`, `app/static/styles.css` | hard-refresh the browser |
| Visual research behaviour | the n8n workflow at <http://localhost:5678> | re-export the JSON |
| Email content or recipient logic | n8n nodes `Prepare Email` / `Send Research Email` | re-export the JSON |
| Environment config and secrets | `.env` (template: `.env.example`) | restart Flask |
| Container setup | `Dockerfile`, `docker-compose.yml` | `docker compose up -d --build` |
| Dependencies | `requirements.txt` | `pip install -r requirements.txt` |
| Tests | `scripts/test_*.py` | re-run them |
| Diagrams | `scripts/export_*.py` | re-run the exporter |
| Documentation | `README.md`, `docs/*.md` | — |

---

## By task, with detail

### Change what the API accepts or returns
`app/api.py`. Validation is at the top of each route; the `/review` response shape is
built in `review_response()`; the `/visual-research` request shape is built in
`visual_research_payload()`.
**Careful:** the offline tests assert both shapes. Run
`python -m unittest scripts.test_api scripts.test_visual_research_api` after editing.

### Change the review logic
`app/graph/product_design_graph.py`. The file is divided by banner comments: STATE,
SHARED LLM HELPERS, ROUTING, GRAPH BUILD (guardrails → context analysis → retrieval →
generation → output validation → evaluation → wiring), CLI.

* add a step → write a node function, register it in the `for node in (...)` loop, and
  add an edge
* change a branch → edit the matching `route_*` function
* change the retry budget → `MAX_ATTEMPTS`
* change the refusal text → `SCOPE_MESSAGE`
* change the "not validated" warning → `VALIDATION_WARNING`

After changing the graph, regenerate the diagram:
`python -m scripts.export_graph_diagram`

### Change retrieval quality
Two places:

* `scripts/test_retrieval.py` — the embedding model, `TOP_K`, and the search itself.
  If you change `MODEL` or `DIMENSIONS`, you must re-create the collection and
  re-ingest, because old vectors become incompatible.
* `app/graph/retrieval_metadata.py` — which keywords imply a category or mobile, and
  the size of the ranking bonuses. Pure Python, no model calls, quick to experiment
  with. Covered by `scripts/test_metadata_retrieval_rules.py`.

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
Edit the workflow in the n8n editor, then export it over
`n8n/product-design-visual-research.json` (Workflows → ⋯ → Download). Do not hand-edit
the JSON. Keep the webhook path `product-design-visual-research`, and keep the response
keys (`status`, `topic`, `issue`, `principle`, `examples[]`, `email_sent`,
`email_reason`) — the frontend reads them by name.

### Change configuration
`.env`, using `.env.example` as the template: `OPENAI_API_KEY`, `QDRANT_URL`,
`N8N_VISUAL_RESEARCH_WEBHOOK_URL`, `N8N_VISUAL_RESEARCH_TIMEOUT_SECONDS`. Flask reads
these at request time, so a change needs only a restart — never a code edit. `.env` is
gitignored; keep it that way.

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
| `scripts/test_retrieval.py` | despite the name, it **is** the retrieval layer: `app/api.py` and the graph import `PROJECT_ROOT`, `retrieve_units` and `display_value` from it |
| `scripts/test_rag_answer.py` | despite the name, it **is** the generation layer: the graph imports `LLM_MODEL`, `SYSTEM_INSTRUCTION` and `build_context` from it |
| `knowledge-base/ALL_KB_REVIEW.md` | the full review record of the knowledge base; part of the submission |
| The collection name `product_design_knowledge` | hard-coded in both ingestion and retrieval; changing one and not the other breaks retrieval silently |
| `DIMENSIONS = 1536` / cosine distance | validated at ingestion and on every search; a mismatch means re-creating the collection |

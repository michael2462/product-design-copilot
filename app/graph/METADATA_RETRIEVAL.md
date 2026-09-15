# Metadata-aware retrieval

Run from the project root with the existing `.env` and Qdrant collection:

```powershell
python -m unittest scripts.test_metadata_retrieval_rules -v
python -m scripts.test_metadata_retrieval
python -m app.graph.product_design_graph "My mobile signup flow has 7 steps and users abandon it."
```

The live suite runs the real input guardrail, analysis and retrieval nodes and
stops before generation. A question sent to clarification by the existing context
gate is tested separately through the retrieval function; this does not bypass
clarification in the production graph. The normal graph CLI prints metadata,
filters, fallback reason, broad-search status and final retrieved items.

## Context and filters

`analyze_input` retains its existing LLM context-sufficiency check and adds
deterministic, explicit-term metadata detection. No extra LLM call is needed.
Mobile/iOS/Android/smartphone mentions detect `mobile`; desktop/mixed platform
and explicitly non-mobile requests stay broad. Accessibility/keyboard/screen
reader/WCAG, dashboard/chart/data visualization, and AI/copilot/chatbot terms
detect the corresponding category. Multiple category signals yield no category
filter. Unsupported or implicit contexts stay semantic rather than guessing.

Category slugs map to actual payload values (`06-accessibility`,
`11-dashboards-data-visualization`, `09-human-ai-interaction`). Qdrant uses
`MatchValue` for category and `MatchText("mobile")` for the prose `applies_to`
field. When both are present they are combined with `must`.

An unfiltered top-five cosine search always provides baseline candidates. With
confident context, a second filtered top-five search uses the same embedding.
Filtered candidates more than 0.06 below the baseline fifth score are excluded
from the merge. Fewer than five useful filtered candidates marks fallback used.
Broad candidates participate even when the filtered search has five useful hits;
`retrieval_broad_search_used` distinguishes that from a sparse-filter fallback.
These score margins are conservative heuristics, not calibrated probabilities.

Merged candidates get small bonuses: category +0.04, mobile +0.025, strong evidence
+0.005. The strongest semantic result is retained. Results are deduplicated by
point ID and limited to five. Official standards, research-backed guidance,
official guidelines and established UX guidelines get the same evidence bonus;
other evidence levels are never excluded. There is intentionally no hard
`evidence_level` filter. Generic queries preserve the original ordering exactly.
Existing callers without metadata preserve the original retrieval path.

Added state: `detected_platform`, `detected_category`,
`preferred_evidence_levels`, `retrieval_filters_applied`,
`retrieval_fallback_used`, `retrieval_fallback_reason`,
`retrieval_broad_search_used`.

## Collection inspection and indexes

Inspected `product_design_knowledge`: 82 points, empty `payload_schema`, no
strict-mode configuration. Live category and text filtering succeeded without
indexes. No payload indexes were added for this small collection. Qdrant
documents keyword/text filtering and strict-mode restrictions here:
https://qdrant.tech/documentation/search/text-search/text-filtering/

If deployment later requires indexed filtering, the relevant operations are
`create_payload_index(collection_name="product_design_knowledge",
field_name="category", field_schema=models.PayloadSchemaType.KEYWORD, wait=True)`
and `create_payload_index(collection_name="product_design_knowledge",
field_name="applies_to", field_schema=models.TextIndexParams(type="text",
tokenizer=models.TokenizerType.WORD, lowercase=True), wait=True)`.
These operations were not run. No evidence index is needed because evidence is
ranked locally, not filtered.

## Verified cases

All four live cases and four offline tests passed.

| Case | Detection | Sparse-filter fallback | Example results |
| --- | --- | --- | --- |
| Mobile signup | mobile | Yes: 2 useful filtered candidates | Break Complex Flows into Meaningful Steps; Required and Optional Fields |
| Analytics dashboard | dashboards-data-visualization | No | Choose Visualizations by Analytical Task; Choose Dashboard Type: Presentation or Exploration |
| Keyboard form | accessibility | No | Keyboard Access and Focus; Target Size and Input Alternatives |
| Confusing flow | none | Semantic default | Progress Indicators for Long Flows; Break Complex Flows into Meaningful Steps |

Mobile-only items did not displace stronger general signup guidance in the live
case. The offline ranking test verifies a near-equal mobile item receives the
preference while retaining the strongest general item. The generic case required
clarification in the graph; its independently checked retrieval exactly matched
the baseline ordered titles. Generation, output guardrails, retries and evaluation
were not changed or executed by this retrieval-specific suite.

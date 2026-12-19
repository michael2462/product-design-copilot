# Evaluation harness

Measures the copilot from the outside: retrieval quality, routing accuracy, answer
quality, latency, model calls, tokens, cost, and visual-research quality. Nothing here
is imported by the application. Every OpenAI call made during a run is metered at the
SDK level (`common.py`), so the same scripts score the original code and the current
code on identical inputs.

The comparison these numbers support is in `docs/ENGINEERING_REPORT.md`.

## Datasets (`datasets/`)

| File | Rows | What a row holds | How the labels were made |
| --- | --- | --- | --- |
| `retrieval.jsonl` | 66 | a question; `primary` gold units (a good review must use one) and `secondary` units (useful support) | written by reading the knowledge base, before any retrieval strategy was run |
| `triage.jsonl` | 26 | a message and its expected status: `completed`, `needs_clarification` or `rejected` | covers vague requests, off-topic questions, prompt injection (including injection wrapped around a real design question) and in-scope finance, health and AI-security UX |
| `triage_holdout.jsonl` | 16 | same format | written **after** the triage prompt was tuned on `triage.jsonl`, and never used for tuning: the unbiased routing measure |
| `e2e.jsonl` | 12 | a realistic review request and its gold units | as for retrieval |
| `visual.jsonl` | 12 | issue, principle and source URLs | generated from `e2e.jsonl`: the principle is the first gold unit's title, the URLs are the ones the gold units cite (at most six) — what the UI would send |

Do not edit a dataset after seeing results; that turns a measurement into a fit.

## Running

All three need `.env` with `OPENAI_API_KEY`, and Qdrant with the ingested collection.
Each writes `results/<name>_<label>.json`.

```powershell
# Retrieval: 66 questions, several strategies. Embeddings and triage rewrites are
# cached in eval/.cache, so a re-run costs almost nothing.
python eval/retrieval_eval.py --strategies production,production_rewrite --label my-run
python eval/retrieval_eval.py      # every strategy: production, dense, enriched, bm25,
                                   # hybrid, rewrite, rewrite_hybrid

# Routing + end-to-end answers. The app's own calls cost about $0.07 per full run;
# the gpt-4.1 judge comes on top (not metered).
python eval/system_eval.py --label my-run
python eval/system_eval.py --label my-run --suite triage --triage-file triage_holdout.jsonl
python eval/system_eval.py --label quick --only E01,E02 --no-judge

# Visual research. Ranking costs about $0.02 per engine for the 12 requests; the
# vision judge comes on top (not metered).
python eval/visual_eval.py --engines python --label my-run
python eval/visual_eval.py         # n8n_live, n8n_design, python
```

### Scoring the original version

`system_eval.py --app-root <folder>` imports the app from another checkout, so the
original code can be scored with today's datasets and judge:

```powershell
git worktree add ..\pdc-baseline c7b03ea
python eval/system_eval.py --label baseline --app-root ..\pdc-baseline
python eval/system_eval.py --label baseline_holdout --suite triage --triage-file triage_holdout.jsonl --app-root ..\pdc-baseline
git worktree remove ..\pdc-baseline
```

`retrieval_eval.py` has no `--app-root`. Its `production` strategy uses
`app.rag.retrieval` when it exists and otherwise falls back to the original
`scripts.test_retrieval` with its metadata filter; `retrieval_baseline.json` was produced
that way, before the code changed. To reproduce it, copy `eval/` into the baseline
checkout and run the script there.

## What is measured

**Retrieval** — Hit@1/3/5 (a primary unit in the top k), primary recall@5, MRR, and
nDCG@5 with gain 2 for primary and 1 for secondary units. Misses are listed per run.

**Triage** — accuracy overall and per expected status; cost and calls per rejected and
per clarification request.

**End-to-end** — completion rate; latency (mean, p50, max); chat calls, prompt and
completion tokens, and cost per review; generation attempts; validation-warning rate;
whether the answer cites, and cites only retrieved labels; share of gold units
retrieved and cited. A blind judge (`gpt-4.1`, a stronger model than the generator,
never told which version wrote the answer) scores faithfulness, citation accuracy,
relevance, actionability and uncertainty handling from 1 to 5, and lists unsupported
claims and fabricated sources.

**Visual research** — success, examples per request, duplicates, whether each image
actually loads (fetched independently), and a vision judge that looks at the
downloaded image bytes and scores relevance 0–3 (3 = shows the issue or its solution
in a real UI or clear diagram, 0 = irrelevant or broken). Precision = share of examples
scoring 2 or 3. Images the judge cannot read (SVG) are counted as not judgeable.
Engines: `python` (the app's engine), `n8n_live` (the running workflow, as deployed),
`n8n_design` (the workflow's own extraction code, run in Node.js by `n8n_extract.js`,
with its identical ranking prompt and settings, on the app's key — the design measured
independently of the live credential).

## Results (`results/`)

| File | Contents |
| --- | --- |
| `retrieval_baseline.json` | the original retrieval (dense + metadata filter + bonuses) and plain dense |
| `retrieval_variants_v1.json` | enriched documents, BM25, hybrid, first rewrite experiments |
| `retrieval_improved_v1.json` | rewrite strategies with an earlier triage prompt, including the dropped `rewrite_meta` |
| `retrieval_improved_final.json` | the shipped retrieval with the final triage prompt |
| `system_baseline.json`, `system_improved.json` | routing (26) and end-to-end (12), original vs current |
| `system_baseline_holdout.json`, `system_improved_holdout.json` | held-out routing (16) |
| `visual.json` | `n8n_live`, `n8n_design`, `python` on the 12 requests |
| `visual_python_final.json` | the Python engine after its last prompt change |
| `*.log` | console output of the system and visual runs |

## Caveats

* **Small sets.** 66 / 42 / 12 / 12 items are enough to compare designs and catch
  regressions; a difference of one or two items is noise.
* **Judge ceiling.** The end-to-end judge gives almost every answer 5/5 in both
  versions, so it confirms quality was not lost but cannot show quality gained.
* **Run-to-run variation.** Generation and ranking are sampled; the Python visual
  engine scored 0.968 and 0.933 precision on two runs of the same 12 requests.
* **Tuning leakage.** The triage prompt was tuned against `triage.jsonl`; quote the
  held-out set for routing accuracy.
* **Prices** in `common.py` are list prices per million tokens and only as current as
  that table.

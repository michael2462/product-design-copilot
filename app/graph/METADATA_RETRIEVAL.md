# Retrieval design

What the review workflow searches, why, and what was tried and dropped. The code is
`app/rag/retrieval.py`; the numbers come from `eval/retrieval_eval.py` on 66
labelled questions (`eval/datasets/retrieval.jsonl`, gold units written before any
strategy was run).

## What runs today

```text
question + search_query (written by the triage call, no extra model call)
  -> both embedded in one embeddings request
  -> one Qdrant search per query, 10 candidates each, no filter
  -> reciprocal rank fusion, k = 60 (ties keep the order of the first ranking)
  -> top 5, labelled K1..K5
```

When the triage call returns no search query, retrieval is a plain top-5 cosine
search on the question, identical to the original unfiltered path.

## Measurements

| Strategy | Hit@1 | Hit@3 | Hit@5 | Recall@5 | MRR | nDCG@5 | Misses@5 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Original: dense + category filter + bonuses | .773 | .924 | .939 | .924 | .847 | .810 | 4 |
| Dense only, no filter | .758 | .924 | .939 | .917 | .836 | .803 | 4 |
| Enriched documents (metadata embedded) | .788 | .909 | .909 | .894 | .841 | .818 | 6 |
| BM25 | .591 | .803 | .864 | .818 | .691 | .678 | 9 |
| Dense + BM25 hybrid | .742 | .909 | .939 | .909 | .827 | .809 | 4 |
| **Question + triage search query, RRF (production)** | **.879** | **.970** | **1.000** | **.992** | **.928** | **.883** | **0** |
| Same, plus BM25 on both queries | .833 | .985 | 1.000 | .977 | .908 | .888 | 0 |

Hit@k: a primary gold unit is in the top k. Recall@5: share of primary units found.
nDCG@5: graded (primary = 2, secondary = 1). Full per-question rankings are in
`eval/results/retrieval_*.json`.

## Decisions

* **Adopted: the second query.** The four original misses were all vocabulary gaps —
  a symptom described in everyday words against a unit written in UX terms. The
  triage call already reads the question, so asking it for a short search query
  costs output tokens only.
* **Removed: the category filter and the ranking bonuses.** With the second query in
  place they did not add anything (a variant that fused the old filtered ranking with
  the rewrite scored the same or lower), and they were the most intricate code in the
  retrieval path: two searches, score margins, three bonus weights, fallback flags.
  (With an earlier triage prompt: Hit@1 .833 for both, Hit@3 .955 vs .970,
  nDCG@5 .841 vs .844, `eval/results/retrieval_improved_v1.json`.)
* **Not adopted: BM25 / hybrid.** Worse on its own, and on top of the rewrite it
  trades first-place accuracy (Hit@1 .879 → .833, MRR .928 → .908) for a negligible
  nDCG gain.
* **Not adopted: enriching the documents.** Small Hit@1 gain, two more misses, and it
  would require re-ingesting the collection.

## What remains of the metadata layer

`app/graph/retrieval_metadata.py` still detects platform and category hints from
explicit words (mobile, accessibility, dashboard, AI). They fill
`detected_platform` / `detected_category` in the response metadata, which the UI
shows in its details drawer. They no longer influence retrieval;
`metadata.filters_applied` is always empty and kept only for API compatibility.

## Checks

```powershell
python -m unittest scripts.test_metadata_retrieval_rules -v   # offline: hints, fusion
python -m scripts.test_metadata_retrieval                     # live: triage + retrieval, stops before generation
python eval/retrieval_eval.py --strategies production,production_rewrite
```

The collection has no payload indexes; at 82 points none are needed.

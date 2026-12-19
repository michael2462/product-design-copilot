"""Retrieval benchmark: 66 labelled queries, several retrieval strategies, one table.

    python eval/retrieval_eval.py                    # every strategy
    python eval/retrieval_eval.py --strategies production,dense

Gold labels live in eval/datasets/retrieval.jsonl: for each query the unit(s) a good
review must draw on ("primary", gain 2) and useful supporting units ("secondary",
gain 1). They were written before any strategy was run.

Strategies
    production      the live code path, against the real Qdrant collection, with no
                    LLM retrieval query: app.rag.retrieval when it exists; on a checkout
                    of the original code, scripts.test_retrieval with its keyword
                    metadata filter and bonus merge (how the baseline was measured).
    production_rewrite
                    the live path as the graph runs it: the question plus the retrieval
                    query written by the production triage call, fused with RRF.
    dense           plain cosine top-5 over the vectors stored in Qdrant (in memory).
    enriched        dense, but documents embedded with applies_to + tags as well.
    bm25            lexical BM25 over title, metadata and guidance text.
    hybrid          reciprocal-rank fusion of enriched dense + BM25.
    rewrite         dense (enriched) on the original query + an LLM-written retrieval query.
    rewrite_hybrid  hybrid on both queries, fused.

A "rewrite_meta" variant (the original metadata merge fused with the rewrite) was run
once and dropped with that merge; its numbers are kept in
eval/results/retrieval_variants_v1.json.

All embeddings are cached in eval/.cache, so re-running costs nothing. The in-memory
strategies never write to Qdrant.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re

from common import CACHE, ROOT, load_jsonl, mean_metrics, retrieval_metrics, save_result, unit_id

from dotenv import load_dotenv

load_dotenv(ROOT / ".env", override=False)

EMBED_MODEL = "text-embedding-3-small"
TOP_K = 5


# --------------------------------------------------------------------------- #
#  Cached embeddings                                                          #
# --------------------------------------------------------------------------- #


class EmbeddingCache:
    def __init__(self, client):
        self.client = client
        self.path = CACHE / "embeddings.json"
        CACHE.mkdir(parents=True, exist_ok=True)
        self.data = json.loads(self.path.read_text("utf-8")) if self.path.exists() else {}

    def get(self, texts):
        keys = [hashlib.sha256(t.encode("utf-8")).hexdigest() for t in texts]
        missing = [t for t, k in zip(texts, keys) if k not in self.data]
        for start in range(0, len(missing), 96):
            batch = missing[start:start + 96]
            response = self.client.embeddings.create(model=EMBED_MODEL, input=batch,
                                                     dimensions=1536, encoding_format="float")
            for text, item in zip(batch, response.data):
                self.data[hashlib.sha256(text.encode("utf-8")).hexdigest()] = item.embedding
        if missing:
            self.path.write_text(json.dumps(self.data), "utf-8")
        return [self.data[k] for k in keys]


def cosine_rank(query_vec, doc_vecs, ids):
    def norm(v):
        n = math.sqrt(sum(x * x for x in v))
        return [x / n for x in v]
    q = norm(query_vec)
    scored = [(sum(a * b for a, b in zip(q, norm(d))), uid) for d, uid in zip(doc_vecs, ids)]
    return [uid for _, uid in sorted(scored, reverse=True)]


def rrf(*rankings, k=60):
    scores = {}
    for ranking in rankings:
        for rank, uid in enumerate(ranking):
            scores[uid] = scores.get(uid, 0.0) + 1.0 / (k + rank + 1)
    return [uid for uid, _ in sorted(scores.items(), key=lambda kv: kv[1], reverse=True)]


# --------------------------------------------------------------------------- #
#  Strategies                                                                 #
# --------------------------------------------------------------------------- #


def production_strategy(client, qdrant):
    """The live retrieval path, imported from wherever the app keeps it."""
    from qdrant_client import models
    try:
        from app.rag.retrieval import retrieve as new_retrieve  # improved code
    except ImportError:
        new_retrieve = None
    if new_retrieve is not None:
        def run(query, rewrite=None):
            result = new_retrieve(query, client, qdrant, search_queries=[rewrite] if rewrite else None)
            return [unit_id(u["source_file"]) for u in result.units]
        return run
    from app.graph.retrieval_metadata import detect_metadata
    from scripts.test_retrieval import retrieve_units

    def run(query, rewrite=None):
        points = retrieve_units(query, client, qdrant, models,
                                metadata_context=detect_metadata(query), debug={})
        return [unit_id(p.payload["source_file"]) for p in points]
    return run


def load_corpus():
    """Parse the knowledge base exactly as ingestion does."""
    import yaml
    from scripts.ingest_knowledge_base import discover_files, parse_unit
    corpus = []
    for path in discover_files():
        payload, embedding_text = parse_unit(path, yaml)
        corpus.append({"id": unit_id(payload["source_file"]), "payload": payload,
                       "embedding_text": embedding_text})
    return corpus


def enriched_text(unit):
    p = unit["payload"]
    tags = ", ".join(p["tags"]) if isinstance(p["tags"], list) else str(p["tags"])
    head, _, body = unit["embedding_text"].partition("\n\n")
    return f"{head}\nApplies to: {p['applies_to']}\nTopics: {tags}\n\n{body}"


TOKEN = re.compile(r"[a-z0-9]+")
STOP = set("a an and are as at be by can do does for from has have how i if in into is it its "
           "my no not of on or our should so that the their them then there these they this to "
           "too us we what when where which while who why will with without you your".split())


def tokenize(text):
    return [t for t in TOKEN.findall(text.lower()) if t not in STOP]


class BM25:
    def __init__(self, docs, k1=1.2, b=0.75):
        self.docs = [tokenize(d) for d in docs]
        self.avg = sum(map(len, self.docs)) / len(self.docs)
        self.k1, self.b = k1, b
        df = {}
        for doc in self.docs:
            for term in set(doc):
                df[term] = df.get(term, 0) + 1
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def scores(self, query):
        terms = tokenize(query)
        out = []
        for doc in self.docs:
            tf = {}
            for t in doc:
                tf[t] = tf.get(t, 0) + 1
            s = 0.0
            for t in terms:
                if t in tf:
                    f = tf[t]
                    s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * len(doc) / self.avg))
            out.append(s)
        return out


REWRITE_PROMPT_FALLBACK = (
    "Rewrite the user's UX question as a short search query for a knowledge base of UX "
    "principles. Name the UX problem and the principles, patterns or guidelines that apply, "
    "using standard UX terminology. Return JSON: {\"search_query\": string}.")


def rewrites_for(queries, client):
    """LLM retrieval queries, cached. Uses the app's own triage call when it exists."""
    path = CACHE / "rewrites.json"
    cache = json.loads(path.read_text("utf-8")) if path.exists() else {}
    try:
        from app.rag import llm
        from app.rag.prompts import TRIAGE_PROMPT, TRIAGE_SCHEMA
        prompt_id = hashlib.sha256(TRIAGE_PROMPT.encode()).hexdigest()[:12]
    except ImportError:
        llm = None
        prompt_id = "fallback"
    out = {}
    for q in queries:
        key = f"{prompt_id}:{q}"
        if key not in cache:
            if llm is not None:
                # Exactly the production triage call. The graph only uses the query when
                # the message names a problem; all 66 retrieval questions do.
                decision = llm.structured(client, name="triage", schema=TRIAGE_SCHEMA,
                                          system=TRIAGE_PROMPT, data={"question": q})
                cache[key] = decision["search_query"] if decision["problem"].strip() else ""
            else:
                r = client.chat.completions.create(
                    model="gpt-4.1-mini", temperature=0, response_format={"type": "json_object"},
                    messages=[{"role": "system", "content": REWRITE_PROMPT_FALLBACK},
                              {"role": "user", "content": json.dumps({"question": q})}])
                cache[key] = json.loads(r.choices[0].message.content).get("search_query") or ""
            path.write_text(json.dumps(cache, indent=1), "utf-8")
        out[q] = cache[key] or q
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--strategies", default="production,dense,enriched,bm25,hybrid,rewrite,rewrite_hybrid")
    parser.add_argument("--label", default="")
    args = parser.parse_args()
    wanted = [s.strip() for s in args.strategies.split(",") if s.strip()]

    from openai import OpenAI
    from qdrant_client import QdrantClient
    import os

    client = OpenAI(timeout=60, max_retries=2)
    qdrant = QdrantClient(url=os.getenv("QDRANT_URL") or "http://localhost:6333",
                          api_key=os.getenv("QDRANT_API_KEY") or None, timeout=30, check_compatibility=False)
    dataset = load_jsonl("retrieval.jsonl")
    queries = [row["query"] for row in dataset]
    cache = EmbeddingCache(client)
    corpus = load_corpus()
    ids = [u["id"] for u in corpus]

    rankings = {}
    if "production" in wanted:
        run = production_strategy(client, qdrant)
        rankings["production"] = [run(q) for q in queries]
    need_vectors = any(s in wanted for s in ("dense", "enriched", "hybrid", "rewrite", "rewrite_hybrid",
                                             "production_rewrite"))
    if need_vectors:
        qvecs = dict(zip(queries, cache.get(queries)))
    if "dense" in wanted:
        stored = {unit_id(p.payload["source_file"]): p.vector for p in qdrant.scroll(
            "product_design_knowledge", limit=200, with_vectors=True, with_payload=True)[0]}
        dense_vecs = [stored[i] for i in ids]
        rankings["dense"] = [cosine_rank(qvecs[q], dense_vecs, ids)[:TOP_K] for q in queries]
    enriched_vecs = cache.get([enriched_text(u) for u in corpus]) if need_vectors else None
    bm25 = BM25([enriched_text(u) for u in corpus])

    def dense_e(q, vec):
        return cosine_rank(vec, enriched_vecs, ids)

    def lexical(q):
        s = bm25.scores(q)
        return [uid for _, uid in sorted(zip(s, ids), reverse=True)]

    if "enriched" in wanted:
        rankings["enriched"] = [dense_e(q, qvecs[q])[:TOP_K] for q in queries]
    if "bm25" in wanted:
        rankings["bm25"] = [lexical(q)[:TOP_K] for q in queries]
    if "hybrid" in wanted:
        rankings["hybrid"] = [rrf(dense_e(q, qvecs[q]), lexical(q))[:TOP_K] for q in queries]
    if any(s in wanted for s in ("rewrite", "rewrite_hybrid", "production_rewrite")):
        rw = rewrites_for(queries, client)
        rvecs = dict(zip(rw.values(), cache.get(list(rw.values()))))
        if "rewrite" in wanted:
            rankings["rewrite"] = [rrf(dense_e(q, qvecs[q]), dense_e(rw[q], rvecs[rw[q]]))[:TOP_K]
                                   for q in queries]
        if "rewrite_hybrid" in wanted:
            rankings["rewrite_hybrid"] = [rrf(dense_e(q, qvecs[q]), dense_e(rw[q], rvecs[rw[q]]),
                                              lexical(q), lexical(rw[q]))[:TOP_K] for q in queries]
        if "production_rewrite" in wanted:
            run = production_strategy(client, qdrant)
            rankings["production_rewrite"] = [run(q, rw[q]) for q in queries]

    report = {}
    for name, ranked in rankings.items():
        rows = [retrieval_metrics(r, d["primary"], d["secondary"]) for r, d in zip(ranked, dataset)]
        report[name] = {"metrics": mean_metrics(rows),
                        "misses": [d["id"] for r, d, m in zip(ranked, dataset, rows) if not m["hit_at_5"]],
                        "rankings": {d["id"]: r for r, d in zip(ranked, dataset)}}
    qdrant.close()

    cols = ["hit_at_1", "hit_at_3", "hit_at_5", "primary_recall_at_5", "mrr", "ndcg_at_5"]
    print(f"{'strategy':<20}" + "".join(f"{c:>21}" for c in cols))
    for name, r in report.items():
        print(f"{name:<20}" + "".join(f"{r['metrics'][c]:>21.3f}" for c in cols))
        print(f"{'':<20}misses@5: {r['misses']}")
    suffix = f"_{args.label}" if args.label else ""
    print("Saved", save_result(f"retrieval{suffix}.json", report))


if __name__ == "__main__":
    main()

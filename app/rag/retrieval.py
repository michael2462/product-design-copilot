"""Retrieval: the R in RAG.

    retrieve(question, openai_client, qdrant, search_queries=[...]) -> RetrievalResult

Pipeline
    1. Check once per client that the collection is an unnamed 1536-d cosine vector
       (the original code re-checked on every request: one extra round trip each time).
    2. Embed the user's question and any extra search queries in ONE embeddings call.
    3. Search Qdrant with each vector (CANDIDATE_K candidates per query).
    4. Fuse the rankings with Reciprocal Rank Fusion and keep the top TOP_K units.
    5. Return plain dicts labelled K1..K5: full text for the generator, attribution
       and the unit id for the API, the similarity score for diagnostics.

Why multi-query fusion
    Users describe symptoms in product language ("users click Export and nothing
    happens"); the knowledge base is written in principle language ("visibility of
    system status"). The triage step already reads the question, so it also writes
    a short retrieval query in UX terminology at no extra model call. Searching with
    both and fusing the rankings keeps every hit the literal question finds, while
    adding the principle the symptom points at. On the 66-query benchmark in
    eval/datasets/retrieval.jsonl this raised Hit@5 from 0.94 to 1.00 and MRR from
    0.85 to 0.93 (see docs/ENGINEERING_REPORT.md, section 5.2).

What was measured and NOT adopted (same benchmark): BM25 and dense+BM25 hybrid
search (no gain over dense on this corpus), embedding applies_to/tags into the
document vectors (no gain, and it would need a re-index), and the original keyword
metadata filter + score bonuses (a one-query difference, within noise).
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
import weakref

from app import config


@dataclass
class RetrievalResult:
    units: list[dict]
    queries: list[str] = field(default_factory=list)


_verified_clients = weakref.WeakSet()


def check_collection(qdrant, models):
    """Raise ValueError unless the collection has the geometry ingestion writes."""
    try:
        if qdrant in _verified_clients:
            return
    except TypeError:  # an object that cannot be weakly referenced: just check
        pass
    vectors = qdrant.get_collection(config.COLLECTION).config.params.vectors
    if not isinstance(vectors, models.VectorParams) or (
        vectors.size != config.EMBEDDING_DIMENSIONS or vectors.distance != models.Distance.COSINE
    ):
        raise ValueError("Expected an unnamed 1536-dimensional Cosine vector")
    try:
        _verified_clients.add(qdrant)
    except TypeError:
        pass


def embed(client, texts):
    """Embed several texts in one API call; validate every vector."""
    import time
    from app.observability import record_llm_call

    start = time.perf_counter()
    response = client.embeddings.create(
        model=config.EMBEDDING_MODEL, input=list(texts),
        dimensions=config.EMBEDDING_DIMENSIONS, encoding_format="float")
    record_llm_call("embedding", config.EMBEDDING_MODEL, getattr(response, "usage", None),
                    time.perf_counter() - start)
    vectors = [item.embedding for item in response.data]
    if len(vectors) != len(texts) or any(
        len(v) != config.EMBEDDING_DIMENSIONS or not all(math.isfinite(x) for x in v)
        for v in vectors
    ):
        raise ValueError("OpenAI returned an invalid embedding vector")
    return vectors


def rrf_fuse(rankings, k=60):
    """Reciprocal Rank Fusion over lists of Qdrant points, deduplicated by point id.

    Ties keep the order of the first ranking (the literal question), because
    Python's sort is stable.
    """
    scores, points = {}, {}
    for ranking in rankings:
        for rank, point in enumerate(ranking):
            key = str(point.id)
            points.setdefault(key, point)
            scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank + 1)
    order = sorted(scores, key=scores.get, reverse=True)
    return [points[key] for key in order]


UNIT_FIELDS = ("title", "category", "applies_to", "evidence_level",
               "source", "source_url", "source_file", "text")


def format_units(points):
    """Qdrant points -> plain dicts labelled K1..Kn (stable across retries).

    Raises ValueError for a unit without text: an empty unit would let the model
    cite a source that says nothing.
    """
    units = []
    for rank, point in enumerate(points, start=1):
        payload = point.payload or {}
        text = payload.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Retrieved knowledge unit has no usable text")
        unit = {name: payload.get(name) for name in UNIT_FIELDS}
        unit["id"] = str(payload.get("source_file") or "").rsplit("/", 1)[-1][:5] or None
        unit["score"] = round(float(point.score), 4) if getattr(point, "score", None) is not None else None
        unit["label"] = f"K{rank}"
        units.append(unit)
    return units


def retrieve(question, client, qdrant, *, search_queries=None, top_k=config.TOP_K,
             candidate_k=config.CANDIDATE_K):
    """Embed, search and fuse. Read-only: never writes to the collection."""
    from qdrant_client import models

    check_collection(qdrant, models)
    queries = [question.strip()]
    for extra in search_queries or []:
        extra = (extra or "").strip()
        if extra and extra.lower() not in {q.lower() for q in queries}:
            queries.append(extra)
    vectors = embed(client, queries)
    rankings = [
        qdrant.query_points(collection_name=config.COLLECTION, query=vector,
                            limit=candidate_k, with_payload=True, with_vectors=False).points
        for vector in vectors
    ]
    fused = rankings[0] if len(rankings) == 1 else rrf_fuse(rankings)
    return RetrievalResult(units=format_units(fused[:top_k]), queries=queries)

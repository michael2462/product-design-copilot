"""Retrieval: embed a question and fetch the five best knowledge units.

Usage: python scripts/test_retrieval.py "How can I improve a signup flow?"

IMPORTANT - this file is NOT a throwaway test, despite the name.
    It is production code that the application imports. app/api.py takes
    PROJECT_ROOT from here, and the LangGraph retrieve_knowledge node calls
    retrieve_units(). The name is historical (it began as a CLI check) and is kept
    so no imports break. Treat retrieve_units() as the retrieval layer of the app.

Two ways it is used:
    1. As a library - retrieve_units() and display_value(), imported by the graph,
       by scripts/test_rag_answer.py and by app/api.py.
    2. As a CLI - main() prints the five matches with their similarity scores,
       which is the quickest way to check that ingestion worked.

Read-only: it searches the collection and never creates, writes or deletes.

Environment: OPENAI_API_KEY is required; QDRANT_URL defaults to
http://localhost:6333. Existing environment variables take precedence over .env.

Constants worth knowing:
    COLLECTION  "product_design_knowledge"   the Qdrant collection name
    MODEL       "text-embedding-3-small"     must match what ingestion used
    DIMENSIONS  1536                         vector size, validated on every call
    TOP_K       5                            units retrieved per question
"""

import argparse
from contextlib import ExitStack
import math
import os
from pathlib import Path
import sys
import textwrap


PROJECT_ROOT = Path(__file__).resolve().parent.parent
COLLECTION = "product_design_knowledge"
MODEL = "text-embedding-3-small"
DIMENSIONS = 1536
TOP_K = 5


def display_value(value):
    """Format one payload field for printing.

    Ingestion stores some fields as strings and others as lists (source and
    source_url in particular), so both shapes have to render sensibly. Returns
    "(not provided)" for anything empty. Format both scalar and list metadata
    from the ingestion payload.
    """
    if isinstance(value, list):
        return "; ".join(str(item) for item in value) or "(not provided)"
    return str(value) if value else "(not provided)"


def retrieve_units(query, client, qdrant, models, *, metadata_context=None, debug=None):
    """Embed a query and retrieve five units without modifying the collection.

    This is the retrieval half of RAG. Steps: validate the collection geometry,
    embed the question with OpenAI, search Qdrant by cosine similarity, and
    optionally blend in a metadata-filtered search.

    Input:
        query            the question text
        client           OpenAI client (used for the embedding call)
        qdrant           QdrantClient
        models           the qdrant_client models module, injected by the caller
        metadata_context optional dict of detected_* hints. Omit it and you get
                         the plain semantic top-five, which is what the CLI and
                         the older scripts do.
        debug            optional dict; when given, the retrieval_* diagnostic
                         fields are written into it for the graph state.
    Output: a list of Qdrant ScoredPoint objects (payload included, vectors not).

    Raises: ValueError if the collection is not an unnamed 1536-dimension cosine
    vector, or if OpenAI returns a malformed embedding - a silent mismatch here
    would produce quietly wrong search results.
    """
    vectors = qdrant.get_collection(COLLECTION).config.params.vectors
    if not isinstance(vectors, models.VectorParams) or (
        vectors.size != DIMENSIONS or vectors.distance != models.Distance.COSINE
    ):
        raise ValueError("Expected an unnamed 1536-dimensional Cosine vector")
    embedding = client.embeddings.create(
        model=MODEL, input=query, dimensions=DIMENSIONS, encoding_format="float",
    ).data[0].embedding
    if len(embedding) != DIMENSIONS or not all(math.isfinite(v) for v in embedding):
        raise ValueError("OpenAI returned an invalid embedding vector")
    # Existing callers without metadata keep the original semantic top-five path.
    broad = qdrant.query_points(
        collection_name=COLLECTION, query=embedding, limit=TOP_K,
        with_payload=True, with_vectors=False,
    ).points
    if metadata_context is None:
        return broad
    from app.graph.retrieval_metadata import metadata_filter, merge_candidates
    context = metadata_context
    query_filter, description = metadata_filter(context, models)
    details = {"retrieval_filters_applied": description,
               "retrieval_fallback_used": query_filter is None,
               "retrieval_fallback_reason": "No confident metadata filter; semantic search." if query_filter is None else "",
               "retrieval_broad_search_used": True}
    results = broad
    if query_filter is not None:
        filtered = qdrant.query_points(
            collection_name=COLLECTION, query=embedding, query_filter=query_filter,
            limit=TOP_K, with_payload=True, with_vectors=False,
        ).points
        results, useful_count = merge_candidates(broad, filtered, context, TOP_K)
        details["retrieval_fallback_used"] = useful_count < TOP_K
        details["retrieval_fallback_reason"] = (
            f"Only {useful_count} useful filtered results; merged broader semantic results."
            if useful_count < TOP_K else "")
    if debug is not None:
        debug.update(details)
    return results


def main() -> int:
    """CLI: print the five retrieved units with scores, sources and a text preview.

    Exit code 0 on success, 1 on any failure. Error messages deliberately report
    only the exception type and HTTP status, never the provider's response body,
    which can contain credentials.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", help="Query text, enclosed in quotes")
    args = parser.parse_args()
    query = args.query.strip()
    if not query:
        parser.error("query must not be empty")

    try:
        from dotenv import load_dotenv
    except ImportError:
        print("ERROR: Install python-dotenv from requirements.txt first.", file=sys.stderr)
        return 1
    load_dotenv(PROJECT_ROOT / ".env", override=False)
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        print("ERROR: Set the OPENAI_API_KEY environment variable.", file=sys.stderr)
        return 1
    qdrant_url = os.environ.get("QDRANT_URL", "").strip() or "http://localhost:6333"
    try:
        from openai import OpenAI
        from qdrant_client import QdrantClient, models
    except ImportError:
        print("ERROR: Install the dependencies in requirements.txt first.", file=sys.stderr)
        return 1

    stage = "connecting to Qdrant and checking the existing collection"
    try:
        with ExitStack() as stack:
            qdrant = QdrantClient(url=qdrant_url, timeout=30)
            stack.callback(qdrant.close)
            client = stack.enter_context(OpenAI(api_key=api_key, timeout=60, max_retries=2))
            stage = "retrieving knowledge; check collection, API credentials, quota, connection, and input size"
            results = retrieve_units(query, client, qdrant, models)

            print(f"\nQuery: {query}")
            print(f"Results: {len(results)} (Cosine similarity; higher is more similar)")
            if not results:
                print("No knowledge units found.")
            for rank, result in enumerate(results, start=1):
                payload = result.payload or {}
                preview = textwrap.shorten(
                    str(payload.get("text") or "(no knowledge text)"),
                    width=350,
                    placeholder="...",
                )
                print(f"\n{rank}. {display_value(payload.get('title'))}")
                print(f"   Similarity score: {result.score:.4f}")
                print(f"   Category: {display_value(payload.get('category'))}")
                print(f"   Source: {display_value(payload.get('source'))}")
                print(f"   Evidence level: {display_value(payload.get('evidence_level'))}")
                print(f"   Preview: {preview}")
            stage = "closing API clients"
        return 0
    except Exception as exc:
        # Do not print raw API errors, which can include credential details.
        status = getattr(exc, "status_code", None)
        detail = f", HTTP {status}" if status is not None else ""
        print(f"ERROR while {stage}: {type(exc).__name__}{detail}.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

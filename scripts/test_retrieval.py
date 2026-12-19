"""CLI: show the five knowledge units retrieved for a question.

Usage: python scripts/test_retrieval.py "How can I improve a signup flow?"
       python scripts/test_retrieval.py "..." --search-query "progressive disclosure, field count"

The retrieval layer itself now lives in app/rag/retrieval.py. This file used to BE
that layer (the app imported it despite the test_ name); it is now only a CLI, and
re-exports the old names so existing imports keep working.

Read-only: it searches the collection and never writes.
"""

import argparse
from contextlib import ExitStack
import os
import sys
import textwrap
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import (CANDIDATE_K, COLLECTION, EMBEDDING_DIMENSIONS as DIMENSIONS,  # noqa: F401
                        EMBEDDING_MODEL as MODEL, PROJECT_ROOT, TOP_K)


def display_value(value):
    """Format a payload field that may be a string or a list."""
    if isinstance(value, list):
        return "; ".join(str(item) for item in value) or "(not provided)"
    return str(value) if value else "(not provided)"


def retrieve_units(query, client, qdrant, models=None, *, search_queries=None, **_ignored):
    """Backward-compatible wrapper: returns the fused units as plain dicts."""
    from app.rag.retrieval import retrieve
    return retrieve(query, client, qdrant, search_queries=search_queries).units


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", help="Query text, enclosed in quotes")
    parser.add_argument("--search-query", default="", help="optional extra retrieval query")
    args = parser.parse_args()
    query = args.query.strip()
    if not query:
        parser.error("query must not be empty")
    from dotenv import load_dotenv
    load_dotenv(PROJECT_ROOT / ".env", override=False)
    if not os.environ.get("OPENAI_API_KEY", "").strip():
        print("ERROR: Set the OPENAI_API_KEY environment variable.", file=sys.stderr)
        return 1
    from openai import OpenAI
    from qdrant_client import QdrantClient
    from app.config import qdrant_api_key, qdrant_url
    try:
        with ExitStack() as stack:
            qdrant = QdrantClient(url=qdrant_url(), api_key=qdrant_api_key(), timeout=30, check_compatibility=False)
            stack.callback(qdrant.close)
            client = stack.enter_context(OpenAI(timeout=60, max_retries=2))
            units = retrieve_units(query, client, qdrant,
                                   search_queries=[args.search_query] if args.search_query else None)
        print(f"\nQuery: {query}")
        for unit in units:
            preview = textwrap.shorten(unit["text"], width=300, placeholder="...")
            print(f"\n[{unit['label']}] {display_value(unit.get('title'))}  (score {unit.get('score')})")
            print(f"   Category: {display_value(unit.get('category'))}; "
                  f"Evidence: {display_value(unit.get('evidence_level'))}")
            print(f"   Source: {display_value(unit.get('source'))}")
            print(f"   Preview: {preview}")
        return 0
    except Exception as exc:
        status = getattr(exc, "status_code", None)
        print(f"ERROR: {type(exc).__name__}{f', HTTP {status}' if status else ''}.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

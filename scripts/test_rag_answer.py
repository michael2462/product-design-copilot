"""CLI: plain single-shot RAG (retrieve -> answer) with no guardrails or retries.

Usage: python scripts/test_rag_answer.py "How can I improve a signup flow?"

The prompts now live in app/rag/prompts.py and the model wrapper in app/rag/llm.py.
This file used to own them (the graph imported it despite the test_ name); it is now
only a CLI, and re-exports the old names so existing imports keep working. Use it to
see what the bare RAG step produces compared with the full graph.
"""

import argparse
from contextlib import ExitStack
import json
import os
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import DEFAULT_CHAT_MODEL as LLM_MODEL, PROJECT_ROOT  # noqa: F401
from app.rag.prompts import GENERATION_PROMPT as SYSTEM_INSTRUCTION  # noqa: F401


def build_context(units):
    """Backward-compatible: JSON context for already formatted units."""
    return json.dumps(units, ensure_ascii=False, indent=2)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question", help="UX/product-design question, enclosed in quotes")
    question = parser.parse_args().question.strip()
    if not question:
        parser.error("question must not be empty")
    from dotenv import load_dotenv
    load_dotenv(PROJECT_ROOT / ".env", override=False)
    if not os.environ.get("OPENAI_API_KEY", "").strip():
        print("ERROR: Set OPENAI_API_KEY in .env or the environment.", file=sys.stderr)
        return 1
    from openai import OpenAI
    from qdrant_client import QdrantClient
    from app.config import qdrant_api_key, qdrant_url
    from app.rag import llm
    from app.rag.retrieval import retrieve
    try:
        with ExitStack() as stack:
            qdrant = QdrantClient(url=qdrant_url(), api_key=qdrant_api_key(), timeout=30, check_compatibility=False)
            stack.callback(qdrant.close)
            client = stack.enter_context(OpenAI(timeout=60, max_retries=2))
            units = retrieve(question, client, qdrant).units
            answer = llm.text(client, system=SYSTEM_INSTRUCTION, data={
                "question": question,
                "retrieved_knowledge": [{k: u.get(k) for k in ("label", "title", "source", "text")}
                                        for u in units]})
        print(answer)
        print("\nRetrieved knowledge units supplied as context:")
        for unit in units:
            print(f"[{unit['label']}] {unit['title']} (score: {unit['score']})")
        return 0
    except Exception as exc:
        status = getattr(exc, "status_code", None)
        print(f"ERROR: {type(exc).__name__}{f', HTTP {status}' if status else ''}.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

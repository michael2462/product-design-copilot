"""Live retrieval checks: python -m scripts.test_metadata_retrieval

Runs the real triage and retrieval nodes (OpenAI + local Qdrant) and stops before
generation, so no review is written. Checks that each question reaches the
knowledge it needs: the category it is about appears in the top three, and the
triage retrieval query is used. Uses the existing .env and collection; no writes.
"""

from contextlib import ExitStack
import json

from dotenv import load_dotenv
from openai import OpenAI
from qdrant_client import QdrantClient

from app.config import PROJECT_ROOT, qdrant_api_key, qdrant_url
from app.graph.product_design_graph import build_graph, initial_state

CASES = [
    ("A", "My mobile signup flow has 7 steps and users abandon it.", "05-forms-multistep-flows"),
    ("B", "My analytics dashboard has too many charts and users cannot understand what matters.",
     "11-dashboards-data-visualization"),
    ("C", "Users say my form is difficult to use with a keyboard. What should I improve?",
     "06-accessibility"),
    ("D", "Users click Export and nothing seems to happen for 20 seconds, so they click again.",
     "01-ux-heuristics"),
]


def main():
    load_dotenv(PROJECT_ROOT / ".env", override=False)
    failures = []
    with ExitStack() as stack:
        client = stack.enter_context(OpenAI(timeout=60, max_retries=2))
        qdrant = QdrantClient(url=qdrant_url(), api_key=qdrant_api_key(), timeout=30, check_compatibility=False)
        stack.callback(qdrant.close)
        graph = build_graph(client, qdrant)
        for name, query, category in CASES:
            try:
                state = initial_state(query)
                for event in graph.stream(state, stream_mode="updates",
                                          interrupt_before=["generate_review"]):
                    for _node, update in event.items():
                        state.update(update or {})
                assert state["input_allowed"] and state["context_sufficient"], "not routed to review"
                units = state["retrieved_knowledge"]
                assert len(units) == 5, len(units)
                assert len(state["retrieval_queries"]) == 2, state["retrieval_queries"]
                assert any(u["category"] == category for u in units[:3]), "category not in top 3"
                print(f"{name}: PASS; queries={json.dumps(state['retrieval_queries'])}", flush=True)
                for u in units:
                    print(f"  [{u['label']}] {u['id']} {u['title']} ({u['score']})", flush=True)
            except Exception as exc:
                failures.append(name)
                print(f"{name}: FAIL ({type(exc).__name__}: {exc})", flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

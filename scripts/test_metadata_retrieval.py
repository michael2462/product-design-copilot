"""Live retrieval checks: python -m scripts.test_metadata_retrieval

Runs real guardrail/analysis/retrieval nodes, stopping before generation.
If the existing context gate asks for clarification, tests retrieval separately
without changing that gate. Uses the existing .env and collection; no writes.
"""

from contextlib import ExitStack
import json
import os

from dotenv import load_dotenv
from openai import OpenAI
from qdrant_client import QdrantClient, models

from app.graph.product_design_graph import build_graph, initial_state
from scripts.test_retrieval import PROJECT_ROOT, retrieve_units

CASES = [
    ("A", "My mobile signup flow has 7 steps and users abandon it.", "mobile", None),
    ("B", "My analytics dashboard has too many charts and users cannot understand what matters.", None, "dashboards-data-visualization"),
    ("C", "Users say my form is difficult to use with a keyboard. What should I improve?", None, "accessibility"),
    ("D", "My flow feels confusing. What should I improve?", None, None),
]


def main():
    load_dotenv(PROJECT_ROOT / ".env", override=False)
    failures = []
    with ExitStack() as stack:
        client = stack.enter_context(OpenAI(timeout=60, max_retries=2))
        qdrant = QdrantClient(url=os.getenv("QDRANT_URL") or "http://localhost:6333",
                              timeout=30, check_compatibility=False)
        stack.callback(qdrant.close)
        graph = build_graph(client, qdrant)
        for name, query, platform, category in CASES:
            try:
                state = initial_state(query)
                nodes = []
                for event in graph.stream(state, stream_mode="updates",
                                          interrupt_before=["generate_review", "clarify_context"]):
                    for node, update in event.items():
                        nodes.append(node)
                        state.update(update)
                assert state["input_allowed"], "Scope rejection"
                assert state["detected_platform"] == platform, state["detected_platform"]
                assert state["detected_category"] == category, state["detected_category"]
                if not state["context_sufficient"]:
                    print(f"{name}: existing graph requests clarification; checking retrieval independently.", flush=True)
                    debug = {}
                    points = retrieve_units(query, client, qdrant, models, metadata_context=state, debug=debug)
                    state.update(debug)
                    items = [p.payload for p in points]
                else:
                    items = state["retrieved_knowledge"]
                assert len(items) == 5, len(items)
                if name == "A":
                    assert state["retrieval_filters_applied"]["applies_to"] == {"text": "mobile"}
                    assert any("forms" in p["category"] for p in items), "Lost general flow guidance"
                elif name in ("B", "C"):
                    assert any(category in p["category"] for p in items[:3]), "Category missing from top three"
                else:
                    assert state["retrieval_filters_applied"] == {}
                    assert state["retrieval_fallback_used"]
                    baseline = retrieve_units(query, client, qdrant, models)
                    assert [p["title"] for p in items] == [p.payload["title"] for p in baseline]
                print(f"{name}: PASS; nodes={nodes}", flush=True)
                print(json.dumps({k: state[k] for k in (
                    "detected_platform", "detected_category", "retrieval_filters_applied",
                    "retrieval_fallback_used", "retrieval_fallback_reason")}), flush=True)
                for p in items:
                    print(f"  {p['title']} | {p['category']} | {p['evidence_level']}", flush=True)
            except Exception as exc:
                failures.append(name)
                print(f"{name}: FAIL ({type(exc).__name__})", flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

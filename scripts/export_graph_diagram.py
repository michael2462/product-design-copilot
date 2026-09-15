"""python -m scripts.export_graph_diagram

Renders docs/langgraph_visualization.png from the REAL compiled StateGraph.
Uses stub clients: build_graph only stores them in closures, so no API calls
and no network access are needed to draw the topology.
"""

import sys
from unittest.mock import Mock

from app.graph.product_design_graph import build_graph
from scripts.test_retrieval import PROJECT_ROOT

OUTPUT = PROJECT_ROOT / "docs" / "langgraph_visualization.png"


def main():
    graph = build_graph(Mock(), Mock())
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    drawable = graph.get_graph()
    try:
        OUTPUT.write_bytes(drawable.draw_mermaid_png())
    except Exception as exc:
        # draw_mermaid_png calls a remote renderer; fall back to the .mmd source.
        mermaid = PROJECT_ROOT / "docs" / "langgraph_visualization.mmd"
        mermaid.write_text(drawable.draw_mermaid(), encoding="utf-8")
        print(f"PNG render unavailable ({type(exc).__name__}). Wrote {mermaid.name} instead.",
              file=sys.stderr)
        return 1
    nodes = [n for n in drawable.nodes if n not in ("__start__", "__end__")]
    print(f"Wrote {OUTPUT} ({OUTPUT.stat().st_size} bytes)")
    print(f"Nodes ({len(nodes)}): {', '.join(sorted(nodes))}")
    print(f"Edges: {len(drawable.edges)} "
          f"({sum(1 for e in drawable.edges if e.conditional)} conditional)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

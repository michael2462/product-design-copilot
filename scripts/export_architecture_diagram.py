"""python -m scripts.export_architecture_diagram

Renders docs/diagram_architecture.png from docs/diagram_architecture.mmd using
the same mermaid renderer LangGraph uses. The .mmd source stays in the repo so
the diagram can be edited and re-rendered without redrawing it by hand.
"""

import base64
import sys

import httpx

from scripts.test_retrieval import PROJECT_ROOT

SOURCE = PROJECT_ROOT / "docs" / "diagram_architecture.mmd"
OUTPUT = PROJECT_ROOT / "docs" / "diagram_architecture.png"
RENDERER = "https://mermaid.ink/img/"


def main():
    mermaid = SOURCE.read_text(encoding="utf-8")
    encoded = base64.urlsafe_b64encode(mermaid.encode("utf-8")).decode("ascii")
    try:
        response = httpx.get(f"{RENDERER}{encoded}?type=png&bgColor=ffffff", timeout=60,
                             follow_redirects=True)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        print(f"Render failed ({type(exc).__name__}). The .mmd source is still valid; "
              f"paste it into https://mermaid.live to export manually.", file=sys.stderr)
        return 1
    OUTPUT.write_bytes(response.content)
    print(f"Wrote {OUTPUT} ({OUTPUT.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

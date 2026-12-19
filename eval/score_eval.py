"""UX Score consistency eval: review each screen several times and measure the spread.

    python eval/score_eval.py                 # 3 runs per screen (about $0.006 per run)
    python eval/score_eval.py --runs 5 --out eval/results/score_consistency.json
    python eval/score_eval.py --render        # re-render the PNGs (needs playwright)

What it reports per screen
    overall      the overall score of every run (None = not enough evidence)
    spread       max - min of the shown (validated) overall scores; target <= 0.5 (one half star)
    dimensions   per dimension: the scores of every run, "na" when not assessed
    agreement    share of (dimension, run) pairs equal to that dimension's most common
                 value: 1.0 means every run judged every dimension the same way
    bounds       whether the median overall score respects expectations.json, rough
                 sanity bounds (the weak form must not score like the clear one)

Runs the full review graph (triage, retrieval, generation with the rubric,
verification) with the real OpenAI and Qdrant settings from .env, exactly as /review
does for a guest screenshot review.
"""

from __future__ import annotations

import argparse
import base64
from collections import Counter
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
SCREENS = ROOT / "eval" / "datasets" / "screens"
SIZES = {"dashboard": (1000, 640)}


def render():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for html in sorted(SCREENS.glob("*.html")):
            width, height = SIZES.get(html.stem, (420, 640))
            page = browser.new_page(viewport={"width": width, "height": height})
            page.goto(html.as_uri())
            page.screenshot(path=str(html.with_suffix(".png")))
            page.close()
            print("rendered", html.with_suffix(".png").name)
        browser.close()


def data_url(path):
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()


def summarize(name, runs, expect):
    overall = [r["overall"] for r in runs]
    numeric = [o for o in overall if o is not None]
    dims = {}
    for r in runs:
        for d in r["dimensions"]:
            dims.setdefault(d["id"], []).append(d["score"] if d["status"] == "assessed" else "na")
    pairs = sum(len(v) for v in dims.values())
    agree = sum(Counter(v).most_common(1)[0][1] for v in dims.values())
    median = statistics.median(numeric) if numeric else None
    bounds_ok = median is not None and \
        median <= expect.get("overall_max", 5) and median >= expect.get("overall_min", 0)
    na_ok = all(all(v == "na" for v in dims.get(d, [])) for d in expect.get("not_assessed", []))
    near = sum(1 for o in numeric if abs(o - median) <= 0.5) if numeric else 0
    return {"screen": name, "overall": overall, "median": median, "near_median": near,
            "spread": (max(numeric) - min(numeric)) if len(numeric) >= 2 else None,
            "dimensions": dims, "agreement": round(agree / pairs, 3) if pairs else None,
            "within_bounds": bounds_ok, "expected_not_assessed_ok": na_ok,
            "validated": [r["validated"] for r in runs], "cost_usd": round(sum(r["cost"] for r in runs), 4),
            # what each run saw: the factors behind every dimension score, for diagnosis
            "factors": [{d["id"]: [f"{f['severity'] or '+'}: {f['text']}" for f in d["factors"]]
                         for d in r["dimensions"]} for r in runs]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--screens", nargs="*", help="screen names (default: all)")
    parser.add_argument("--out", help="write the JSON report here")
    parser.add_argument("--render", action="store_true", help="re-render PNGs from the HTML files")
    args = parser.parse_args()
    if args.render:
        render()
        return 0

    from dotenv import load_dotenv
    from openai import OpenAI
    from qdrant_client import QdrantClient
    from app import config
    from app.graph.product_design_graph import build_graph, initial_state
    from app.observability import end_request, new_request

    load_dotenv(ROOT / ".env", override=False)
    client = OpenAI(timeout=config.openai_timeout(), max_retries=2)
    qdrant = QdrantClient(url=config.qdrant_url(), api_key=config.qdrant_api_key(), timeout=30,
                          check_compatibility=False)
    graph = build_graph(client, qdrant)
    expectations = json.loads((SCREENS / "expectations.json").read_text())

    report = []
    for png in sorted(SCREENS.glob("*.png")):
        if args.screens and png.stem not in args.screens:
            continue
        runs = []
        for i in range(args.runs):
            metrics, token = new_request()
            try:
                state = graph.invoke(initial_state("", data_url(png)))
            finally:
                end_request(token)
            score = (state.get("review") or {}).get("assessment") or {"overall": None, "dimensions": []}
            runs.append({"overall": score["overall"] if state["validated"] else None,
                         "dimensions": score["dimensions"], "validated": state["validated"],
                         "cost": metrics.cost_usd})
            print(f"{png.stem} run {i + 1}: overall={score['overall']} validated={state['validated']} "
                  + " ".join(f"{d['id']}={d['score'] or 'na'}" for d in score["dimensions"]))
        report.append(summarize(png.stem, runs, expectations.get(png.stem, {})))

    print("\nscreen          median  spread  agreement  bounds  overall per run")
    for r in report:
        print(f"{r['screen']:<15} {str(r['median']):<7} {str(r['spread']):<7} {str(r['agreement']):<10} "
              f"{'ok' if r['within_bounds'] and r['expected_not_assessed_ok'] else 'MISS':<7} {r['overall']}")
    stable = sum(1 for r in report if r["spread"] is not None and r["spread"] <= 0.5)
    near = sum(r["near_median"] for r in report)
    shown = sum(sum(1 for v in r["validated"] if v) for r in report)
    total = sum(len(r["validated"]) for r in report)
    print(f"\nvalidated (score shown): {shown}/{total} runs; stable (spread <= 0.5): {stable}/{len(report)} screens; "
          f"within half a star of the screen's median: {near}/{shown} shown scores; "
          f"cost ${sum(r['cost_usd'] for r in report):.3f}")
    if args.out:
        Path(args.out).write_text(json.dumps({"runs_per_screen": args.runs, "screens": report}, indent=2),
                                  encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())

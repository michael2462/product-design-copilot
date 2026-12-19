"""Visual research benchmark: n8n design vs the Python engine, on the same inputs.

    python eval/visual_eval.py                  # both engines
    python eval/visual_eval.py --engines python

Inputs (eval/datasets/visual.jsonl, generated from e2e.jsonl on first run): the UX
issue, the principle (title of the first gold unit) and the source URLs those gold
units cite - exactly what the UI sends after a review.

Engines
    n8n_live     the running n8n webhook, as deployed (reports its real status)
    n8n_design   the n8n workflow's own extraction code (run in Node.js from the
                 exported workflow JSON) + its identical ranking prompt and model
                 settings + its response builder. Measures the design even while the
                 live workflow's OpenAI credential is broken.
    python       app.research.service.research (new engine)

Metrics per request: latency, examples returned, ranking tokens and cost, image
availability (each visual_url fetched independently), duplicate images, and a blind
vision judge (gpt-4.1 looks at the actual image) scoring relevance 0-3:
    3 directly shows the issue or its solution in a real UI / clear diagram
    2 related UI example, partially relevant
    1 tangential (generic illustration, photo, unrelated UI)
    0 irrelevant, decorative, or the image does not load
"""

from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import time

from common import DATASETS, ROOT, UsageMeter, load_jsonl, save_result

from dotenv import load_dotenv

load_dotenv(ROOT / ".env", override=False)

JUDGE_MODEL = "gpt-4.1"
N8N_URL = "http://localhost:5678/webhook/product-design-visual-research"


def build_dataset():
    path = DATASETS / "visual.jsonl"
    if path.exists():
        return load_jsonl("visual.jsonl")
    import yaml
    from scripts.ingest_knowledge_base import discover_files, parse_unit
    units = {}
    for f in discover_files():
        payload, _ = parse_unit(f, yaml)
        units[f.name[:5]] = payload
    rows = []
    for case in load_jsonl("e2e.jsonl"):
        urls = []
        for uid in case["gold"]:
            for url in units[uid]["source_url"]:
                if url not in urls:
                    urls.append(url)
        rows.append({"id": case["id"].replace("E", "V"), "issue": case["query"],
                     "principle": units[case["gold"][0]]["title"], "source_urls": urls[:6]})
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", "utf-8")
    return rows


# --------------------------------------------------------------------------- #
#  n8n design emulation                                                       #
# --------------------------------------------------------------------------- #

def n8n_prompt():
    wf = json.loads((ROOT / "n8n" / "product-design-visual-research.json").read_text("utf-8"))
    node = next(n for n in wf["nodes"] if n["name"] == "Rank with OpenAI")
    return node["parameters"]["messages"]["values"][0]["content"]


def n8n_design(row, client):
    import html as htmllib
    import re
    import httpx
    sources = []
    with httpx.Client(timeout=30, follow_redirects=True) as http:
        for url in row["source_urls"]:
            try:
                r = http.get(url)
                ok = 200 <= r.status_code < 300
                content = r.text if ok else ""
                title = re.search(r"<title\b[^>]*>([\s\S]*?)</title\s*>", content, re.I)
                sources.append({"source_url": url, "success": ok, "status_code": r.status_code,
                                "content_type": r.headers.get("content-type"),
                                "title": htmllib.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]*>", "", title.group(1))).strip()) if title else None,
                                "content": content})
            except httpx.HTTPError as exc:
                sources.append({"source_url": url, "success": False, "status_code": None,
                                "error": type(exc).__name__})
    proc = subprocess.run(["node", str(ROOT / "eval" / "n8n_extract.js")],
                          input=json.dumps({"issue": row["issue"], "principle": row["principle"],
                                            "sources": sources}),
                          capture_output=True, text=True, encoding="utf-8", timeout=120)
    if proc.returncode:
        raise RuntimeError(proc.stderr[-500:])
    normalized = json.loads(proc.stdout)
    candidates = normalized["candidates"]
    if not candidates:
        return {"status": "no_visual_references", "examples": []}, {"candidates": 0}
    response = client.chat.completions.create(
        model="gpt-4.1-mini", temperature=0.1, response_format={"type": "json_object"},
        messages=[{"role": "system", "content": n8n_prompt()},
                  {"role": "user", "content": json.dumps({"issue": row["issue"], "principle": row["principle"],
                                                          "candidates": candidates})}])
    selection = json.loads(response.choices[0].message.content)
    allowed = {c["candidate_id"]: c for c in candidates}
    seen, examples = set(), []
    for choice in selection.get("examples", []):
        c = allowed.get(choice.get("candidate_id"))
        if not c or c["visual_url"] in seen or not str(choice.get("why_relevant", "")).strip():
            continue
        seen.add(c["visual_url"])
        examples.append({"source_title": c["source_title"], "source_url": c["source_url"],
                         "visual_url": c["visual_url"], "why_relevant": choice["why_relevant"],
                         "takeaway": choice.get("takeaway", "")})
        if len(examples) == 5:
            break
    return ({"status": "completed" if examples else "no_visual_references", "examples": examples},
            {"candidates": len(candidates)})


def n8n_live(row, client):
    import httpx
    r = httpx.post(N8N_URL, json={k: row[k] for k in ("issue", "principle", "source_urls")}, timeout=200)
    data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    return {"status": data.get("status", f"http_{r.status_code}"), "examples": data.get("examples", []),
            "http_status": r.status_code}, {}


def python_engine(row, client):
    from app.research import service
    from app.research.fetch import IMAGE_CACHE, PAGE_CACHE
    service.RESULT_CACHE.clear()
    PAGE_CACHE.clear()
    IMAGE_CACHE.clear()
    result, status = service.research(dict(row), client)
    return {"status": result["status"], "examples": result["examples"], "http_status": status}, {}


# --------------------------------------------------------------------------- #
#  Measurement                                                                #
# --------------------------------------------------------------------------- #

JUDGE_PROMPT = """You rate whether an image is a useful visual reference for a UX recommendation.
You see the UX issue, the principle, and the image. Score relevance 0-3:
3 = directly shows the issue or its solution in a real interface, or a clear diagram of it
2 = a related UI example, partially relevant
1 = tangential: generic illustration, photo, or an unrelated interface
0 = irrelevant or decorative
Return JSON {"relevance": int, "is_interface_or_diagram": bool, "note": short string}."""


BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/131.0 Safari/537.36")


def probe(url):
    """Independent availability check (not the engine's cache): (ok, content_type, bytes)."""
    import httpx
    try:
        r = httpx.get(url, timeout=15, follow_redirects=True, headers={"User-Agent": BROWSER_UA})
        ctype = r.headers.get("content-type", "").split(";")[0].strip().lower()
        ok = r.status_code == 200 and ctype.startswith("image/")
        return ok, ctype, (r.content if ok and len(r.content) < 8_000_000 else None)
    except Exception:
        return False, "", None


def judge_image(client, row, url, ctype, data):
    import base64
    if ctype not in ("image/png", "image/jpeg", "image/jpg", "image/webp", "image/gif") or not data:
        return {"relevance": None, "ui": None, "note": f"not judgeable ({ctype or 'no data'})"}
    data_url = f"data:{ctype};base64," + base64.b64encode(data).decode("ascii")
    try:
        r = client.chat.completions.create(
            model=JUDGE_MODEL, temperature=0, response_format={"type": "json_object"}, max_tokens=150,
            messages=[{"role": "system", "content": JUDGE_PROMPT},
                      {"role": "user", "content": [
                          {"type": "text", "text": json.dumps({"issue": row["issue"], "principle": row["principle"]})},
                          {"type": "image_url", "image_url": {"url": data_url, "detail": "low"}}]}])
        data = json.loads(r.choices[0].message.content)
        return {"relevance": int(data.get("relevance", 0)), "ui": bool(data.get("is_interface_or_diagram")),
                "note": str(data.get("note", ""))[:160]}
    except Exception as exc:   # the judge could not load the image
        return {"relevance": 0, "ui": False, "note": f"judge error {type(exc).__name__}"}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--engines", default="n8n_live,n8n_design,python")
    parser.add_argument("--label", default="")
    args = parser.parse_args()
    from openai import OpenAI
    from app.research.extract import image_key
    client = OpenAI(timeout=120, max_retries=2)
    rows = build_dataset()
    engines = {"n8n_live": n8n_live, "n8n_design": n8n_design, "python": python_engine}
    report = {}
    for name in [e.strip() for e in args.engines.split(",") if e.strip()]:
        per_row = []
        for row in rows:
            with UsageMeter.track() as usage:
                start = time.perf_counter()
                try:
                    result, extra = engines[name](row, client)
                    error = None
                except Exception as exc:
                    result, extra, error = {"status": "error", "examples": []}, {}, type(exc).__name__
                seconds = time.perf_counter() - start
            examples = result["examples"]
            probes = [probe(e["visual_url"]) for e in examples]
            available = [ok for ok, _, _ in probes]
            keys = [image_key(e["visual_url"]) for e in examples]
            judged = [judge_image(client, row, e["visual_url"], ctype, data) if ok else
                      {"relevance": 0, "ui": False, "note": "image did not load"}
                      for e, (ok, ctype, data) in zip(examples, probes)]
            entry = {"id": row["id"], "status": result["status"], "error": error,
                     "seconds": round(seconds, 2), "examples": len(examples), **extra,
                     "ranking_usage": usage.summary(), "available": available,
                     "duplicates": len(keys) - len(set(keys)), "judge": judged,
                     "visual_urls": [e["visual_url"] for e in examples]}
            per_row.append(entry)
            print(f"{name:<11} {row['id']}: {result['status']:<22} {seconds:5.1f}s ex={len(examples)} "
                  f"avail={sum(available)}/{len(available)} rel={[j['relevance'] for j in judged]}", flush=True)
        report[name] = {"rows": per_row, "summary": summarize(per_row)}
        print(name, json.dumps(report[name]["summary"]), flush=True)
    suffix = f"_{args.label}" if args.label else ""
    print("Saved", save_result(f"visual{suffix}.json", report))


def summarize(rows):
    examples = [j for r in rows for j in r["judge"]]
    scored = [j for j in examples if j["relevance"] is not None]
    ok_rows = [r for r in rows if r["status"] in ("completed", "no_visual_references")]
    return {
        "requests": len(rows),
        "success_rate": round(len(ok_rows) / len(rows), 3),
        "requests_with_examples": sum(r["examples"] > 0 for r in rows),
        "examples_total": len(examples),
        "examples_per_request": round(len(examples) / len(rows), 2),
        "image_available_rate": round(sum(a for r in rows for a in r["available"]) / len(examples), 3) if examples else None,
        "duplicate_examples": sum(r["duplicates"] for r in rows),
        "not_judgeable": len(examples) - len(scored),
        "mean_relevance": round(statistics.mean(j["relevance"] for j in scored), 3) if scored else None,
        "useful_examples_rel_ge_2": sum(j["relevance"] >= 2 for j in scored),
        "useful_per_request": round(sum(j["relevance"] >= 2 for j in scored) / len(rows), 2),
        "precision_rel_ge_2": round(sum(j["relevance"] >= 2 for j in scored) / len(scored), 3) if scored else None,
        "latency_mean_s": round(statistics.mean(r["seconds"] for r in rows), 2),
        "latency_max_s": round(max(r["seconds"] for r in rows), 2),
        "ranking_prompt_tokens_mean": round(statistics.mean(r["ranking_usage"]["prompt_tokens"] for r in rows)),
        "ranking_cost_mean_usd": round(statistics.mean(r["ranking_usage"]["cost_usd"] for r in rows), 6),
    }


if __name__ == "__main__":
    main()

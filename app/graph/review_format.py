"""The structured review and its plain-text rendering.

The generator returns JSON (app/rag/prompts.py review_schema):

    summary     executive summary, 2-3 sentences, naming the first one or two changes
    based_on    what the review rests on (screenshot or assumed context)
    sections    [{title, points: [{heading, basis, priority, body, more, citations}]}]

Each recommendation lives in exactly one point: the heading names the issue and its
fix, body is one paragraph (what is wrong, why it matters, the change), more is
optional supporting detail that the UI puts behind a disclosure.

normalize_review() makes that safe to render: trims text, moves any inline "[K2]" the
model wrote into the point's citations, drops empty items, caps the counts and merges
near-duplicate points (the prompt asks for no repetition; this enforces it).
render_text() turns it into the plain-text answer with inline [K#] citations. That text
is what the verifier judges, what the deterministic citation checks read, what the CLI
prints, and what /review returns as "answer" for clients that read text.
"""

from __future__ import annotations

import re

MAX_SECTIONS = 5
MAX_POINTS = 4            # per section
MAX_TOTAL_POINTS = 7
DUPLICATE_OVERLAP = 0.5   # word overlap (Jaccard) above which two points say the same

BASIS_TEXT = {"observed": "seen in the screenshot", "reported": "stated by the user",
              "assumed": "assumption to check"}
PRIORITIES = ("high", "medium", "low")

_INLINE = re.compile(r"\s*\[(K\d+(?:\s*,\s*K\d+)*)\]")
_WORD = re.compile(r"[a-z0-9]+")
_STOP = set("a an and are as at be by can do does for from has have how in into is it its "
            "of on or so that the their them then there these this to too use users user "
            "was were will with without your you more less make makes".split())


def _text(value):
    return re.sub(r"\s+", " ", value).strip() if isinstance(value, str) else ""


def _item_text(value, citations, known):
    """Strip inline [K#] groups whose labels are all known, adding them to citations.

    A group with an unknown label stays in the text, so citation_problems() still sees
    it and the answer is regenerated instead of silently losing the bad reference."""
    def move(match):
        found = re.findall(r"K\d+", match.group(1))
        if not all(label in known for label in found):
            return match.group(0)
        for label in found:
            if label not in citations:
                citations.append(label)
        return ""
    return _text(_INLINE.sub(move, _text(value)))


def _citations(value, known):
    out = []
    for label in value if isinstance(value, list) else []:
        if isinstance(label, str) and label in known and label not in out:
            out.append(label)
    return out


def _words(point):
    return {w for w in _WORD.findall(f"{point['heading']} {point['body']}".lower())
            if w not in _STOP and len(w) > 2}


def _same_point(a, b):
    wa, wb = _words(a), _words(b)
    return bool(wa and wb) and len(wa & wb) / len(wa | wb) >= DUPLICATE_OVERLAP


def normalize_review(review, labels):
    known = set(labels)
    out = {"summary": "", "based_on": "", "sections": []}
    if not isinstance(review, dict):
        return out
    out["summary"] = _item_text(review.get("summary"), [], known)
    out["based_on"] = _item_text(review.get("based_on"), [], known)
    kept = []
    for section in (review.get("sections") or [])[:MAX_SECTIONS]:
        if not isinstance(section, dict):
            continue
        points = []
        for raw in (section.get("points") or [])[:MAX_POINTS]:
            if not isinstance(raw, dict) or len(kept) >= MAX_TOTAL_POINTS:
                continue
            cites = _citations(raw.get("citations"), known)
            point = {
                "heading": _item_text(raw.get("heading"), cites, known),
                "basis": raw.get("basis") if raw.get("basis") in BASIS_TEXT else "assumed",
                "priority": raw.get("priority") if raw.get("priority") in PRIORITIES else "medium",
                "body": _item_text(raw.get("body"), cites, known),
                "more": _item_text(raw.get("more"), cites, known),
                "citations": cites,
            }
            if not (point["heading"] and point["body"]):
                continue
            twin = next((p for p in kept if _same_point(p, point)), None)
            if twin is not None:     # the same advice twice: keep the first, keep its sources
                twin["citations"] += [c for c in cites if c not in twin["citations"]]
                continue
            kept.append(point)
            points.append(point)
        if points:
            out["sections"].append({"title": _text(section.get("title")), "points": points})
    return out


def structure_problems(review):
    """Deterministic checks on the shape: what the reader needs before anything else."""
    problems = []
    if not review["summary"]:
        problems.append("Write the executive summary.")
    if not review["sections"]:
        problems.append("Give 3 to 6 points, each with a heading and a paragraph.")
    return problems


def _cite(labels):
    return f" [{', '.join(labels)}]" if labels else ""


def render_text(review, units):
    """The plain-text review with inline [K#] citations (see module docstring)."""
    lines = ["Summary", review["summary"]]
    if review["based_on"]:
        lines += ["", "Based on", review["based_on"]]
    for section in review["sections"]:
        lines.append("")
        if len(section["points"]) > 1 and section["title"]:
            lines += [section["title"], ""]
        for i, p in enumerate(section["points"]):
            if i:
                lines.append("")
            lines.append(f"{p['heading']} ({p['priority']} priority; {BASIS_TEXT[p['basis']]})")
            lines.append(" ".join(part for part in (p["body"], p["more"]) if part)
                         + _cite(p["citations"]))
    cited = cited_in(review)
    if cited:
        titles = {u.get("label"): u.get("title") for u in units}
        lines += ["", "Relevant sources/principles used"]
        lines += [f"- [{label}] {titles.get(label) or label}" for label in cited]
    return "\n".join(lines).strip()


def cited_in(review):
    """Labels cited anywhere in the structured review, sorted K1, K2, ..."""
    seen = []
    for section in review.get("sections") or []:
        for point in section.get("points") or []:
            for label in point.get("citations") or []:
                if label not in seen:
                    seen.append(label)
    return sorted(seen, key=lambda label: int(label[1:]) if label[1:].isdigit() else 0)

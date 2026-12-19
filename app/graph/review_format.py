"""The structured review and its plain-text rendering.

The generator returns JSON (app/rag/prompts.py review_schema):

    summary              executive summary, 2-3 sentences
    based_on             what the review rests on (screenshot or assumed context)
    key_recommendations  [{text, citations}]                 1-3, best first
    sections             [{title, findings: [{title, basis, priority, detail,
                                              recommendation, citations}]}]

normalize_review() makes that safe to render: trims text, moves any inline "[K2]" the
model wrote into the item's citations, drops empty items and caps the counts.
render_text() turns it into the plain-text answer with inline [K#] citations. That text
is what the verifier judges, what the deterministic citation checks read, what the CLI
prints, and what /review returns as "answer" for clients that predate the structure.
"""

from __future__ import annotations

import re

MAX_KEY_RECOMMENDATIONS = 3
MAX_SECTIONS = 4
MAX_FINDINGS = 4

BASIS_TEXT = {"observed": "seen in the screenshot", "reported": "stated by the user",
              "assumed": "assumption to check"}
PRIORITIES = ("high", "medium", "low")

_INLINE = re.compile(r"\s*\[(K\d+(?:\s*,\s*K\d+)*)\]")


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


def normalize_review(review, labels):
    known = set(labels)
    out = {"summary": "", "based_on": "", "key_recommendations": [], "sections": []}
    if not isinstance(review, dict):
        return out
    out["summary"] = _item_text(review.get("summary"), [], known)
    out["based_on"] = _item_text(review.get("based_on"), [], known)
    for rec in (review.get("key_recommendations") or [])[:MAX_KEY_RECOMMENDATIONS]:
        if not isinstance(rec, dict):
            continue
        cites = _citations(rec.get("citations"), known)
        text = _item_text(rec.get("text"), cites, known)
        if text:
            out["key_recommendations"].append({"text": text, "citations": cites})
    for section in (review.get("sections") or [])[:MAX_SECTIONS]:
        if not isinstance(section, dict):
            continue
        findings = []
        for finding in (section.get("findings") or [])[:MAX_FINDINGS]:
            if not isinstance(finding, dict):
                continue
            cites = _citations(finding.get("citations"), known)
            item = {
                "title": _item_text(finding.get("title"), cites, known),
                "basis": finding.get("basis") if finding.get("basis") in BASIS_TEXT else "assumed",
                "priority": finding.get("priority") if finding.get("priority") in PRIORITIES else "medium",
                "detail": _item_text(finding.get("detail"), cites, known),
                "recommendation": _item_text(finding.get("recommendation"), cites, known),
                "citations": cites,
            }
            if item["title"] and (item["detail"] or item["recommendation"]):
                findings.append(item)
        title = _text(section.get("title"))
        if title and findings:
            out["sections"].append({"title": title, "findings": findings})
    return out


def structure_problems(review):
    """Deterministic checks on the shape: what the reader needs before anything else."""
    problems = []
    if not review["summary"]:
        problems.append("Write the executive summary.")
    if not review["key_recommendations"]:
        problems.append("Give 1 to 3 key recommendations.")
    if not review["sections"]:
        problems.append("Group the findings into 2 or 3 titled sections.")
    return problems


def _cite(labels):
    return f" [{', '.join(labels)}]" if labels else ""


def render_text(review, units):
    """The plain-text review with inline [K#] citations (see module docstring)."""
    lines = ["Summary", review["summary"]]
    if review["based_on"]:
        lines += ["", "Based on", review["based_on"]]
    if review["key_recommendations"]:
        lines += ["", "Key recommendations"]
        lines += [f"{i}. {rec['text']}{_cite(rec['citations'])}"
                  for i, rec in enumerate(review["key_recommendations"], 1)]
    for section in review["sections"]:
        lines += ["", section["title"]]
        for f in section["findings"]:
            body = " ".join(part for part in (
                f["detail"], f"Recommendation: {f['recommendation']}" if f["recommendation"] else "")
                if part)
            lines.append(f"- {f['title']} ({f['priority']} priority; {BASIS_TEXT[f['basis']]}): "
                         f"{body}{_cite(f['citations'])}")
    cited = cited_in(review)
    if cited:
        titles = {u.get("label"): u.get("title") for u in units}
        lines += ["", "Relevant sources/principles used"]
        lines += [f"- [{label}] {titles.get(label) or label}" for label in cited]
    return "\n".join(lines).strip()


def cited_in(review):
    """Labels cited anywhere in the structured review, sorted K1, K2, ..."""
    seen = []
    items = list(review.get("key_recommendations") or [])
    for section in review.get("sections") or []:
        items.extend(section.get("findings") or [])
    for item in items:
        for label in item.get("citations") or []:
            if label not in seen:
                seen.append(label)
    return sorted(seen, key=lambda label: int(label[1:]) if label[1:].isdigit() else 0)

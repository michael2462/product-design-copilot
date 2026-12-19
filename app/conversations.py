"""Conversation helpers: titles, follow-up context, research input, API shapes.

Follow-up context (build_history)
    The server rebuilds it from the database on every follow-up; nothing the browser
    sends is trusted as history. It holds:

        screen_description   what the first screenshot showed, in words (the image
                             itself is never stored, so this is all a follow-up has)
        earlier_review       the first completed review: summary, points and score
        recent_turns         the last MAX_HISTORY_TURNS questions with short answers

    Strings are truncated so a long conversation cannot grow the prompt without bound
    (about 3k tokens at most).
"""

from __future__ import annotations

import re

from app import config

_MAX_FIELD = 600
_MAX_POINT_BODY = 360


def _clip(text, limit=_MAX_FIELD):
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "\u2026"


def make_title(query, result):
    """The question, else the review's first sentence, else a generic title (no model call)."""
    source = (query or "").strip()
    if not source:
        summary = ((result or {}).get("review") or {}).get("summary") or ""
        source = re.split(r"(?<=[.!?])\s", summary.strip(), maxsplit=1)[0]
    source = re.sub(r"\s+", " ", source).strip() or "Screenshot review"
    limit = config.MAX_TITLE_CHARS
    return source if len(source) <= limit else source[: limit - 1].rstrip() + "\u2026"


def clean_title(value):
    if not isinstance(value, str):
        return None
    title = re.sub(r"\s+", " ", value).strip()
    return title[: config.MAX_TITLE_CHARS] if title else None


def _points(review):
    return [p for s in (review or {}).get("sections") or [] for p in s.get("points") or []]


def _short_answer(result):
    if result.get("status") == "needs_clarification":
        return "Asked: " + _clip(result.get("clarification_question"))
    if result.get("status") == "rejected":
        return "Declined as out of scope."
    review = result.get("review") or {}
    headings = "; ".join(p.get("heading", "") for p in _points(review))
    return _clip(f"{review.get('summary', '')} Points: {headings}")


def build_history(messages):
    """Context for a follow-up from the stored messages of one conversation."""
    screen, earlier, turns, question = "", None, [], None
    for message in messages:
        if message["role"] == "user":
            question = message
            continue
        result = message.get("result") or {}
        if message.get("screen_description") and not screen:
            screen = _clip(message["screen_description"])
        if earlier is None and result.get("status") == "completed" and result.get("review"):
            review = result["review"]
            earlier = {"summary": _clip(review.get("summary")),
                       "points": [{"heading": _clip(p.get("heading"), 160),
                                   "basis": p.get("basis"), "priority": p.get("priority"),
                                   "body": _clip(p.get("body"), _MAX_POINT_BODY)}
                                  for p in _points(review)]}
            score = result.get("score") or {}
            if score.get("dimensions"):
                earlier["ux_score"] = {
                    "overall": score.get("overall"),
                    "dimensions": {d["id"]: d["score"] if d["status"] == "assessed" else "not assessed"
                                   for d in score["dimensions"]}}
        turns.append({"question": _clip((question or {}).get("content") or "(screenshot only)", 400),
                      "answer": _short_answer(result)})
        question = None
    history = {"recent_turns": turns[-config.MAX_HISTORY_TURNS:]}
    if screen:
        history["screen_description"] = screen
    if earlier:
        history["earlier_review"] = earlier
    return history


def category_of(result):
    """The knowledge-base category the answer rests on (first cited unit), for analytics."""
    sources = (result or {}).get("sources") or []
    for source in [s for s in sources if s.get("cited")] + sources:
        category = source.get("category")
        if isinstance(category, list):
            category = category[0] if category else None
        if isinstance(category, str) and category.strip():
            return category.strip()
    return ((result or {}).get("metadata") or {}).get("detected_category")


_URL = re.compile(r"https?://[^\s,;)\]}>\"']+")


def research_input(result, question):
    """The /visual-research payload for a completed review, derived as the browser does
    for guests (app/static/app.js deriveResearchInput): the question (or the summary),
    the title of the top cited unit, and the URLs the units cite. None when any part is
    missing."""
    if (result or {}).get("status") != "completed":
        return None
    sources = result.get("sources") or []
    ordered = [s for s in sources if s.get("cited")] + [s for s in sources if not s.get("cited")]
    urls = []
    for source in ordered:
        for field in ("source_url", "source"):
            value = source.get(field)
            for item in value if isinstance(value, list) else [value]:
                for url in _URL.findall(item if isinstance(item, str) else ""):
                    url = url.rstrip(".,:;")
                    if url not in urls:
                        urls.append(url)
    principle = next((s.get("title") for s in ordered if isinstance(s.get("title"), str)
                      and s.get("title").strip()), "")
    issue = (question or "").strip() or ((result.get("review") or {}).get("summary") or "").strip()
    if not (issue and principle and urls):
        return None
    return {"issue": issue[: config.MAX_QUERY_CHARS], "principle": principle.strip(),
            "source_urls": urls[: config.MAX_SOURCE_URLS]}


def message_json(message):
    """A stored message as the browser receives it."""
    if message["role"] == "user":
        return {"id": message["id"], "role": "user", "content": message["content"],
                "had_screenshot": message["had_screenshot"], "created_at": message["created_at"]}
    return {"id": message["id"], "role": "assistant", "kind": message["kind"],
            "result": message.get("result"), "research": message.get("research"),
            "screen_description": message.get("screen_description") or "",
            "created_at": message["created_at"]}

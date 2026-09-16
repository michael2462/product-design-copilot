"""Metadata-aware retrieval helpers: keyword hints, Qdrant filters, soft ranking.

Why this file exists
    Pure semantic search sometimes returns a generally-similar unit when a clearly
    better-targeted one exists (an accessibility question that retrieves generic
    form advice, say). These helpers nudge retrieval toward the right category and
    platform without ever hiding the best semantic match.

What it is NOT
    Not AI. No model calls, no embeddings - just regular expressions, a Qdrant
    filter object and a small arithmetic bonus on the similarity score. Cheap,
    deterministic and easy to explain.

Used by
    retrieve_units() in scripts/test_retrieval.py, which is called by the
    retrieve_knowledge node of the LangGraph workflow.

Three functions, in the order they run:
    detect_metadata(query)                  -> hints from keywords
    metadata_filter(context, models)        -> a Qdrant filter for those hints
    merge_candidates(broad, filtered, ...)  -> combine filtered + unfiltered results

Conservative by design: an ambiguous question yields no category at all, and the
strongest unfiltered hit is always kept in the final set.
"""

import re

CATEGORIES = {
    "accessibility": "06-accessibility",
    "dashboards-data-visualization": "11-dashboards-data-visualization",
    "human-ai-interaction": "09-human-ai-interaction",
}
STRONG_EVIDENCE = ["official-standard", "research-backed", "official-guideline",
                   "established-ux-guideline"]


def detect_metadata(query):
    """Guess platform and category from keywords alone.

    Input:  query (str) - the user question. An empty string is valid and is used
            by initial_state() to seed the fields before analysis runs.
    Output: {"detected_platform", "detected_category", "preferred_evidence_levels"}

    "mobile" is detected from words like ios/android, then cancelled by "desktop"
    or "non-mobile". A category is only returned when exactly one category pattern
    matches: ambiguous or multi-domain questions stay broad on purpose.
    """
    text = query.lower()
    platform = "mobile" if re.search(r"\b(mobile|ios|android|smartphone)\b", text) else None
    if re.search(r"\b(?:not|non)[ -]mobile\b|\bdesktop\b", text):
        platform = None
    patterns = {
        "accessibility": r"\b(accessib\w*|keyboard|screen reader|wcag)\b",
        "dashboards-data-visualization": r"\b(dashboard\w*|charts?|data visuali[sz]ation)\b",
        "human-ai-interaction": r"\b(ai|artificial intelligence|copilot|chatbot)\b",
    }
    matches = [category for category, pattern in patterns.items() if re.search(pattern, text)]
    # Ambiguous/multi-domain questions stay broad; do not guess a category.
    category = matches[0] if len(matches) == 1 else None
    return {"detected_platform": platform, "detected_category": category,
            "preferred_evidence_levels": list(STRONG_EVIDENCE)}


def metadata_filter(context, models):
    """Translate the detected hints into a Qdrant filter.

    Input:  context - anything dict-like carrying the detected_* keys (the graph
            state is passed directly); models - the qdrant_client models module,
            injected so this file never imports the SDK itself.
    Output: (filter_or_None, description_dict). The description is what the API
            reports as metadata.filters_applied, so the UI can show what happened.
    """
    conditions, description = [], {}
    category = CATEGORIES.get(context.get("detected_category"))
    if category:
        conditions.append(models.FieldCondition(key="category", match=models.MatchValue(value=category)))
        description["category"] = category
    if context.get("detected_platform") == "mobile":
        conditions.append(models.FieldCondition(key="applies_to", match=models.MatchText(text="mobile")))
        description["applies_to"] = {"text": "mobile"}
    return (models.Filter(must=conditions) if conditions else None), description


def merge_candidates(broad, filtered, context, top_k):
    """Blend the filtered and unfiltered result sets into one ranked top_k.

    Input:  broad - results of the plain semantic search; filtered - results of the
            metadata-filtered search; context - the detected hints; top_k - how
            many units to return (5).
    Output: (selected_points, useful_filtered_count). The count drives the
            "fallback used" flag: fewer useful filtered hits than top_k means the
            broader semantic results had to fill in.

    Only filtered candidates within 0.06 of the last broad score are considered,
    so a metadata match cannot promote an irrelevant unit. Bonuses are small
    (category 0.04, mobile 0.025, strong evidence 0.005) and are added to the
    similarity score rather than replacing it. Metadata only nudges near-relevant
    results; preserve the best semantic hit.
    """
    if not broad:
        return filtered[:top_k], len(filtered)
    floor = broad[min(top_k, len(broad)) - 1].score - 0.06
    useful = [p for p in filtered if p.score >= floor and (p.payload or {}).get("text")]
    pool = {str(p.id): p for p in [*broad, *useful]}
    category = CATEGORIES.get(context.get("detected_category"))

    def rank(point):
        payload = point.payload or {}
        bonus = 0.04 if category and payload.get("category") == category else 0
        applies = str(payload.get("applies_to", "")).lower()
        if context.get("detected_platform") == "mobile" and re.search(r"\bmobile\b", applies):
            bonus += 0.025
        # All four strong evidence types are retained equally. Even weaker
        # evidence can win on relevance; there is no evidence exclusion filter.
        if payload.get("evidence_level") in context.get("preferred_evidence_levels", []):
            bonus += 0.005
        return point.score + bonus

    ordered = sorted(pool.values(), key=rank, reverse=True)
    selected = ordered[:top_k]
    if broad[0].id not in {p.id for p in selected}:
        selected[-1] = broad[0]
        selected.sort(key=rank, reverse=True)
    return selected, len(useful)

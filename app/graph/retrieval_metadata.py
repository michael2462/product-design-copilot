"""Conservative metadata hints and soft ranking; no extra model calls."""

import re

CATEGORIES = {
    "accessibility": "06-accessibility",
    "dashboards-data-visualization": "11-dashboards-data-visualization",
    "human-ai-interaction": "09-human-ai-interaction",
}
STRONG_EVIDENCE = ["official-standard", "research-backed", "official-guideline",
                   "established-ux-guideline"]


def detect_metadata(query):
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
    """Metadata only nudges near-relevant results; preserve the best semantic hit."""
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

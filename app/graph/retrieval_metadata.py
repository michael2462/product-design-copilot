"""Keyword metadata hints (platform and category) reported in the /review metadata.

History and evidence
    This module used to also build a Qdrant metadata filter and blend filtered and
    unfiltered results with hand-tuned score bonuses (+0.04 category, +0.025 mobile,
    +0.005 evidence, a 0.06 score floor). On the 66-query retrieval benchmark
    (eval/datasets/retrieval.jsonl) that layer changed one query out of 66 compared
    with plain semantic search, and nothing at all once the triage step's retrieval
    query was fused in (docs/ENGINEERING_REPORT.md, section 4). It cost a second
    Qdrant query per review, so it was removed. Only 4 of the 82 units mention
    "mobile" in applies_to, which is why a mobile filter could not help much.

    The hints are still computed (no model call, microseconds) because the API
    exposes them as metadata.detected_platform / metadata.detected_category.

Conservative by design: an ambiguous question yields no category at all.
"""

import re

CATEGORIES = {
    "accessibility": "06-accessibility",
    "dashboards-data-visualization": "11-dashboards-data-visualization",
    "human-ai-interaction": "09-human-ai-interaction",
}
STRONG_EVIDENCE = ["official-standard", "research-backed", "official-guideline",
                   "established-ux-guideline"]

_PATTERNS = {
    "accessibility": r"\b(accessib\w*|keyboard|screen reader|wcag)\b",
    "dashboards-data-visualization": r"\b(dashboard\w*|charts?|data visuali[sz]ation)\b",
    "human-ai-interaction": r"\b(ai|artificial intelligence|copilot|chatbot)\b",
}


def detect_metadata(query):
    """Guess platform and category from keywords alone.

    Output: {"detected_platform", "detected_category", "preferred_evidence_levels"}.
    "mobile" comes from words like ios/android and is cancelled by "desktop" or
    "non-mobile". A category is returned only when exactly one category matches.
    """
    text = query.lower()
    platform = "mobile" if re.search(r"\b(mobile|ios|android|smartphone)\b", text) else None
    if re.search(r"\b(?:not|non)[ -]mobile\b|\bdesktop\b", text):
        platform = None
    matches = [category for category, pattern in _PATTERNS.items() if re.search(pattern, text)]
    category = matches[0] if len(matches) == 1 else None
    return {"detected_platform": platform, "detected_category": category,
            "preferred_evidence_levels": list(STRONG_EVIDENCE)}

"""UX Score: a five-star heuristic assessment of a screenshot (docs/UX_SCORE.md).

The model fills in the rubric below as part of the review it already writes (no
extra call). Everything that decides the number a user sees is done here, in code:

    * each dimension is either "assessed" (1-3 visible factors and a confidence) or
      "not_assessed" (with a reason): a login dialog has no navigation to judge, and
      nothing about keyboard or screen-reader use can be seen in a picture
    * the model never picks the number. It classifies each visible problem by its
      effect on users (SEVERITY: minor, friction, errors, blocking); the dimension's
      score is the anchor of its worst problem, or 5 when it found none. Classifying
      one concrete problem is far more repeatable than a holistic 1-5 rating, and the
      user sees exactly which problem set the score
    * a problem the model itself words as uncertain ("may be", "could be") counts as
      minor at most: speculation cannot pull a score down
    * an assessed dimension without visible evidence is downgraded to not assessed
    * navigation is assessed only when the model lists a visible navigation element
      (menu, tabs, breadcrumb, back control, step indicator...): a classification it
      makes reliably, unlike holding back a score it was asked for
    * the overall score is the mean of the assessed dimensions, rounded to the nearest
      half star, and only when at least MIN_ASSESSED dimensions could be assessed
    * consistency_problems() compares the scores with the review's own points; a
      conflict goes back to the generator as revision feedback, like a bad citation
    * the API withholds the score when the review could not be fully verified

The rubric is versioned (RUBRIC_VERSION, stored with every score) so stored scores
stay interpretable if the rubric changes. Each dimension names the knowledge-base
units it was written from; the same text is published at /ux-score.
"""

from __future__ import annotations

import math
import re

RUBRIC_VERSION = 1
MIN_ASSESSED = 3

DIMENSIONS = [
    {"id": "clarity", "label": "Clarity and content",
     "looks_at": "labels, button and link wording, headings, instructions and terminology: "
                 "can a first-time user tell what the screen is for and what each action does",
     "kb": ["02-01", "01-02", "05-01", "08-02"]},
    {"id": "hierarchy", "label": "Visual hierarchy and layout",
     "looks_at": "whether the primary action and the most important content stand out, "
                 "grouping and spacing of related items, alignment, density and clutter",
     "kb": ["02-02", "03-06", "08-01", "08-04", "01-08"]},
    {"id": "accessibility", "label": "Accessibility (visible aspects)",
     "looks_at": "text contrast, text size, target size and spacing, meaning carried by "
                 "colour alone, visible labels on inputs. Keyboard, focus order and "
                 "screen-reader support cannot be seen in a screenshot and are never scored",
     "kb": ["06-03", "06-02", "06-05", "07-02", "06-07"]},
    {"id": "navigation", "label": "Navigation and wayfinding",
     "looks_at": "whether users can tell where they are, where they can go and how to go "
                 "back: navigation bars, tabs, breadcrumbs, current-location cues",
     "kb": ["02-04", "02-03", "02-05", "02-06", "07-03"]},
    {"id": "interaction", "label": "Interaction design",
     "looks_at": "affordances and signifiers (what looks clickable is clickable), visible "
                 "states and feedback, error prevention and error messages, ways to undo "
                 "or cancel",
     "kb": ["03-07", "01-01", "01-05", "05-03", "01-03"]},
]
DIMENSION_IDS = [d["id"] for d in DIMENSIONS]
LABELS = {d["id"]: d["label"] for d in DIMENSIONS}

ANCHORS = {
    5: "No visible issues; follows established conventions.",
    4: "Minor polish issues only; nothing that slows users down.",
    3: "Noticeable friction that slows down or confuses some users.",
    2: "Problems likely to cause errors, mistakes or abandonment.",
    1: "Blocks a key task or excludes some users.",
}

# The model classifies every negative factor; the worst one sets the dimension's score
# (the anchor with the same wording above). Examples come from the knowledge-base units
# each dimension cites and keep the classification the same from run to run.
SEVERITY_SCORE = {"minor": 4, "friction": 3, "errors": 2, "blocking": 1}
SEVERITY_LABEL = {"minor": "minor", "friction": "slows users down",
                  "errors": "likely to cause errors", "blocking": "blocks or excludes users"}
SEVERITY_EXAMPLES = {
    "blocking": "text, labels or controls in very light grey on white or on light grey, far "
                "below readable contrast; a key action missing or impossible to find; "
                "information that matters for the task shown by colour alone",
    "errors": "labels shown only as placeholder text; a primary button that looks disabled "
              "or no more prominent than the alternatives; an error that does not say what is "
              "wrong or which field it belongs to; the choices of a risky or irreversible "
              "confirmation styled identically or labelled only \"Yes\" / \"No\"; a "
              "confirmation that does not say what will happen",
    "friction": "many fields or options shown at once; no marking of required or optional "
                "fields; a vague button or heading (\"OK\", \"Submit\", \"Are you sure?\") "
                "where the surrounding text explains it; several elements of equal weight "
                "competing; small or tightly spaced text or targets; no clear current location",
    "minor": "slightly uneven spacing or alignment; one vague secondary label; a weakly "
             "marked current item; small inconsistencies that do not slow anyone down",
}

# Hedged wording marks a possibility, not a visible problem (see normalize_assessment).
HEDGED = re.compile(r"\b(may|might|could|possibly|perhaps|potentially|appears? to|seems? to)\b",
                    re.IGNORECASE)

NAVIGATION_ELEMENTS = ["menu", "tab_bar", "sidebar", "breadcrumb", "back_button",
                       "step_indicator", "pagination"]
NO_NAVIGATION_NOTE = ("No navigation system (menu, tabs, breadcrumb, back control or step "
                      "indicator) is visible in this screenshot.")

BANDS = [(4.5, "Strong"), (3.5, "Good"), (2.5, "Needs work"), (0, "Significant problems")]

CONFIDENCE = ("high", "medium", "low")

DISCLAIMER = ("AI heuristic estimate based on one screenshot, not a validated usability "
              "metric. Use it to compare versions of a screen and to prioritise, not as a "
              "measurement of real user performance.")


def rubric_prompt():
    """The rubric as model instructions. Static text, so it is prompt-cacheable."""
    dims = "\n".join(f"- {d['id']} ({d['label']}): {d['looks_at']}." for d in DIMENSIONS)
    severities = "\n".join(f'- "{sev}" = score {SEVERITY_SCORE[sev]}: '
                           f'{ANCHORS[SEVERITY_SCORE[sev]]} Examples: {SEVERITY_EXAMPLES[sev]}.'
                           for sev in ("blocking", "errors", "friction", "minor"))
    return f"""

UX Score (assessment field). Assess the screenshot on five dimensions with this fixed rubric. You do not give scores: you list what is visible and classify each problem; the app derives the score from the worst problem. Consistency matters more than precision: the same screen must get the same classification every time, so apply the definitions literally.
{dims}

Severity of a problem (its effect on a first-time user), from worst to mildest:
{severities}
A dimension with no problem at all scores 5.

How to classify (the same rule every time):
- For each dimension, look for problems first, deliberately: check the examples above against the screenshot. Always list the most severe problem you find in the dimension; strengths never cancel a problem.
- Choose the severity by what the problem does to users, using the examples: when a problem matches an example, use that example's severity. When you hesitate between two severities, ask whether the problem is likely to cause a mistake or abandonment ("errors") or only slows people down ("friction").
- One problem can matter in more than one dimension. Identical "Yes" / "No" buttons on a risky action are a hierarchy problem (nothing marks the safe or main choice) and an interaction problem (easy to pick the wrong one); placeholder-only labels are a clarity and an accessibility problem. A screen with few elements does not earn a 5 for being simple.
- navigation_elements (fill it first): the navigation elements visible in the screenshot, from this list only: {", ".join(NAVIGATION_ELEMENTS)}. A heading, a logo or a single link ("Already have an account? Sign in") is not navigation. Leave the list empty when none is visible; navigation is then not assessed.
- Code-level properties (programmatic label association, ARIA, focus order, screen-reader output) are not visible in a screenshot: never list them as factors.
- List only definite problems you can point to. Do not list possibilities ("may be overlooked", "could be clearer", "might be insufficient"): if you are not sure something is a problem, it is not a factor. A possibility worded that way counts as "minor" whatever severity you give it.
- Contrast judged from a screenshot is approximate: only text that is visibly pale or faint is a contrast problem; dark grey, dark red or saturated blue text on white is readable. Use "medium" confidence for a contrast problem unless it is obviously extreme.
- Something visibly absent from the screen (no required-field markers, no labels, no error detail) is a visible fact: describe it as a factor, and give the matching point the basis "observed".

For each dimension, in order:
- factors: 1 to 3 concrete observations visible in the screenshot, each naming the element and where it is. A problem is "negative" with its severity; a strength is "positive" with severity "none". If there are problems, the most severe one must be among the factors. Never describe anything that is not visible; never guess behaviour, data or users.
- status: "assessed" when the screenshot shows enough to judge the dimension; otherwise "not_assessed" (for example a cropped component). When unsure whether there is enough evidence, choose "not_assessed".
- confidence: "high" when the evidence is clear and typical; "medium" when it is partly visible or depends on context you cannot see; "low" when the image is small, cropped or blurry. "none" when not assessed.
- note: one sentence: the main reason for the rating, or why the dimension could not be assessed.
Severities must agree with your points: a problem you give a high-priority point is at least "friction" in its dimension, and the most severe problems should be the ones your points address first. Tag every point with the dimension it is about (dimension field; "other" when none fits)."""


def assessment_schema():
    dimension = {
        "type": "object", "additionalProperties": False,
        "required": ["factors", "status", "confidence", "note"],
        "properties": {
            "factors": {"type": "array", "maxItems": 3, "items": {
                "type": "object", "additionalProperties": False,
                "required": ["effect", "severity", "text"],
                "properties": {"effect": {"type": "string", "enum": ["negative", "positive"]},
                               "severity": {"type": "string",
                                            "enum": [*SEVERITY_SCORE, "none"]},
                               "text": {"type": "string"}}}},
            "status": {"type": "string", "enum": ["assessed", "not_assessed"]},
            "confidence": {"type": "string", "enum": ["high", "medium", "low", "none"]},
            "note": {"type": "string"},
        },
    }
    properties = {"navigation_elements": {"type": "array", "items": {
        "type": "string", "enum": NAVIGATION_ELEMENTS}}}
    properties.update({dim: dimension for dim in DIMENSION_IDS})
    return {"type": "object", "additionalProperties": False, "required": list(properties),
            "properties": properties}


def _text(value):
    return re.sub(r"\s+", " ", value).strip() if isinstance(value, str) else ""


def band(overall):
    if overall is None:
        return None
    return next(name for floor, name in BANDS if overall >= floor)


def overall_score(dimensions):
    """Mean of the assessed dimensions, rounded to the nearest half star (half up)."""
    scores = [d["score"] for d in dimensions if d["status"] == "assessed"]
    if len(scores) < MIN_ASSESSED:
        return None
    return math.floor(sum(scores) / len(scores) * 2 + 0.5) / 2


def normalize_assessment(raw):
    """The model's assessment -> the stored/served score (see module docstring)."""
    dims = []
    raw = raw if isinstance(raw, dict) else {}
    # An explicit empty list means the model saw no navigation system (see module doc).
    no_navigation = raw.get("navigation_elements") == []
    for dim_id in DIMENSION_IDS:
        item = raw.get(dim_id) if isinstance(raw.get(dim_id), dict) else {}
        factors = []
        for factor in item.get("factors") or []:
            if isinstance(factor, dict) and _text(factor.get("text")) and \
                    factor.get("effect") in ("negative", "positive"):
                negative = factor["effect"] == "negative"
                # A problem without a valid severity counts as the mildest one.
                severity = (factor.get("severity") if factor.get("severity") in SEVERITY_SCORE
                            else "minor") if negative else None
                if severity and HEDGED.search(factor["text"]):
                    severity = "minor"
                factors.append({"effect": factor["effect"], "severity": severity,
                                "text": _text(factor["text"])})
        factors = factors[:3]
        score = min((SEVERITY_SCORE[f["severity"]] for f in factors if f["severity"]), default=5)
        note = _text(item.get("note"))
        assessed = item.get("status") == "assessed" and bool(factors)
        if item.get("status") == "assessed" and not assessed:
            note = "Not enough visible evidence was given to score this."
        if dim_id == "navigation" and no_navigation:
            assessed, note = False, NO_NAVIGATION_NOTE
        dims.append({
            "id": dim_id, "label": LABELS[dim_id],
            "status": "assessed" if assessed else "not_assessed",
            "score": score if assessed else None,
            "confidence": (item.get("confidence") if item.get("confidence") in CONFIDENCE
                           else "low") if assessed else None,
            "factors": factors if assessed else [],
            "note": note,
        })
    overall = overall_score(dims)
    assessed = sum(d["status"] == "assessed" for d in dims)
    return {
        "rubric_version": RUBRIC_VERSION, "overall": overall, "band": band(overall),
        "assessed": assessed, "dimensions": dims,
        "withheld_reason": None if overall is not None else
        f"Only {assessed} of 5 dimensions could be judged from this screenshot, "
        f"so there is no overall score (it needs at least {MIN_ASSESSED}).",
    }


def withheld(reason):
    return {"rubric_version": RUBRIC_VERSION, "overall": None, "band": None, "assessed": 0,
            "dimensions": [], "withheld_reason": reason}


def consistency_problems(score, review):
    """Deterministic checks between the scores and the review's points (feedback text)."""
    if not score or not score.get("dimensions"):
        return []
    problems = []
    points = [p for s in review.get("sections") or [] for p in s.get("points") or []]
    for dim in score["dimensions"]:
        if dim["status"] != "assessed":
            continue
        label, value = dim["label"], dim["score"]
        mine = [p for p in points if p.get("dimension") == dim["id"] and p.get("basis") == "observed"]
        if value >= 4 and any(p.get("priority") == "high" for p in mine):
            problems.append(f"{label} has no problem rated worse than minor, but the review "
                            "lists a high-priority visible problem in it: add that problem as a "
                            "factor with its severity, or lower the point's priority.")
        # The reverse (a 1-2 needs its own high/medium point) is deliberately not checked:
        # a point carries one dimension tag while one problem often lowers two dimensions
        # (placeholder-only labels: clarity and accessibility), so the check failed sound
        # reviews and hid their score (eval/results/score_consistency.json, Dec 2026).
    return problems


def render_text(score):
    """Plain-text form, appended to the answer text that the verifier reads."""
    if not score or not score.get("dimensions"):
        return ""
    head = (f"UX Score (AI heuristic estimate): {score['overall']:g} / 5"
            if score["overall"] is not None else "UX Score (AI heuristic estimate): not enough evidence for an overall score")
    lines = [head]
    for dim in score["dimensions"]:
        if dim["status"] == "assessed":
            factors = "; ".join(f"+ {f['text']}" if f["effect"] == "positive" else
                                f"- ({SEVERITY_LABEL[f['severity']]}) {f['text']}"
                                for f in dim["factors"])
            lines.append(f"- {dim['label']}: {dim['score']}/5 ({dim['confidence']} confidence). {factors}")
        else:
            lines.append(f"- {dim['label']}: not assessed. {dim['note']}")
    return "\n".join(lines)

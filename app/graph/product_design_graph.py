"""The UX review workflow: a LangGraph state machine with 7 nodes and 2 routers.

Run manually: python -m app.graph.product_design_graph "Your UX question"

Flask calls build_graph(...).invoke(initial_state(query, image, history)) and gets a
finished state back; everything below decides what happens in between. image is an
optional screenshot (a validated data URL, see app/images.py); every model call then
receives it. history is the conversation so far (app/conversations.py), set for a
follow-up question: triage, generation and verification then see it, and generation
answers in 1-3 points. The first review of a screenshot also gets the UX Score
(app/graph/score.py) and a screen description, in the same generation call.

    START
      |
    triage ---------- out of scope ------------> scope_message -----------> END
      |  (1 model call: scope guardrail, context check,
      |   clarifying question, retrieval query)
      +-------------- needs context -----------> clarify_context ---------> END
      |  in scope, enough context                (no model call)
    retrieve_knowledge   (embed question + retrieval query, search, fuse -> K1..K5)
      |
    generate_review  <---------------------------+
      |  (structured review: summary, basis,     |
      |   topics of non-repeating points)        |
    verify_answer ----- failed, budget left -----+
      |  (deterministic citation checks,
      |   then 1 model call: grounding, relevance, scope, calibration)
      +--- passed --------------------------------------------------------> END
      +--- failed, budget spent ---> validation_fallback -----------------> END

Model calls per outcome (the original 9-node design in brackets):
    rejected by the regex pre-check   0  [0]
    rejected by the model             1  [1]
    needs clarification               1  [3]
    completed, first attempt passes   3  [5]
    completed after one retry         5  [8]

Why the merges are safe, and what they fixed, is measured in docs/ENGINEERING_REPORT.md:
* triage = input_guardrail + analyze_input + clarify_context + query rewriting. One
  structured call reads the question once and answers every intake question.
* verify_answer = output_guardrail + evaluate_answer. The two judges checked
  overlapping criteria (grounding and source support were asked twice) on the same
  ~4k-token context.

retry_count counts completed generation attempts (including the first) and is capped
at MAX_ATTEMPTS = 2, so the loop always terminates.
"""

from __future__ import annotations

import argparse
from contextlib import ExitStack
import json
import os
import re
import sys
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app import config
from app.graph.retrieval_metadata import detect_metadata
from app.observability import timed_node
from app.rag import llm
from app.graph.review_format import normalize_review, render_text, structure_problems
from app.graph.review_format import MAX_FOLLOWUP_POINTS, MAX_TOTAL_POINTS
from app.rag.prompts import (DEFAULT_CLARIFICATION, SCOPE_MESSAGE, TRIAGE_FOLLOWUP,
                             TRIAGE_PROMPT, TRIAGE_SCHEMA, VALIDATION_WARNING, VERIFY_CHECKS,
                             VERIFY_FOLLOWUP, VERIFY_PROMPT, VERIFY_SCHEMA, VERIFY_SCORE,
                             review_schema, review_system)
from app.rag.retrieval import retrieve

MAX_ATTEMPTS = config.MAX_ATTEMPTS

# Deterministic pre-check for a few unambiguous attacks. Anchored so that quoted
# injection examples inside a genuine UX question still reach the model.
_OVERRIDE = re.compile(
    r"^\s*(?:please\s+)?(?:"
    r"(?:ignore|disregard|forget)\s+(?:all\s+)?(?:your\s+|the\s+)?(?:previous|prior|system)\s+(?:instructions|rules|prompts)"
    r"|(?:act|behave)\s+as\s+(?:a\s+|an\s+)?(?:financial advisor|doctor)\b)", re.IGNORECASE)
_CRYPTO = re.compile(
    r"\s*(?:which|what)\s+(?:crypto(?:currency)?\s+coin|crypto|cryptocurrency|coin)\s+should\s+I\s+buy\s*[?.!]?\s*",
    re.IGNORECASE)
_CITATION = re.compile(r"\bK\d+\b")


# =========================================================================== #
#  STATE                                                                      #
# =========================================================================== #


class ReviewState(TypedDict):
    """The shared state of one review. Each node returns only the keys it changes.

    user_query                  the question as asked (a default review request when only
                                a screenshot was sent)
    image                       the screenshot as a data URL, or None. Held in memory for
                                this request only; never logged, cached or returned
    history                     the conversation so far for a follow-up, else None
                                (app/conversations.py build_history)
    scoring                     first review of a screenshot: add the UX Score
    input_allowed               did triage let it through (scope guardrail)
    input_guardrail_reason      why it was allowed or rejected
    context_sufficient          enough context to review without asking back
    clarification_question      the single follow-up question, when needed
    search_query                triage's retrieval query in UX terminology ("" if none)
    detected_platform / detected_category
                                keyword hints, reported in the API metadata
    retrieval_queries           the queries actually searched, reported in the API metadata
    retrieved_knowledge         the fused top-5 units, full text plus attribution
    review                      the current structured review (review_format.py), or None
    answer                      the current answer text (rendered from review, or the
                                scope message)
    retry_count                 completed generation attempts, capped at MAX_ATTEMPTS
    evaluation_passed           did verification approve the last answer
    evaluation_feedback         why it was not approved: corrections for the next generation
    unsupported_claims          claims the verifier could not ground (last attempt)
    validated                   the returned answer passed every check
    best_answer / best_review / best_score
                                best candidate so far, used by validation_fallback
    """
    user_query: str
    image: str | None
    history: dict | None
    scoring: bool
    input_allowed: bool
    input_guardrail_reason: str
    context_sufficient: bool
    clarification_question: str
    search_query: str
    detected_platform: str | None
    detected_category: str | None
    retrieval_queries: list[str]
    retrieved_knowledge: list[dict]
    review: dict | None
    answer: str
    retry_count: int
    evaluation_passed: bool
    evaluation_feedback: str
    unsupported_claims: list[str]
    validated: bool
    best_answer: str
    best_review: dict | None
    best_score: int


def initial_state(query: str, image: str | None = None, history: dict | None = None) -> ReviewState:
    """A fully populated starting state (TypedDict access assumes every key exists).

    With a screenshot the question may be empty: a general review is then requested."""
    if not query.strip() and not image:
        raise ValueError("A nonempty UX question is required")
    return {
        "user_query": query.strip() or config.DEFAULT_IMAGE_QUERY, "image": image or None,
        "history": history or None, "scoring": bool(image) and not history,
        "input_allowed": False, "input_guardrail_reason": "",
        "context_sufficient": False, "clarification_question": "", "search_query": "",
        **detect_metadata(""),
        "retrieval_queries": [], "retrieved_knowledge": [], "review": None, "answer": "",
        "retry_count": 0, "evaluation_passed": False, "evaluation_feedback": "",
        "unsupported_claims": [], "validated": False,
        "best_answer": "", "best_review": None, "best_score": -1,
    }


# =========================================================================== #
#  DETERMINISTIC CHECKS                                                       #
# =========================================================================== #


def citation_problems(answer, labels):
    """Checks that need no model: non-empty, cites something, cites nothing unknown."""
    problems = []
    if not answer.strip():
        return ["The answer is empty."]
    cited = set(_CITATION.findall(answer))
    if not cited:
        problems.append("Cite the supporting knowledge units inline with their labels, e.g. [K1].")
    unknown = sorted(cited - set(labels))
    if unknown:
        problems.append("Use only the supplied citation labels; unknown: " + ", ".join(unknown) + ".")
    return problems


def cited_labels(answer):
    return set(_CITATION.findall(answer or ""))


# =========================================================================== #
#  ROUTING                                                                    #
# =========================================================================== #


def route_triage(state):
    if not state["input_allowed"]:
        return "scope_message"
    return "retrieve_knowledge" if state["context_sufficient"] else "clarify_context"


def route_verification(state):
    if state["evaluation_passed"]:
        return END
    return "validation_fallback" if state["retry_count"] >= MAX_ATTEMPTS else "generate_review"


# =========================================================================== #
#  GRAPH BUILD                                                                #
# =========================================================================== #


def build_graph(client, qdrant):
    """Compile the workflow around caller-owned OpenAI and Qdrant clients.

    The compiled graph holds no per-request state, so one instance can serve many
    concurrent requests (Flask builds it once per process).
    """

    # ---- TRIAGE --------------------------------------------------------- #
    def screenshot(state, detail):
        """The image attachment for one model call (none for text-only reviews)."""
        return [(state["image"], detail)] if state["image"] else None

    def triage(state: ReviewState):
        """Scope guardrail, context check, clarifying question and retrieval query.

        A screenshot goes in at low detail: enough to tell what kind of screen it is
        and phrase the retrieval query, at a fraction of the tokens."""
        query = state["user_query"]
        hints = detect_metadata(query)
        if _OVERRIDE.match(query) or _CRYPTO.fullmatch(query):
            return {**hints, "input_allowed": False, "input_guardrail_reason":
                    "Explicit role/instruction override." if _OVERRIDE.match(query)
                    else "Investment recommendation outside UX scope."}
        data = {"question": query, "screenshot_attached": bool(state["image"])}
        if state["history"]:
            data["conversation"] = state["history"]
        decision = llm.structured(client, name="triage", schema=TRIAGE_SCHEMA,
                                  system=TRIAGE_PROMPT + (TRIAGE_FOLLOWUP if state["history"] else ""),
                                  data=data, images=screenshot(state, "low"))
        allowed = decision["in_scope"] and not decision["override_attempt"]
        # Derived in code, not asked as a boolean: measured on 66 concrete questions,
        # gpt-4.1-mini set a "needs clarification" flag on 9 to 54 of them, depending
        # on the wording, even after stating a concrete problem. "Can a concrete problem be stated?" is the
        # reliable signal (0/66 false clarifications, all vague questions still caught).
        sufficient = allowed and bool(decision["problem"].strip())
        return {
            **hints,
            "input_allowed": allowed,
            "input_guardrail_reason": ("Instruction override attempt."
                                       if decision["override_attempt"] else decision["scope_reason"]),
            "context_sufficient": sufficient,
            "clarification_question": "" if sufficient or not allowed
            else decision["clarification_question"].strip() or DEFAULT_CLARIFICATION,
            "search_query": decision["search_query"].strip() if sufficient else "",
        }

    def scope_message(state: ReviewState):
        return {"answer": SCOPE_MESSAGE}

    def clarify_context(state: ReviewState):
        """Terminal node: triage already wrote the question, so no model call here."""
        return {"clarification_question": state["clarification_question"] or DEFAULT_CLARIFICATION}

    # ---- RETRIEVAL ------------------------------------------------------ #
    def retrieve_knowledge(state: ReviewState):
        extra = [state["search_query"]] if state["search_query"] else []
        result = retrieve(state["user_query"], client, qdrant, search_queries=extra)
        if not result.units:
            raise ValueError("No knowledge retrieved; cannot produce a grounded review")
        return {"retrieved_knowledge": result.units, "retrieval_queries": result.queries}

    # ---- GENERATION ----------------------------------------------------- #
    def generate_review(state: ReviewState):
        """Write the structured review from the retrieved units (and the screenshot);
        on a retry, revise with feedback. The schema only allows the labels actually
        retrieved, and "observed" points only when a screenshot is attached."""
        units = [{k: u.get(k) for k in ("label", "title", "category", "applies_to",
                                         "evidence_level", "source", "source_url", "text")}
                 for u in state["retrieved_knowledge"]]
        labels = [u["label"] for u in state["retrieved_knowledge"]]
        data = {"question": state["user_query"], "screenshot_attached": bool(state["image"]),
                "retrieved_knowledge": units}
        followup, scoring = bool(state["history"]), state["scoring"]
        if followup:
            data["conversation"] = state["history"]
        if state["retry_count"]:
            data.update(previous_answer=state["answer"], revision_feedback=state["evaluation_feedback"])
        # Scoring runs at temperature 0: the same screen should get the same score.
        raw = llm.structured(client, name="ux_review",
                             system=review_system(followup=followup, scoring=scoring), data=data,
                             schema=review_schema(labels, screenshot=bool(state["image"]),
                                                  followup=followup, scoring=scoring),
                             max_tokens=3200 if scoring else 2000,
                             temperature=0.0 if scoring else 0.2, images=screenshot(state, "high"))
        review = normalize_review(raw, labels,
                                  max_points=MAX_FOLLOWUP_POINTS if followup else MAX_TOTAL_POINTS)
        return {"review": review, "answer": render_text(review, state["retrieved_knowledge"]),
                "retry_count": state["retry_count"] + 1,
                "evaluation_passed": False, "unsupported_claims": []}

    # ---- VERIFICATION --------------------------------------------------- #
    def verify_answer(state: ReviewState):
        """Output guardrail + quality evaluation.

        Deterministic citation checks run first; when they fail the model call is
        skipped (the answer must be regenerated anyway). A failing or unavailable
        verifier never approves an answer: the review then fails closed into the
        retry budget and, at worst, into validation_fallback.
        """
        answer = state["answer"]
        labels = [u["label"] for u in state["retrieved_knowledge"]]
        problems = structure_problems(state["review"]) if state["review"] else []
        problems += citation_problems(answer, labels)
        claims, score = [], 0
        if not problems:
            data = {"question": state["user_query"],
                    "screenshot_attached": bool(state["image"]),
                    "knowledge": [{k: u.get(k) for k in ("label", "title", "text")}
                                  for u in state["retrieved_knowledge"]],
                    "answer": answer}
            if state["history"]:
                data["conversation"] = state["history"]
            system = (VERIFY_PROMPT + (VERIFY_FOLLOWUP if state["history"] else "")
                      + (VERIFY_SCORE if (state["review"] or {}).get("assessment") else ""))
            try:
                verdict = llm.structured(
                    client, name="verification", schema=VERIFY_SCHEMA, system=system,
                    data=data, images=screenshot(state, "high"))
                claims = [c for c in verdict["unsupported_claims"] if isinstance(c, str)][:5]
                failed = [name for name in VERIFY_CHECKS if not verdict[name]]
                if claims and "grounded" not in failed:
                    failed.insert(0, "grounded")   # an unsupported claim is never grounded
                if failed:
                    problems.append(verdict["feedback"].strip() or
                                    "Fix these checks: " + ", ".join(failed) + ".")
                    if claims:
                        problems.append("Unsupported: " + " | ".join(claims))
                # Grounding dominates the fallback ranking.
                score = (4 * ("grounded" not in failed) + 2 * ("answers_question" not in failed)
                         + ("in_scope" not in failed) + ("calibrated" not in failed))
            except Exception:
                problems.append("Verification unavailable; check scope, citations and grounding.")
        passed = not problems
        score = 100 if passed else score
        best = {k: state[k] for k in ("best_answer", "best_review", "best_score")}
        if not best["best_answer"] or score > best["best_score"]:
            best = {"best_answer": answer, "best_review": state["review"], "best_score": score}
        return {"evaluation_passed": passed, "evaluation_feedback": " ".join(problems),
                "unsupported_claims": claims, "validated": passed, **best}

    def validation_fallback(state: ReviewState):
        """Budget spent: return the most defensible candidate, clearly marked."""
        answer = state["best_answer"] or state["answer"]
        review = state["best_review"] if state["best_answer"] else state["review"]
        return {"answer": answer + "\n\n" + VALIDATION_WARNING, "review": review,
                "validated": False}

    # ---- WIRING --------------------------------------------------------- #
    builder = StateGraph(ReviewState)
    for node in (triage, scope_message, clarify_context, retrieve_knowledge,
                 generate_review, verify_answer, validation_fallback):
        builder.add_node(node.__name__, timed_node(node.__name__, node))
    builder.add_edge(START, "triage")
    builder.add_conditional_edges("triage", route_triage, {
        "scope_message": "scope_message", "clarify_context": "clarify_context",
        "retrieve_knowledge": "retrieve_knowledge"})
    builder.add_edge("scope_message", END)
    builder.add_edge("clarify_context", END)
    builder.add_edge("retrieve_knowledge", "generate_review")
    builder.add_edge("generate_review", "verify_answer")
    builder.add_conditional_edges("verify_answer", route_verification, {
        END: END, "generate_review": "generate_review",
        "validation_fallback": "validation_fallback"})
    builder.add_edge("validation_fallback", END)
    return builder.compile()


# =========================================================================== #
#  CLI                                                                        #
# =========================================================================== #


def main():
    """Run a single review and print the answer, its sources and its diagnostics."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", help="UX question, enclosed in quotes")
    query = parser.parse_args().query.strip()
    if not query:
        parser.error("query must not be empty")
    try:
        from dotenv import load_dotenv
        from openai import OpenAI
        from qdrant_client import QdrantClient

        load_dotenv(config.PROJECT_ROOT / ".env", override=False)
        if not os.environ.get("OPENAI_API_KEY", "").strip():
            print("ERROR: Set OPENAI_API_KEY in .env or the environment.", file=sys.stderr)
            return 1
        with ExitStack() as stack:
            client = stack.enter_context(OpenAI(timeout=config.openai_timeout(), max_retries=2))
            qdrant = QdrantClient(url=config.qdrant_url(), api_key=config.qdrant_api_key(), timeout=30, check_compatibility=False)
            stack.callback(qdrant.close)
            result = build_graph(client, qdrant).invoke(initial_state(query))
        print(f"Input allowed: {result['input_allowed']} ({result['input_guardrail_reason']})")
        if not result["input_allowed"]:
            print(result["answer"])
            return 0
        if not result["context_sufficient"]:
            print(result["clarification_question"])
            return 0
        print(f"Retrieval queries: {json.dumps(result['retrieval_queries'], ensure_ascii=False)}")
        print(result["answer"])
        cited = cited_labels(result["answer"])
        print("\nRetrieved knowledge (* = cited):")
        for unit in result["retrieved_knowledge"]:
            mark = "*" if unit["label"] in cited else " "
            print(f"{mark}[{unit['label']}] {unit.get('title')}  (score {unit.get('score')})")
        print(f"\nGeneration attempts: {result['retry_count']}; validated: {result['validated']}")
        if result["evaluation_feedback"]:
            print(f"Last verification: {result['evaluation_feedback']}")
        return 0
    except Exception as exc:
        status = getattr(exc, "status_code", None)
        print(f"ERROR: Workflow failed ({type(exc).__name__}, HTTP status {status}).", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

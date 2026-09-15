"""Local API: python -m app.api (http://127.0.0.1:5000)."""

from contextlib import ExitStack
import os

import httpx
from dotenv import load_dotenv
from flask import Flask, jsonify, request

from app.graph.product_design_graph import build_graph, initial_state
from scripts.test_retrieval import PROJECT_ROOT


def run_review(query):
    """Request-owned clients are closed even if the existing graph fails."""
    from openai import OpenAI
    from qdrant_client import QdrantClient

    with ExitStack() as stack:
        client = stack.enter_context(OpenAI(timeout=60, max_retries=2))
        qdrant = QdrantClient(url=os.getenv("QDRANT_URL", "").strip() or "http://localhost:6333",
                              timeout=30, check_compatibility=False)
        stack.callback(qdrant.close)
        return build_graph(client, qdrant).invoke(initial_state(query))


def review_response(state):
    """Expose a fixed public shape, not the internal graph state."""
    result = {
        "status": "completed", "answer": None, "message": None,
        "clarification_question": None, "sources": [], "generation_attempts": 0,
        "metadata": {
            "detected_platform": state.get("detected_platform"),
            "detected_category": state.get("detected_category"),
            "filters_applied": [
                {"field": field, "match": match}
                for field, match in state.get("retrieval_filters_applied", {}).items()
            ],
            "fallback_used": state.get("retrieval_fallback_used", False),
        },
    }
    if not state["input_allowed"]:
        result.update(status="rejected", message=state["answer"])
    elif not state["context_sufficient"]:
        result.update(status="needs_clarification",
                      clarification_question=state["clarification_question"])
    else:
        result.update(answer=state["answer"], generation_attempts=state["retry_count"],
                      sources=[{field: unit.get(field) for field in (
                          "label", "title", "category", "evidence_level", "source", "source_url"
                      )} for unit in state["retrieved_knowledge"]])
    return result


VISUAL_RESEARCH_WEBHOOK = "http://localhost:5678/webhook/product-design-visual-research"
VISUAL_RESEARCH_TIMEOUT = 120.0


def visual_research_config():
    """Read at request time, like QDRANT_URL, so .env changes need no code change."""
    url = os.getenv("N8N_VISUAL_RESEARCH_WEBHOOK_URL", "").strip() or VISUAL_RESEARCH_WEBHOOK
    try:
        timeout = float(os.getenv("N8N_VISUAL_RESEARCH_TIMEOUT_SECONDS", "").strip())
    except ValueError:
        timeout = 0.0
    return url, timeout if timeout > 0 else VISUAL_RESEARCH_TIMEOUT


def visual_research_payload(body):
    """Return (payload, error). n8n validates again; this keeps bad input off the network."""
    if not isinstance(body, dict):
        return None, "Request body must be a valid JSON object."
    for field in ("issue", "principle"):
        if field not in body:
            return None, f"{field} is required."
        if not isinstance(body[field], str) or not body[field].strip():
            return None, f"{field} must be a non-empty string."
    urls = body.get("source_urls")
    if not isinstance(urls, list) or not urls:
        return None, "source_urls must be a non-empty array."
    if any(not isinstance(url, str) or not url.strip() for url in urls):
        return None, "source_urls must contain only non-empty strings."
    payload = {
        "issue": body["issue"].strip(),
        "principle": body["principle"].strip(),
        "source_urls": [url.strip() for url in urls],
    }
    # A null email means "not provided"; anything else must be a usable address.
    if body.get("email") is not None:
        if not isinstance(body["email"], str) or not body["email"].strip():
            return None, "email must be a non-empty string when provided."
        payload["email"] = body["email"].strip()
    return payload, None


def create_app(review_runner=None):
    load_dotenv(PROJECT_ROOT / ".env", override=False)
    app = Flask(__name__)
    runner = review_runner if review_runner is not None else run_review

    @app.get("/health")
    def health():
        return jsonify(status="ok")

    @app.post("/review")
    def review():
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return jsonify(error="Request body must be a valid JSON object."), 400
        if "query" not in body:
            return jsonify(error="query is required."), 400
        if not isinstance(body["query"], str):
            return jsonify(error="query must be a string."), 400
        query = body["query"].strip()
        if not query:
            return jsonify(error="query must not be empty."), 400
        try:
            return jsonify(review_response(runner(query)))
        except Exception as exc:
            # Raw provider exceptions may contain credentials or request content.
            app.logger.error("Review failed (%s)", type(exc).__name__)
            return jsonify(error="Unable to complete the review. Please try again."), 500

    @app.post("/visual-research")
    def visual_research():
        """Thin gateway: the research itself belongs to the n8n workflow, not to Flask."""
        payload, error = visual_research_payload(request.get_json(silent=True))
        if error:
            return jsonify(error=error), 400
        url, timeout = visual_research_config()
        try:
            response = httpx.post(url, json=payload, timeout=timeout)
        except httpx.TimeoutException:
            app.logger.error("Visual research workflow timed out after %ss", timeout)
            return jsonify(error="The visual research workflow timed out."), 504
        except httpx.HTTPError as exc:
            # Transport errors can echo the URL and headers back; log the type only.
            app.logger.error("Visual research workflow unreachable (%s)", type(exc).__name__)
            return jsonify(error="Unable to reach the visual research workflow."), 502
        if not response.is_success:
            app.logger.error("Visual research workflow returned HTTP %s", response.status_code)
            return jsonify(error="The visual research workflow returned an error.",
                           upstream_status=response.status_code), 502
        try:
            result = response.json()
        except ValueError:
            result = None
        if not isinstance(result, dict):
            app.logger.error("Visual research workflow returned a non-JSON-object body")
            return jsonify(error="The visual research workflow returned an unreadable response."), 502
        return jsonify(result), response.status_code

    return app


if __name__ == "__main__":
    # Defaults keep local runs on loopback; the container sets HOST=0.0.0.0.
    create_app().run(host=os.getenv("HOST", "").strip() or "127.0.0.1",
                     port=int(os.getenv("PORT", "").strip() or 5000), debug=False)

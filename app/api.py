"""Flask HTTP API - the only entry point into the system.

Run locally:   python -m app.api        ->  http://127.0.0.1:5000
In Docker:     gunicorn (see Dockerfile)

    GET  /                  the browser UI (app/templates/index.html + app/static/)
    GET  /health            liveness probe: the process is up (UI status chip, Docker)
    GET  /ready             readiness probe: Qdrant collection reachable and populated,
                            OpenAI key configured
    GET  /email-status      {"available": bool}: is the email service (n8n) up;
                            {"available": false, "reason": "disabled"} when EMAIL_ENABLED=false
    POST /review            {"query": str [, "image": data URL]} -> LangGraph UX review
                            (query may be empty when a screenshot is attached)
    POST /visual-research   {"issue", "principle", "source_urls" [, "email"]}
                                                                 -> visual references

Design rules:

* No business logic here. The review lives in app/graph, the visual research in
  app/research (or the n8n workflow, see VISUAL_RESEARCH_ENGINE). This module
  validates input, applies limits, calls one of those, and shapes the JSON.
* Long-lived clients. The OpenAI client, the Qdrant client and the compiled graph
  are created once per process and shared by requests (all are thread-safe), so
  connections are pooled instead of re-opened for every request.
* Errors are translated, never forwarded. Provider exceptions can carry API keys or
  request content, so only the exception type is logged and a short, safe message
  goes back to the caller.
* Every request gets an X-Request-ID and one structured log line with status,
  duration and, for reviews, model calls, tokens and estimated cost.
* Public deployment guards (all off by default, set on the public demo):
  TRUST_PROXY_HEADERS takes the client IP from the proxy's X-Forwarded-For so the
  per-IP limit sees real visitors; DAILY_LIMIT_<ROUTE> caps requests per UTC day
  across every instance (app/security.py DailyBudget); EMAIL_ENABLED=false refuses
  email requests before any work is done.
* Screenshots: /review accepts one PNG/JPEG/WebP data URL (app/images.py) up to
  MAX_IMAGE_BYTES; only that route accepts a body above MAX_BODY_BYTES. The image is
  passed to the model and dropped with the request: never logged, cached or returned.
  DAILY_LIMIT_REVIEW_IMAGE caps screenshot reviews separately from text reviews.
* create_app(review_runner=..., research_runner=..., usage_budget=...) is the test seam.
"""

from __future__ import annotations

import os
import threading
import time

import httpx
from dotenv import load_dotenv
from flask import Flask, g, jsonify, render_template, request

from app import config
from app.observability import end_request, log, new_request
from app.security import DailyBudget, RateLimiter, check_public_url

INFO, WARNING, ERROR = 20, 30, 40

# --------------------------------------------------------------------------- #
#  Shared services                                                            #
# --------------------------------------------------------------------------- #


class Services:
    """Process-wide OpenAI client, Qdrant client and compiled review graph (lazy)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._ready = False

    def _build(self):
        from openai import OpenAI
        from qdrant_client import QdrantClient
        from app.graph.product_design_graph import build_graph

        self.openai = OpenAI(timeout=config.openai_timeout(), max_retries=2)
        self.qdrant = QdrantClient(url=config.qdrant_url(), api_key=config.qdrant_api_key(),
                                   timeout=30, check_compatibility=False)
        self.graph = build_graph(self.openai, self.qdrant)
        self._ready = True

    def get(self):
        if not self._ready:
            with self._lock:
                if not self._ready:
                    self._build()
        return self

    def close(self):
        if self._ready:
            for client in (self.openai, self.qdrant):
                try:
                    client.close()
                except Exception:
                    pass
            self._ready = False


SERVICES = Services()


def run_review(query, image=None):
    """Run one UX review through the LangGraph workflow; returns the final state."""
    from app.graph.product_design_graph import initial_state
    return SERVICES.get().graph.invoke(initial_state(query, image))


def review_response(state):
    """Turn the internal graph state into the public /review JSON (a whitelist).

        status                  "completed" | "needs_clarification" | "rejected"
        answer                  the review as plain text with inline [K#] citations, or None
        review                  the same review, structured (added): summary, based_on,
                                key_recommendations[text, citations], sections[title,
                                findings[title, basis, priority, detail, recommendation,
                                citations]]. None unless completed. basis is "observed"
                                (seen in the screenshot), "reported" or "assumed"
        message                 the scope message when rejected, else None
        clarification_question  the follow-up question, or None
        sources                 retrieved units, metadata only - never their text.
                                Each carries label, title, category, evidence_level,
                                source, source_url, and (added) id + cited
        generation_attempts     how many times the answer was generated
        metadata                detected platform/category, validated, retrieval_queries,
                                screenshot (added: whether an image was reviewed).
                                filters_applied ([]) and fallback_used (false) are
                                deprecated constants: the metadata filter they
                                described was removed. They stay so existing clients
                                that read them do not break.
    """
    from app.graph.product_design_graph import cited_labels

    result = {
        "status": "completed", "answer": None, "review": None, "message": None,
        "clarification_question": None, "sources": [], "generation_attempts": 0,
        "metadata": {
            "detected_platform": state.get("detected_platform"),
            "detected_category": state.get("detected_category"),
            "filters_applied": [],      # deprecated, always empty (see docstring)
            "fallback_used": False,     # deprecated, always false (see docstring)
            "validated": bool(state.get("validated", False)),
            "retrieval_queries": list(state.get("retrieval_queries") or []),
            "screenshot": bool(state.get("image")),
        },
    }
    if not state["input_allowed"]:
        result.update(status="rejected", message=state["answer"])
    elif not state["context_sufficient"]:
        result.update(status="needs_clarification",
                      clarification_question=state["clarification_question"])
    else:
        cited = cited_labels(state["answer"])
        result.update(answer=state["answer"], review=state.get("review"),
                      generation_attempts=state["retry_count"],
                      sources=[{**{field: unit.get(field) for field in (
                          "label", "title", "category", "evidence_level", "source", "source_url")},
                          "id": unit.get("id"), "cited": unit.get("label") in cited}
                          for unit in state["retrieved_knowledge"]])
    return result


# --------------------------------------------------------------------------- #
#  /visual-research input validation                                          #
# --------------------------------------------------------------------------- #


def visual_research_config():
    """(webhook_url, timeout_seconds); kept here for backward compatibility."""
    return config.visual_research_config()


def _no_dns(host):
    """Resolver for the network-free validation pass: every name counts as unresolved."""
    return set()


def visual_research_payload(body, resolve=None):
    """Validate the request body; return (payload, None) or (None, reason).

    resolve: host -> addresses, passed to check_public_url. _no_dns gives a pass with
    no network I/O; the default resolves every host name.

    issue and principle: required non-empty strings (length-capped).
    source_urls: non-empty list of public http(s) URLs, deduplicated, at most
    MAX_SOURCE_URLS. Private, loopback, link-local and internal hosts are rejected
    (the server fetches these URLs, so they must not reach internal services).
    email: optional; a non-empty string when present (format is checked by the
    email step, which reports "Invalid email address" without failing the research).
    """
    if not isinstance(body, dict):
        return None, "Request body must be a valid JSON object."
    for field in ("issue", "principle"):
        if field not in body:
            return None, f"{field} is required."
        if not isinstance(body[field], str) or not body[field].strip():
            return None, f"{field} must be a non-empty string."
        if len(body[field]) > config.MAX_QUERY_CHARS:
            return None, f"{field} must be at most {config.MAX_QUERY_CHARS} characters."
    urls = body.get("source_urls")
    if not isinstance(urls, list) or not urls:
        return None, "source_urls must be a non-empty array."
    if any(not isinstance(url, str) or not url.strip() for url in urls):
        return None, "source_urls must contain only non-empty strings."
    cleaned = []
    for url in urls:
        normalized, reason = check_public_url(url, resolve=resolve)
        if reason:
            return None, f"Each source URL {reason}."
        if url.strip() not in cleaned:
            cleaned.append(url.strip())
    if len(cleaned) > config.MAX_SOURCE_URLS:
        return None, f"source_urls must contain at most {config.MAX_SOURCE_URLS} URLs."
    payload = {"issue": body["issue"].strip(), "principle": body["principle"].strip(),
               "source_urls": cleaned}
    if body.get("email") is not None:
        if not isinstance(body["email"], str) or not body["email"].strip():
            return None, "email must be a non-empty string when provided."
        if len(body["email"].strip()) > 254:
            return None, "email must be at most 254 characters."
        payload["email"] = body["email"].strip()
    return payload, None


def n8n_research(payload, logger_app=None):
    """Proxy one request to the n8n workflow; returns (json_body, http_status).

    Error mapping: timeout -> 504; unreachable -> 502; non-2xx -> 502 plus
    upstream_status; non-JSON-object body -> 502; JSON object -> passed through.
    """
    url, timeout = config.visual_research_config()
    try:
        response = httpx.post(url, json=payload, timeout=timeout)
    except httpx.TimeoutException:
        log(ERROR, "visual_research.n8n_timeout", timeout_s=timeout)
        return {"error": "The visual research workflow timed out."}, 504
    except httpx.HTTPError as exc:
        log(ERROR, "visual_research.n8n_unreachable", error=type(exc).__name__)
        return {"error": "Unable to reach the visual research workflow."}, 502
    if not response.is_success:
        log(ERROR, "visual_research.n8n_error", upstream_status=response.status_code)
        return {"error": "The visual research workflow returned an error.",
                "upstream_status": response.status_code}, 502
    try:
        result = response.json()
    except ValueError:
        result = None
    if not isinstance(result, dict):
        log(ERROR, "visual_research.n8n_unreadable")
        return {"error": "The visual research workflow returned an unreadable response."}, 502
    return result, response.status_code


def failure_response(exc, default):
    """(status, message) for a failed request: explain the causes a visitor should know.

    * OpenAI spend limit reached (project hard limit / prepaid balance) -> 503
    * Qdrant unreachable, e.g. a free cluster suspended for inactivity -> 503
    * anything else -> 500 with the generic message
    """
    from app.rag.llm import is_budget_error
    from app.research.service import BUDGET_MESSAGE
    if is_budget_error(exc):
        return 503, BUDGET_MESSAGE
    if type(exc).__module__.startswith("qdrant_client"):
        return 503, "The knowledge base is temporarily unavailable. Please try again in a few minutes."
    return 500, default


def research_engine():
    engine = config.env_str("VISUAL_RESEARCH_ENGINE", "python").lower()
    return engine if engine in ("python", "n8n") else "python"


def default_research_runner(payload):
    if research_engine() == "n8n":
        return n8n_research(payload)
    from app.research.service import run_visual_research
    return run_visual_research(payload, SERVICES.get().openai)


# --------------------------------------------------------------------------- #
#  Flask application factory                                                  #
# --------------------------------------------------------------------------- #


SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    # Research images come from the cited source sites, so img-src allows any https host.
    # frame-ancestors lets the portfolio embed the demo and nobody else.
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; connect-src 'self'; "
        "style-src 'self' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; "
        "img-src 'self' data: https:; object-src 'none'; base-uri 'self'; form-action 'self'; "
        "frame-ancestors 'self' https://michaelsheinberg.com https://*.michaelsheinberg.com"),
}


def create_app(review_runner=None, research_runner=None, usage_budget=None):
    """Build the Flask app. Pass fakes for review_runner / research_runner in tests."""
    load_dotenv(config.PROJECT_ROOT / ".env", override=False)
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = config.MAX_BODY_BYTES
    if config.trust_proxy_headers():
        # One trusted hop: the platform's edge proxy appends the real client address.
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    runner = review_runner if review_runner is not None else run_review
    research = research_runner if research_runner is not None else default_research_runner
    limiter = RateLimiter()
    budget = usage_budget if usage_budget is not None else DailyBudget(lambda: SERVICES.get().qdrant)

    # ---- request lifecycle: id, timing, one structured log line ---------- #
    @app.before_request
    def start_request():
        g.metrics, g.metrics_token = new_request(request.headers.get("X-Request-ID"))
        g.started = time.perf_counter()
        if request.path == "/review":      # the only route that takes an image
            request.max_content_length = config.MAX_REVIEW_BODY_BYTES

    @app.after_request
    def finish_request(response):
        for header, value in SECURITY_HEADERS.items():
            response.headers.setdefault(header, value)
        metrics = getattr(g, "metrics", None)
        if metrics is not None:
            response.headers["X-Request-ID"] = metrics.request_id
            if request.path != "/health" and not request.path.startswith("/static"):
                fields = {"method": request.method, "path": request.path,
                          "status": response.status_code,
                          "duration_ms": round((time.perf_counter() - g.started) * 1000)}
                if metrics.llm_calls or metrics.embedding_calls:
                    fields.update(metrics.as_log_fields())
                fields.update(getattr(g, "log_fields", {}))
                log(INFO, "request", **fields)
        return response

    @app.teardown_request
    def close_request(_exc):
        token = getattr(g, "metrics_token", None)
        if token is not None:
            end_request(token)
            g.metrics_token = None

    @app.errorhandler(413)
    def too_large(_exc):
        if request.path == "/review":
            return jsonify(error="The screenshot is too large. Use an image under "
                                 f"{config.MAX_IMAGE_BYTES // (1024 * 1024)} MB."), 413
        return jsonify(error=f"Request body must be at most {config.MAX_BODY_BYTES} bytes."), 413

    def rate_limited(route, default_limit):
        allowed, retry_after = limiter.allow(f"{route}:{request.remote_addr}",
                                             config.rate_limit(route, default_limit))
        if allowed:
            return None
        response = jsonify(error="Too many requests. Please wait a moment and try again.")
        response.status_code = 429
        response.headers["Retry-After"] = str(retry_after)
        return response

    def over_daily_budget(route, message="The public demo has reached today's usage limit. "
                                         "Please try again tomorrow."):
        """429 once the route has used today's global allowance (DAILY_LIMIT_<ROUTE>)."""
        if budget.allow(route, config.daily_limit(route)):
            return None
        log(WARNING, "daily_budget.exhausted", route=route)
        response = jsonify(error=message)
        response.status_code = 429
        response.headers["Retry-After"] = str(budget.seconds_until_reset())
        return response

    # ---- routes ---------------------------------------------------------- #
    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/health")
    def health():
        return jsonify(status="ok")

    @app.get("/ready")
    def ready():
        """Readiness: dependencies usable, without spending model tokens."""
        checks = {"openai_key": bool(os.getenv("OPENAI_API_KEY", "").strip())}
        try:
            from qdrant_client import models
            from app.rag.retrieval import check_collection
            qdrant = SERVICES.get().qdrant
            check_collection(qdrant, models)
            count = qdrant.count(config.COLLECTION, exact=True).count
            checks["qdrant"] = count > 0
            checks["knowledge_units"] = count
        except Exception as exc:
            log(WARNING, "ready.qdrant_unavailable", error=type(exc).__name__)
            checks["qdrant"] = False
        ok = checks["openai_key"] and checks["qdrant"]
        return jsonify(status="ready" if ok else "not_ready", checks=checks), 200 if ok else 503

    @app.get("/email-status")
    def email_status():
        """Can "Email this research" work right now? Lets the UI say so before a click.

        Email is sent by the n8n workflow, which runs outside this app; this asks n8n's
        health endpoint (result cached 30 s). It never affects /ready: the app works
        without email.
        """
        if not config.email_enabled():
            return jsonify(available=False, reason="disabled")
        from app.research.service import email_service_available
        return jsonify(available=email_service_available())

    @app.post("/review")
    def review():
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return jsonify(error="Request body must be a valid JSON object."), 400
        image = None
        if body.get("image") is not None:
            from app.images import parse_image
            image, reason = parse_image(body["image"])
            if reason:
                return jsonify(error=reason), 400
        if "query" not in body and image is None:
            return jsonify(error="query is required."), 400
        if not isinstance(body.get("query", ""), str):
            return jsonify(error="query must be a string."), 400
        query = body.get("query", "").strip()
        if not query and image is None:
            return jsonify(error="query must not be empty."), 400
        if len(query) > config.MAX_QUERY_CHARS:
            return jsonify(error=f"query must be at most {config.MAX_QUERY_CHARS} characters."), 400
        limited = rate_limited("REVIEW", 20)
        if limited is None and image is not None:
            limited = over_daily_budget(
                "REVIEW_IMAGE", "Today's screenshot reviews on the public demo are used up. "
                                "Text questions still work, or try again tomorrow.")
        if limited is None:
            limited = over_daily_budget("REVIEW")
        if limited is not None:
            return limited
        if image is not None:
            g.log_fields = {"screenshot_kb": round(image.size / 1024)}   # size only, never content
        try:
            state = runner(query, image.data_url) if image is not None else runner(query)
            result = review_response(state)
        except Exception as exc:
            log(ERROR, "review.failed", error=type(exc).__name__,
                upstream_status=getattr(exc, "status_code", None),
                upstream_code=getattr(exc, "code", None) if isinstance(getattr(exc, "code", None), str) else None)
            status, message = failure_response(exc, "Unable to complete the review. Please try again.")
            return jsonify(error=message), status
        g.log_fields = {**getattr(g, "log_fields", {}), "outcome": result["status"],
                        "attempts": result["generation_attempts"],
                        "validated": result["metadata"]["validated"]}
        return jsonify(result)

    @app.post("/visual-research")
    def visual_research():
        body = request.get_json(silent=True)
        # Everything that needs no network first: a malformed body is a 400 and does
        # not count against the limit, as on /review.
        payload, error = visual_research_payload(body, resolve=_no_dns)
        if error:
            return jsonify(error=error), 400
        if "email" in payload and not config.email_enabled():
            return jsonify(error="Email delivery is turned off in this public demo."), 403
        # The limit goes before the DNS lookups, so a flood cannot make the server
        # resolve hosts for free.
        limited = rate_limited("VISUAL_RESEARCH", 10)
        if limited is not None:
            return limited
        payload, error = visual_research_payload(body)
        if error:
            return jsonify(error=error), 400
        limited = over_daily_budget("VISUAL_RESEARCH")
        if limited is not None:
            return limited
        try:
            result, status = research(payload)
        except Exception as exc:
            log(ERROR, "visual_research.failed", error=type(exc).__name__)
            status, message = failure_response(exc, "Unable to complete the visual research. Please try again.")
            return jsonify(error=message), status
        g.log_fields = {"outcome": result.get("status"), "examples": len(result.get("examples") or []),
                        "engine": research_engine() if research_runner is None else "injected"}
        return jsonify(result), status

    return app


if __name__ == "__main__":
    create_app().run(host=os.getenv("HOST", "").strip() or "127.0.0.1",
                     port=int(os.getenv("PORT", "").strip() or 5000), debug=False, threaded=True)

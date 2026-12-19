"""Accounts, conversations, admin dashboard, retention (docs/ACCOUNTS.md).

Registered by app.api.create_app when a database is configured. Routes:

    GET  /auth/login[?next=/path]   redirect to Google (OpenID Connect, PKCE, nonce)
    GET  /auth/callback             Google redirects back here; starts the session
    POST /auth/logout
    GET  /me                        {accounts_enabled, user, quota, limits}
    PATCH /me                       {"analytics_consent": bool}
    DELETE /me                      delete the account and all its data
    GET  /conversations             the signed-in user's conversations, newest first
    POST /conversations             {query, image?}: first review of a new conversation
    GET  /conversations/<id>        the conversation and its messages
    PATCH /conversations/<id>       {"title": str}
    DELETE /conversations/<id>
    POST /conversations/<id>/messages             {query, image?}: a follow-up
    POST /conversations/<id>/messages/<mid>/research   visual examples for an answer
    GET  /admin, /admin/api/metrics?days=7|30|90   administrators only (404 otherwise)
    GET  /tasks/retention           daily cron (Authorization: Bearer CRON_SECRET)

Security
    * Sign-in is a top-level redirect handled on the server (Authlib): state, nonce
      and PKCE are checked, the ID token is verified against Google's keys, and only
      accounts with a verified email are accepted. No auth script runs in the page.
    * The session is a signed, HttpOnly, SameSite=Lax cookie holding only the user id.
      Every request re-reads the user, so a deleted account is signed out at once.
    * A conversation that is not the caller's is a 404, the same as one that does not
      exist (app/store.py filters every query by user id).
    * /admin answers 404 to anyone not in ADMIN_EMAILS (matched against the verified
      Google email), so its existence is not revealed.
"""

from __future__ import annotations

import hmac
import time

from flask import abort, g, jsonify, make_response, redirect, render_template, request, session

from app import config
from app.conversations import (build_history, category_of, clean_title, make_title,
                               message_json, research_input)
from app.observability import log

INFO, WARNING, ERROR = 20, 30, 40
GOOGLE_METADATA = "https://accounts.google.com/.well-known/openid-configuration"


class GoogleProvider:
    """The real identity provider. Tests pass a fake with the same two methods."""

    def __init__(self, app):
        from authlib.integrations.flask_client import OAuth
        client_id, client_secret = config.google_oauth()
        self.client = OAuth(app).register(
            "google", client_id=client_id, client_secret=client_secret,
            server_metadata_url=GOOGLE_METADATA,
            client_kwargs={"scope": "openid email profile", "code_challenge_method": "S256"})

    def start(self, redirect_uri):
        return self.client.authorize_redirect(redirect_uri, prompt="select_account")

    def finish(self):
        """The verified ID-token claims; raises on a bad state, code or token."""
        return self.client.authorize_access_token().get("userinfo") or {}


def _safe_next(value):
    """Only same-site paths: never an absolute or protocol-relative URL."""
    if isinstance(value, str) and value.startswith("/") and not value.startswith("//") \
            and "\\" not in value:
        return value
    return "/"


def fail(status, message):
    """Stop the request with a JSON error (abort() alone would send status 200)."""
    abort(make_response(jsonify(error=message), status))


def is_admin(user):
    return bool(user) and user["email"].lower() in config.admin_emails()


def register(app, ctx):
    store = ctx.store
    provider = ctx.auth_provider

    def accounts_only():
        if not ctx.accounts_on:
            abort(404)

    def signed_in():
        accounts_only()
        user = ctx.current_user()
        if user is None:
            fail(401, "Sign in with Google to use saved conversations.")
        return user

    def storage_failed(exc, what):
        log(ERROR, "storage.failed", action=what, error=type(exc).__name__)
        return jsonify(error="Saved conversations are temporarily unavailable. "
                             "Please try again in a moment."), 503

    # ------------------------------------------------------------ sign-in
    @app.get("/auth/login")
    def auth_login():
        accounts_only()
        session["next"] = _safe_next(request.args.get("next"))
        base = config.app_base_url() or request.host_url.rstrip("/")
        return provider.start(base + "/auth/callback")

    @app.get("/auth/callback")
    def auth_callback():
        accounts_only()
        if request.args.get("error"):
            return redirect("/?signin=cancelled")
        try:
            claims = provider.finish()
        except Exception as exc:
            log(WARNING, "auth.failed", error=type(exc).__name__)
            return redirect("/?signin=failed")
        if not (claims.get("sub") and claims.get("email")) or claims.get("email_verified") is not True:
            log(WARNING, "auth.rejected", reason="unverified_email")
            return redirect("/?signin=unverified")
        try:
            user = store.upsert_user(str(claims["sub"]), str(claims["email"]).lower(),
                                     str(claims.get("name") or ""), str(claims.get("picture") or ""))
        except Exception as exc:
            log(ERROR, "auth.storage_failed", error=type(exc).__name__)
            return redirect("/?signin=failed")
        target = _safe_next(session.get("next"))
        session.clear()                    # nothing from before sign-in carries over
        session["uid"] = user["id"]
        session.permanent = True
        log(INFO, "auth.signed_in")        # never the email or name
        return redirect(target)

    @app.post("/auth/logout")
    def auth_logout():
        session.clear()
        return jsonify(signed_out=True)

    # ------------------------------------------------------------ account
    @app.get("/me")
    def me():
        if not ctx.accounts_on:
            return jsonify(accounts_enabled=False, user=None, quota=None, limits=None)
        user = ctx.current_user()
        return jsonify(accounts_enabled=True,
                       user=None if user is None else {
                           "name": user["name"], "email": user["email"],
                           "avatar_url": user["avatar_url"], "is_admin": is_admin(user),
                           "analytics_consent": user["analytics_consent"]},
                       quota=ctx.quota_status(),
                       limits={"guest": {"reviews": config.quota("GUEST_REVIEWS"),
                                         "screenshots": config.quota("GUEST_SCREENSHOTS")},
                               "user": {"reviews": config.quota("USER_REVIEWS"),
                                        "screenshots": config.quota("USER_SCREENSHOTS")}})

    @app.patch("/me")
    def update_me():
        user = signed_in()
        body = request.get_json(silent=True)
        if not isinstance(body, dict) or not isinstance(body.get("analytics_consent"), bool):
            return jsonify(error="analytics_consent must be true or false."), 400
        try:
            store.set_consent(user["id"], body["analytics_consent"])
        except Exception as exc:
            return storage_failed(exc, "consent")
        log(INFO, "account.consent", consent=body["analytics_consent"])
        return jsonify(analytics_consent=body["analytics_consent"])

    @app.delete("/me")
    def delete_me():
        user = signed_in()
        try:
            store.delete_user(user["id"])
        except Exception as exc:
            return storage_failed(exc, "delete_account")
        session.clear()
        log(INFO, "account.deleted")
        return jsonify(deleted=True)

    # ------------------------------------------------------- conversations
    @app.get("/conversations")
    def list_conversations():
        user = signed_in()
        try:
            return jsonify(conversations=store.list_conversations(user["id"]))
        except Exception as exc:
            return storage_failed(exc, "list")

    def answer(user, conversation, body):
        """Run one review or follow-up and store it. Returns a Flask response."""
        query, image, error = ctx.parse_review_body(body)
        if error is not None:
            return error
        history = None
        if conversation is not None:
            try:
                history = build_history(store.list_messages(user["id"], conversation["id"]))
            except Exception as exc:
                return storage_failed(exc, "history")
        mode = "screenshot" if image is not None else "text"
        route = "followup" if conversation is not None else "review"
        limited = ctx.rate_limited("REVIEW", 20)
        event_id = None
        if limited is None:
            event_id, limited = ctx.admit(route, mode)
        if limited is not None:
            return limited
        if image is not None:
            g.log_fields = {"screenshot_kb": round(image.size / 1024)}
        try:
            state = ctx.runner(query, image.data_url if image is not None else None, history)
            result = ctx.review_response(state)
        except Exception as exc:
            ctx.finish(event_id, "error", error=type(exc).__name__)
            log(ERROR, "review.failed", error=type(exc).__name__, route=route)
            status, message = ctx.failure_response(exc, "Unable to complete the review. Please try again.")
            return jsonify(error=message), status
        ctx.finish(event_id, result["status"], category=category_of(result))
        ctx.record_question(query, result, mode)
        g.log_fields = {**getattr(g, "log_fields", {}), "outcome": result["status"], "route": route}

        kind = {"rejected": "rejected", "needs_clarification": "clarification"}.get(
            result["status"], "followup" if conversation is not None else "review")
        if conversation is None and result["status"] == "rejected":
            # Nothing worth keeping: an out-of-scope first message starts no conversation.
            return jsonify(conversation=None, message={"id": None, "role": "assistant",
                                                       "kind": kind, "result": result})
        screen = ((state.get("review") or {}).get("screen_description") or "") if result["status"] == "completed" else ""
        try:
            if conversation is None:
                conversation = store.create_conversation(user["id"], make_title(query, result),
                                                         has_screenshot=image is not None)
            _, stored = store.add_exchange(user["id"], conversation["id"], question=query,
                                           had_screenshot=image is not None, kind=kind,
                                           result=result, screen_description=screen)
            conversation = store.get_conversation(user["id"], conversation["id"])
        except Exception as exc:
            log(ERROR, "storage.failed", action="save_exchange", error=type(exc).__name__)
            return jsonify(conversation=None, warning="This answer could not be saved.",
                           message={"id": None, "role": "assistant", "kind": kind, "result": result})
        return jsonify(conversation=conversation, message=message_json(stored))

    @app.post("/conversations")
    def create_conversation():
        user = signed_in()
        return answer(user, None, request.get_json(silent=True))

    def own_conversation(user, conversation_id):
        try:
            conversation = store.get_conversation(user["id"], conversation_id)
        except Exception as exc:
            abort(make_response(*storage_failed(exc, "get")))
        if conversation is None:
            fail(404, "Conversation not found.")
        return conversation

    @app.get("/conversations/<conversation_id>")
    def get_conversation(conversation_id):
        user = signed_in()
        conversation = own_conversation(user, conversation_id)
        try:
            messages = store.list_messages(user["id"], conversation["id"])
        except Exception as exc:
            return storage_failed(exc, "messages")
        return jsonify(conversation=conversation, messages=[message_json(m) for m in messages])

    @app.patch("/conversations/<conversation_id>")
    def rename_conversation(conversation_id):
        user = signed_in()
        body = request.get_json(silent=True)
        title = clean_title(body.get("title")) if isinstance(body, dict) else None
        if title is None:
            return jsonify(error="title must be a non-empty string."), 400
        try:
            conversation = store.rename_conversation(user["id"], conversation_id, title)
        except Exception as exc:
            return storage_failed(exc, "rename")
        if conversation is None:
            return jsonify(error="Conversation not found."), 404
        return jsonify(conversation=conversation)

    @app.delete("/conversations/<conversation_id>")
    def delete_conversation(conversation_id):
        user = signed_in()
        try:
            deleted = store.delete_conversation(user["id"], conversation_id)
        except Exception as exc:
            return storage_failed(exc, "delete")
        if not deleted:
            return jsonify(error="Conversation not found."), 404
        return jsonify(deleted=True)

    @app.post("/conversations/<conversation_id>/messages")
    def follow_up(conversation_id):
        user = signed_in()
        conversation = own_conversation(user, conversation_id)
        return answer(user, conversation, request.get_json(silent=True))

    @app.post("/conversations/<conversation_id>/messages/<message_id>/research")
    def research_for_message(conversation_id, message_id):
        """Visual examples for one stored answer. The server derives the research input
        from what it stored, runs it once and keeps the result with the answer."""
        user = signed_in()
        try:
            messages = store.list_messages(user["id"], conversation_id)
        except Exception as exc:
            return storage_failed(exc, "messages")
        index = next((i for i, m in enumerate(messages)
                      if m["id"] == message_id and m["role"] == "assistant"), None)
        if index is None:
            return jsonify(error="Answer not found."), 404
        stored = messages[index]
        if stored.get("research") is not None:
            return jsonify(research=stored["research"])
        question = messages[index - 1]["content"] if index and messages[index - 1]["role"] == "user" else ""
        payload = research_input(stored.get("result") or {}, question)
        if payload is None:
            return jsonify(research={"status": "no_input", "examples": []})
        payload, error = ctx.validate_research(payload)
        if error:
            return jsonify(research={"status": "no_input", "examples": []})
        limited = ctx.rate_limited("VISUAL_RESEARCH", 10)
        event_id = None
        if limited is None:
            event_id, limited = ctx.admit("research", "text")
        if limited is not None:
            return limited
        try:
            research, status = ctx.research(payload)
        except Exception as exc:
            ctx.finish(event_id, "error", error=type(exc).__name__)
            log(ERROR, "visual_research.failed", error=type(exc).__name__)
            code, message = ctx.failure_response(exc, "Unable to complete the visual research. Please try again.")
            return jsonify(error=message), code
        if status >= 400:
            ctx.finish(event_id, "error", error=f"http_{status}")
            return jsonify(research), status
        ctx.finish(event_id, research.get("status") or "completed")
        try:
            store.set_research(user["id"], conversation_id, message_id, research)
        except Exception as exc:
            log(WARNING, "storage.failed", action="save_research", error=type(exc).__name__)
        return jsonify(research=research)

    # --------------------------------------------------------------- admin
    def admin_user():
        accounts_only()
        user = ctx.current_user()
        if not is_admin(user):
            abort(404)
        return user

    @app.get("/admin")
    def admin_page():
        admin_user()
        return render_template("admin.html")

    @app.get("/admin/api/metrics")
    def admin_metrics():
        admin_user()
        days = request.args.get("days", "7")
        days = int(days) if days in ("1", "7", "30", "90") else 7
        try:
            metrics = store.admin_metrics(days)
        except Exception as exc:
            return storage_failed(exc, "metrics")
        caps = {"reviews": config.daily_limit("REVIEW"),
                "screenshots": config.daily_limit("REVIEW_IMAGE"),
                "research": config.daily_limit("VISUAL_RESEARCH")}
        budget = config.monthly_ai_budget_usd()
        metrics.update(caps=caps, monthly_budget_usd=budget,
                       quotas={"guest": [config.quota("GUEST_REVIEWS"), config.quota("GUEST_SCREENSHOTS")],
                               "user": [config.quota("USER_REVIEWS"), config.quota("USER_SCREENSHOTS")]},
                       retention={"conversation_days": config.retention_days("CONVERSATION"),
                                  "event_days": config.retention_days("EVENT"),
                                  "question_sample_days": config.retention_days("QUESTION_SAMPLE")},
                       attention=attention(metrics, caps, budget))
        return jsonify(metrics)

    # ----------------------------------------------------------- retention
    @app.get("/tasks/retention")
    def retention():
        secret = config.cron_secret()
        if not (ctx.store and secret):
            abort(404)
        if not hmac.compare_digest(request.headers.get("Authorization", ""), f"Bearer {secret}"):
            abort(404)
        started = time.perf_counter()
        deleted = store.apply_retention(
            conversation_days=config.retention_days("CONVERSATION"),
            event_days=config.retention_days("EVENT"),
            sample_days=config.retention_days("QUESTION_SAMPLE"))
        log(INFO, "retention.applied", **deleted,
            duration_ms=round((time.perf_counter() - started) * 1000))
        return jsonify(deleted=deleted)


def attention(metrics, caps, budget):
    """The few things an administrator should act on, most urgent first."""
    items = []
    month = metrics["month_cost_usd"]
    if budget and month >= 0.8 * budget:
        items.append({"level": "high", "text":
                      f"Estimated AI spend this month is ${month:.2f}, {month / budget:.0%} of the "
                      f"${budget:g} hard limit. At the limit every review fails until next month: "
                      "raise the limit in the OpenAI project or lower the daily caps."})
    for key, label in (("screenshots", "screenshot reviews"), ("reviews", "reviews"),
                       ("research", "visual researches")):
        cap, used = caps.get(key) or 0, metrics["today"][key]
        if cap and used >= 0.8 * cap:
            items.append({"level": "medium", "text":
                          f"Today's {label}: {used} of the global cap of {cap}. Visitors are "
                          "refused once it is reached (resets at midnight UTC)."})
    activity = metrics["activity"]
    finished, errors = activity["finished"], activity["errors"]
    if finished >= 5 and errors / finished > 0.05:
        top = metrics["errors"][0]["error_type"] if metrics["errors"] else "unknown"
        items.append({"level": "high", "text":
                      f"{errors / finished:.0%} of requests failed ({errors} of {finished}); most "
                      f"often {top}. Search the logs for review.failed and visual_research.failed."})
    if activity["p95_ms"] and activity["p95_ms"] > 45000:
        items.append({"level": "medium", "text":
                      f"Slow reviews: 95% finish within {activity['p95_ms'] / 1000:.0f} s. Check "
                      "OpenAI latency and the node timings in the request logs."})
    if not activity["reviews"]:
        items.append({"level": "info", "text": "No reviews in this period."})
    return items

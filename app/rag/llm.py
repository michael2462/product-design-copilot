"""The only place the app talks to the OpenAI chat API.

Two entry points:

    text(client, system=..., data=...)                 -> str
    structured(client, name=..., schema=..., ...)       -> dict

`structured` uses OpenAI Structured Outputs (response_format json_schema with
strict=True). The API then guarantees that the reply parses and matches the schema,
which removes a class of failures the original code had: it asked for json_object,
parsed by hand, and a malformed or missing boolean raised and turned a finished
review into an HTTP 500.

Both entry points send the payload as a JSON user message, so model-facing content
is always clearly data, never instructions. Pass images=[(data_url, detail)] to attach
a screenshot to that message (vision input; detail is "low", "high" or "auto"). Both raise LLMError when the model
refuses, stops early (finish_reason != "stop") or returns nothing, so a truncated
answer can never be mistaken for a complete one. Every call is recorded in the
per-request metrics (app/observability.py).
"""

from __future__ import annotations

import json
import time

from app import config
from app.observability import record_llm_call


class LLMError(RuntimeError):
    """The model returned something unusable (refusal, truncation, empty, bad JSON)."""


BUDGET_ERROR_CODES = {"project_spend_limit_exceeded", "organization_spend_limit_exceeded",
                      "insufficient_quota"}


def is_budget_error(exc):
    """OpenAI refused because a spend limit (project or key) or the prepaid balance is
    used up (HTTP 429)."""
    code = getattr(exc, "code", None)
    return isinstance(code, str) and (code in BUDGET_ERROR_CODES or "spend_limit" in code)


def _user_content(data, images):
    payload = json.dumps(data, ensure_ascii=False)
    if not images:
        return payload
    return [{"type": "text", "text": payload}] + [
        {"type": "image_url", "image_url": {"url": url, "detail": detail}}
        for url, detail in images]


def _complete(client, system, data, *, max_tokens, temperature, response_format=None,
              images=None):
    model = config.chat_model()
    options = {"response_format": response_format} if response_format else {}
    start = time.perf_counter()
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "system", "content": system},
                  {"role": "user", "content": _user_content(data, images)}],
        temperature=temperature, max_tokens=max_tokens, **options,
    )
    record_llm_call("chat", model, getattr(response, "usage", None), time.perf_counter() - start)
    choice = response.choices[0]
    if getattr(choice.message, "refusal", None):
        raise LLMError("Model refused the request")
    if choice.finish_reason != "stop" or not choice.message.content:
        raise LLMError("Model returned an incomplete or empty response")
    return choice.message.content.strip()


def text(client, *, system, data, max_tokens=1600, temperature=0.2, images=None):
    return _complete(client, system, data, max_tokens=max_tokens, temperature=temperature,
                     images=images)


def structured(client, *, name, schema, system, data, max_tokens=600, temperature=0.0,
               images=None):
    """Return a dict that matches `schema` (strict JSON Schema, all fields required)."""
    content = _complete(
        client, system, data, max_tokens=max_tokens, temperature=temperature, images=images,
        response_format={"type": "json_schema",
                         "json_schema": {"name": name, "strict": True, "schema": schema}})
    try:
        result = json.loads(content)
    except json.JSONDecodeError as exc:
        raise LLMError("Model returned invalid JSON") from exc
    # Strict mode guarantees this; the check keeps fakes and future SDK changes honest.
    missing = [key for key in schema["required"] if key not in result]
    if not isinstance(result, dict) or missing:
        raise LLMError("Structured output is missing required fields")
    return result

"""Structured logging and per-request metrics.

Every request gets an id (taken from a well-formed X-Request-ID header or
generated), echoed back in the X-Request-ID response header and attached to every
log line. Log lines are single JSON objects, so they can be grepped locally and
shipped to any log backend unchanged.

LLM usage is accumulated per request in a ContextVar: the OpenAI wrapper calls
record_llm_call() and the request logger reports calls, tokens, latency and an
estimated cost when the request finishes. LangGraph copies the context into the
threads it runs nodes in, so node code needs no plumbing.

Never log request bodies, answers, provider error messages or headers: they can
hold user data or credentials. Log ids, counts, timings and exception class names.
"""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass, field
import json
import logging
import re
import sys
import threading
import time
import uuid

LOGGER_NAME = "pdc"

# USD per 1M tokens: (input, cached input, output). Used for the cost estimate in logs.
PRICES = {
    "gpt-4.1-mini": (0.40, 0.10, 1.60),
    "gpt-4.1": (2.00, 0.50, 8.00),
    "text-embedding-3-small": (0.02, 0.02, 0.0),
}

_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


@dataclass
class RequestMetrics:
    request_id: str
    started: float = field(default_factory=time.perf_counter)
    llm_calls: int = 0
    embedding_calls: int = 0
    prompt_tokens: int = 0
    cached_tokens: int = 0
    completion_tokens: int = 0
    llm_seconds: float = 0.0
    cost_usd: float = 0.0
    nodes: dict = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def as_log_fields(self):
        return {
            "llm_calls": self.llm_calls, "embedding_calls": self.embedding_calls,
            "prompt_tokens": self.prompt_tokens, "cached_tokens": self.cached_tokens,
            "completion_tokens": self.completion_tokens,
            "llm_ms": round(self.llm_seconds * 1000), "cost_usd": round(self.cost_usd, 6),
            "node_ms": {name: round(sec * 1000) for name, sec in self.nodes.items()},
        }


_CURRENT: ContextVar[RequestMetrics | None] = ContextVar("pdc_request_metrics", default=None)


def new_request(header_value=None):
    """Start metrics for a request; returns (metrics, context token)."""
    rid = header_value if header_value and _REQUEST_ID.match(header_value) else uuid.uuid4().hex
    metrics = RequestMetrics(request_id=rid)
    return metrics, _CURRENT.set(metrics)


def end_request(token):
    _CURRENT.reset(token)


def current():
    return _CURRENT.get()


def record_llm_call(kind, model, usage, seconds):
    """Add one OpenAI call to the current request's totals (no-op outside a request)."""
    metrics = _CURRENT.get()
    if metrics is None:
        return
    prompt = getattr(usage, "prompt_tokens", 0) or 0
    details = getattr(usage, "prompt_tokens_details", None)
    cached = getattr(details, "cached_tokens", 0) or 0
    completion = getattr(usage, "completion_tokens", 0) or 0
    price_in, price_cached, price_out = PRICES.get(model, (0.0, 0.0, 0.0))
    cost = ((prompt - cached) * price_in + cached * price_cached + completion * price_out) / 1e6
    with metrics._lock:
        if kind == "embedding":
            metrics.embedding_calls += 1
        else:
            metrics.llm_calls += 1
        metrics.prompt_tokens += prompt
        metrics.cached_tokens += cached
        metrics.completion_tokens += completion
        metrics.llm_seconds += seconds
        metrics.cost_usd += cost


def record_node(name, seconds):
    metrics = _CURRENT.get()
    if metrics is not None:
        with metrics._lock:
            metrics.nodes[name] = metrics.nodes.get(name, 0.0) + seconds


def timed_node(name, fn):
    """Wrap a LangGraph node so its wall-clock time lands in the request metrics."""
    def wrapper(state):
        start = time.perf_counter()
        try:
            return fn(state)
        finally:
            record_node(name, time.perf_counter() - start)
    wrapper.__name__ = name
    return wrapper


class JsonFormatter(logging.Formatter):
    def format(self, record):
        entry = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created)),
            "level": record.levelname.lower(),
            "msg": record.getMessage(),
        }
        metrics = _CURRENT.get()
        if metrics is not None:
            entry["request_id"] = metrics.request_id
        entry.update(getattr(record, "fields", {}) or {})
        return json.dumps(entry, ensure_ascii=False, default=str)


def get_logger():
    logger = logging.getLogger(LOGGER_NAME)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


def log(level, msg, **fields):
    get_logger().log(level, msg, extra={"fields": fields})

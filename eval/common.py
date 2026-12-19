"""Shared helpers for the evaluation harness (eval/*.py).

Nothing here is imported by the application. The harness measures the system from
the outside, so the same scripts can score the baseline commit and the improved code.

* UsageMeter   patches the OpenAI SDK at class level and records every chat and
               embedding call: model, tokens (incl. cached input), latency. Because it
               patches the SDK rather than the app, it works on any version of the app.
* PRICES       USD per 1M tokens, used to turn token counts into cost.
* metrics      Hit@k, recall, MRR and graded nDCG for retrieval.
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
import json
import math
from pathlib import Path
import sys
import threading
import time

ROOT = Path(__file__).resolve().parent.parent
DATASETS = ROOT / "eval" / "datasets"
RESULTS = ROOT / "eval" / "results"
CACHE = ROOT / "eval" / ".cache"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# USD per 1M tokens: (input, cached input, output). Public list prices.
PRICES = {
    "gpt-4.1-mini": (0.40, 0.10, 1.60),
    "gpt-4.1": (2.00, 0.50, 8.00),
    "text-embedding-3-small": (0.02, 0.02, 0.0),
}


def load_jsonl(name):
    with (DATASETS / name).open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def unit_id(source_file):
    """'knowledge-base/05-forms.../05-05-break-....md' -> '05-05'."""
    return Path(str(source_file)).name[:5]


def save_result(name, data):
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / name
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


# --------------------------------------------------------------------------- #
#  Usage metering                                                             #
# --------------------------------------------------------------------------- #


@dataclass
class Call:
    kind: str
    model: str
    prompt_tokens: int
    cached_tokens: int
    completion_tokens: int
    seconds: float


@dataclass
class Usage:
    calls: list[Call] = field(default_factory=list)

    def summary(self):
        chat = [c for c in self.calls if c.kind == "chat"]
        cost = 0.0
        for c in self.calls:
            price_in, price_cached, price_out = PRICES.get(c.model, PRICES["gpt-4.1-mini"])
            uncached = c.prompt_tokens - c.cached_tokens
            cost += (uncached * price_in + c.cached_tokens * price_cached
                     + c.completion_tokens * price_out) / 1_000_000
        return {
            "chat_calls": len(chat),
            "embedding_calls": len(self.calls) - len(chat),
            "prompt_tokens": sum(c.prompt_tokens for c in self.calls),
            "cached_tokens": sum(c.cached_tokens for c in self.calls),
            "completion_tokens": sum(c.completion_tokens for c in self.calls),
            "llm_seconds": round(sum(c.seconds for c in self.calls), 3),
            "cost_usd": round(cost, 6),
        }


_SINK: ContextVar[Usage | None] = ContextVar("usage_sink", default=None)


class UsageMeter:
    """Record OpenAI usage for everything inside `with UsageMeter.track() as usage:`.

    The sink lives in a ContextVar, so concurrent evaluation workers each see only
    their own calls (LangGraph copies the context into the threads it uses).
    """

    _lock = threading.Lock()
    _installed = False

    @classmethod
    def install(cls):
        if cls._installed:
            return
        from openai.resources.chat.completions import completions as chat_mod
        from openai.resources import embeddings as emb_mod

        def wrap(original, kind):
            def wrapper(self, *args, **kwargs):
                start = time.perf_counter()
                response = original(self, *args, **kwargs)
                seconds = time.perf_counter() - start
                usage = getattr(response, "usage", None)
                details = getattr(usage, "prompt_tokens_details", None)
                call = Call(
                    kind=kind, model=str(kwargs.get("model", "?")),
                    prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
                    cached_tokens=getattr(details, "cached_tokens", 0) or 0,
                    completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
                    seconds=seconds,
                )
                sink = _SINK.get()
                if sink is not None:
                    with cls._lock:
                        sink.calls.append(call)
                return response
            return wrapper

        with cls._lock:
            if cls._installed:
                return
            chat_mod.Completions.create = wrap(chat_mod.Completions.create, "chat")
            chat_mod.Completions.parse = wrap(chat_mod.Completions.parse, "chat")
            emb_mod.Embeddings.create = wrap(emb_mod.Embeddings.create, "embedding")
            cls._installed = True

    @classmethod
    @contextmanager
    def track(cls):
        cls.install()
        usage = Usage()
        token = _SINK.set(usage)
        try:
            yield usage
        finally:
            _SINK.reset(token)


# --------------------------------------------------------------------------- #
#  Retrieval metrics                                                          #
# --------------------------------------------------------------------------- #


def retrieval_metrics(ranked_ids, primary, secondary, k=5):
    """Metrics for one query. ranked_ids is the system's ordered top-k unit ids."""
    top = ranked_ids[:k]
    primary, secondary = list(primary), list(secondary)
    gains = {uid: 2 for uid in primary}
    gains.update({uid: 1 for uid in secondary if uid not in gains})
    dcg = sum(gains.get(uid, 0) / math.log2(rank + 2) for rank, uid in enumerate(top))
    ideal = sorted(gains.values(), reverse=True)[:k]
    idcg = sum(g / math.log2(rank + 2) for rank, g in enumerate(ideal))
    first_primary = next((rank for rank, uid in enumerate(top) if uid in primary), None)
    return {
        "hit_at_1": float(bool(top) and top[0] in primary),
        "hit_at_3": float(any(uid in primary for uid in top[:3])),
        "hit_at_5": float(any(uid in primary for uid in top)),
        "primary_recall_at_5": sum(uid in top for uid in primary) / len(primary),
        "mrr": 0.0 if first_primary is None else 1.0 / (first_primary + 1),
        "ndcg_at_5": dcg / idcg if idcg else 0.0,
    }


def mean_metrics(rows):
    keys = rows[0].keys() if rows else []
    return {key: round(sum(r[key] for r in rows) / len(rows), 4) for key in keys}

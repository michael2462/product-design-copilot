"""Offline stand-ins for the OpenAI and Qdrant clients.

FakeOpenAI routes chat calls by the structured-output schema name ("triage",
"ux_review", "verification", "visual_selection"; plain text calls are "generation") to scripted
responses, and records every call so tests can assert call counts and payloads.
FakeQdrant serves rankings keyed by which embedding (query index) was searched.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

from qdrant_client import models

DIM = 1536


def _usage():
    return SimpleNamespace(prompt_tokens=100, completion_tokens=20,
                           prompt_tokens_details=SimpleNamespace(cached_tokens=0))


def completion(content, finish_reason="stop", refusal=None):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content, refusal=refusal),
                                 finish_reason=finish_reason)],
        usage=_usage())


class FakeOpenAI:
    """handlers: {name: value | list | callable(kwargs) | Exception}.

    A list is consumed one item per call (the last item repeats). Dict values are
    sent as JSON. An Exception instance is raised.
    """

    def __init__(self, **handlers):
        self.handlers = handlers
        self.calls = []          # (name, kwargs)
        self.embedding_inputs = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._chat))
        self.embeddings = SimpleNamespace(create=self._embed)

    def names(self):
        return [name for name, _ in self.calls]

    def payload(self, index):
        """The JSON data sent in the user message of call #index."""
        content = self.calls[index][1]["messages"][1]["content"]
        if isinstance(content, list):          # vision call: text part + image parts
            content = content[0]["text"]
        return json.loads(content)

    def images(self, index):
        """[(url, detail)] attached to the user message of call #index."""
        content = self.calls[index][1]["messages"][1]["content"]
        if not isinstance(content, list):
            return []
        return [(part["image_url"]["url"], part["image_url"]["detail"])
                for part in content if part.get("type") == "image_url"]

    def _chat(self, **kwargs):
        fmt = kwargs.get("response_format")
        name = fmt["json_schema"]["name"] if fmt else "generation"
        self.calls.append((name, kwargs))
        handler = self.handlers[name]
        if isinstance(handler, list):
            handler = handler.pop(0) if len(handler) > 1 else handler[0]
        if callable(handler) and not isinstance(handler, type):
            handler = handler(kwargs)
        if isinstance(handler, Exception):
            raise handler
        if isinstance(handler, SimpleNamespace):   # a full completion object
            return handler
        return completion(json.dumps(handler) if isinstance(handler, (dict, list)) else handler)

    def _embed(self, **kwargs):
        inputs = kwargs["input"] if isinstance(kwargs["input"], list) else [kwargs["input"]]
        self.embedding_inputs.append(list(inputs))
        return SimpleNamespace(
            data=[SimpleNamespace(embedding=[float(i + 1)] * DIM) for i in range(len(inputs))],
            usage=SimpleNamespace(prompt_tokens=10, completion_tokens=0, prompt_tokens_details=None))


def unit_point(uid, score=0.5, text="Useful UX guidance.", title=None):
    """A Qdrant point shaped like an ingested knowledge unit; uid like '05-05'."""
    return SimpleNamespace(id=f"pt-{uid}", score=score, payload={
        "title": title or f"Unit {uid}", "category": "05-forms-multistep-flows",
        "applies_to": "forms", "evidence_level": "research-backed",
        "source": [f"Source for {uid}"], "source_url": [f"https://example.org/{uid}"],
        "source_file": f"knowledge-base/05-forms-multistep-flows/{uid}-some-unit.md",
        "text": text,
    })


class FakeQdrant:
    """rankings[i] is returned for a search with the i-th embedded query."""

    def __init__(self, rankings, size=DIM, distance=models.Distance.COSINE):
        self.rankings = rankings
        self.searches = []
        self.collection_checks = 0
        self._vectors = models.VectorParams(size=size, distance=distance)

    def get_collection(self, name):
        self.collection_checks += 1
        return SimpleNamespace(config=SimpleNamespace(params=SimpleNamespace(vectors=self._vectors)))

    def query_points(self, collection_name, query, limit, **kwargs):
        index = int(query[0]) - 1
        self.searches.append({"index": index, "limit": limit, **kwargs})
        return SimpleNamespace(points=list(self.rankings[index])[:limit])

    def count(self, collection_name, exact=True):
        return SimpleNamespace(count=82)

    def close(self):
        pass


def triage(in_scope=True, problem="Users abandon a long signup form.",
           search_query="minimize input, form field count", clarification="",
           override=False, reason="UX question"):
    return {"override_attempt": override, "scope_reason": reason, "in_scope": in_scope,
            "problem": problem, "clarification_question": clarification,
            "search_query": search_query}


def verdict(grounded=True, answers=True, in_scope=True, calibrated=True, claims=None, feedback=""):
    return {"unsupported_claims": claims or [], "grounded": grounded,
            "answers_question": answers, "in_scope": in_scope, "calibrated": calibrated,
            "feedback": feedback}


def finding(title="Too many fields upfront", basis="assumed", priority="high",
            detail="Each extra field adds effort before users see value.",
            recommendation="Ask only for email and password at signup.", citations=("K1",)):
    return {"title": title, "basis": basis, "priority": priority, "detail": detail,
            "recommendation": recommendation, "citations": list(citations)}


def review_doc(summary="Signup asks for too much before users see value; cut it to two fields.",
               based_on="Assuming a consumer web signup with mostly new users.",
               recommendations=(("Cut signup to email and password.", ("K1",)),),
               sections=None):
    """A structured review as the generator returns it (prompts.review_schema)."""
    if sections is None:
        sections = [{"title": "Form length and field effort",
                     "findings": [finding(), finding(title="Optional fields look required",
                                                     priority="medium", citations=("K2",))]}]
    return {"summary": summary, "based_on": based_on,
            "key_recommendations": [{"text": t, "citations": list(c)} for t, c in recommendations],
            "sections": sections}


GOOD_REVIEW = review_doc()

GOOD_ANSWER = ("What seems problematic\n- Assuming a consumer signup, the form asks for too much [K1].\n"
               "Why it matters\n- Extra fields add effort [K2].\n"
               "Suggested improvements\n- Remove optional fields [K1].\n"
               "Relevant sources/principles used\n- [K1] Unit 05-02\n- [K2] Unit 05-04")

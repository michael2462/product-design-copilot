"""LLM wrapper, retrieval and fusion, request metrics."""

import unittest

from app import observability
from app.rag import llm
from app.rag.retrieval import check_collection, format_units, retrieve, rrf_fuse
from qdrant_client import models
from tests.fakes import FakeOpenAI, FakeQdrant, completion, unit_point

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["ok"],
          "properties": {"ok": {"type": "boolean"}}}


class LlmTests(unittest.TestCase):
    def test_structured_uses_strict_json_schema(self):
        client = FakeOpenAI(check={"ok": True})
        self.assertEqual(llm.structured(client, name="check", schema=SCHEMA, system="s",
                                        data={"q": "x"}), {"ok": True})
        fmt = client.calls[0][1]["response_format"]
        self.assertEqual(fmt["type"], "json_schema")
        self.assertTrue(fmt["json_schema"]["strict"])
        self.assertEqual(client.payload(0), {"q": "x"})   # data travels as JSON, not prose

    def test_unusable_responses_raise(self):
        cases = {
            "refusal": completion(None, refusal="I can't help with that"),
            "truncated": completion('{"ok": tr', finish_reason="length"),
            "empty": completion(""),
            "bad json": completion("not json"),
            "missing field": completion('{"other": 1}'),
        }
        for label, response in cases.items():
            with self.subTest(label):
                with self.assertRaises(llm.LLMError):
                    llm.structured(FakeOpenAI(check=response), name="check", schema=SCHEMA,
                                   system="s", data={})

    def test_text_returns_stripped_content(self):
        self.assertEqual(llm.text(FakeOpenAI(generation="  hi  "), system="s", data={}), "hi")

    def test_usage_is_recorded_per_request(self):
        metrics, token = observability.new_request("req-1")
        try:
            llm.text(FakeOpenAI(generation="a"), system="s", data={})
            llm.text(FakeOpenAI(generation="b"), system="s", data={})
        finally:
            observability.end_request(token)
        self.assertEqual(metrics.llm_calls, 2)
        self.assertEqual(metrics.prompt_tokens, 200)
        self.assertGreater(metrics.cost_usd, 0)
        # Outside a request nothing is recorded and nothing breaks.
        llm.text(FakeOpenAI(generation="c"), system="s", data={})


class RetrievalTests(unittest.TestCase):
    def test_rrf_rewards_agreement_and_dedupes(self):
        a, b, c, d = (unit_point(x) for x in ("01-01", "02-02", "03-03", "04-04"))
        fused = rrf_fuse([[a, b, c], [d, b, a]])
        self.assertEqual([p.id for p in fused][:2], [a.id, b.id])   # in both lists
        self.assertEqual(len(fused), 4)

    def test_rrf_ties_keep_literal_question_order(self):
        a, b = unit_point("01-01"), unit_point("02-02")
        self.assertEqual([p.id for p in rrf_fuse([[a], [b]])], [a.id, b.id])

    def test_collection_checked_once_per_client(self):
        qdrant = FakeQdrant([[unit_point("01-01")]])
        client = FakeOpenAI()
        retrieve("q", client, qdrant)
        retrieve("q", client, qdrant)
        self.assertEqual(qdrant.collection_checks, 1)

    def test_wrong_geometry_is_rejected(self):
        for qdrant in (FakeQdrant([[]], size=768), FakeQdrant([[]], distance=models.Distance.DOT)):
            with self.subTest(qdrant=qdrant._vectors):
                with self.assertRaises(ValueError):
                    check_collection(qdrant, models)

    def test_extra_queries_are_deduplicated(self):
        client = FakeOpenAI()
        result = retrieve("Signup form", client, FakeQdrant([[unit_point("01-01")]] * 3),
                          search_queries=["", "  signup FORM ", "field count", "field count"])
        self.assertEqual(result.queries, ["Signup form", "field count"])
        self.assertEqual(client.embedding_inputs, [["Signup form", "field count"]])

    def test_invalid_embedding_is_rejected(self):
        client = FakeOpenAI()
        client.embeddings.create = lambda **kw: type("R", (), {
            "data": [type("E", (), {"embedding": [float("nan")] * 1536})()], "usage": None})()
        with self.assertRaises(ValueError):
            retrieve("q", client, FakeQdrant([[unit_point("01-01")]]))

    def test_units_are_labelled_and_attributed(self):
        units = format_units([unit_point("05-05", 0.61234), unit_point("06-01")])
        self.assertEqual([u["label"] for u in units], ["K1", "K2"])
        self.assertEqual(units[0]["id"], "05-05")
        self.assertEqual(units[0]["score"], 0.6123)
        self.assertEqual(units[0]["source_url"], ["https://example.org/05-05"])

    def test_unit_without_text_is_rejected(self):
        with self.assertRaises(ValueError):
            format_units([unit_point("01-01", text="   ")])


if __name__ == "__main__":
    unittest.main()

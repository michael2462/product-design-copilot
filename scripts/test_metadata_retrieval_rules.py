"""Offline checks: python -m unittest scripts.test_metadata_retrieval_rules -v

Keyword hint rules (still reported in /review metadata) and the retrieval property
the old metadata merge was built to guarantee: the strongest hit for the literal
question is never lost. The filter/bonus merge itself was removed after measurement
(docs/ENGINEERING_REPORT.md); fusion with the triage retrieval query replaced it.
"""

import unittest

from app.graph.retrieval_metadata import detect_metadata
from app.rag.retrieval import retrieve
from tests.fakes import FakeOpenAI, FakeQdrant, unit_point


class MetadataRulesTests(unittest.TestCase):
    def test_ambiguous_context_stays_broad(self):
        self.assertIsNone(detect_metadata("Accessible AI dashboard")["detected_category"])
        self.assertIsNone(detect_metadata("desktop and mobile flow")["detected_platform"])
        self.assertEqual(detect_metadata("AI assistant gives uncertain answers")["detected_category"],
                         "human-ai-interaction")
        self.assertEqual(detect_metadata("My iOS signup flow")["detected_platform"], "mobile")

    def test_fusion_preserves_strongest_literal_match(self):
        literal = [unit_point(f"05-0{i}", 0.8 - i * 0.01) for i in range(1, 6)]
        rewrite = [unit_point(f"03-0{i}", 0.7) for i in range(1, 6)]
        result = retrieve("mobile signup", FakeOpenAI(), FakeQdrant([literal, rewrite]),
                          search_queries=["progressive disclosure"])
        ids = [u["id"] for u in result.units]
        self.assertEqual(ids[0], "05-01")
        self.assertEqual(len(ids), 5)
        self.assertIn("03-01", ids)

    def test_one_embedding_call_for_all_queries(self):
        client = FakeOpenAI()
        retrieve("q", client, FakeQdrant([[unit_point("01-01")]] * 2), search_queries=["r"])
        self.assertEqual(len(client.embedding_inputs), 1)


if __name__ == "__main__":
    unittest.main()

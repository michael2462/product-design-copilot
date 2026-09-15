"""Offline checks: python -m unittest scripts.test_metadata_retrieval_rules -v"""

from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from qdrant_client import models
from app.graph.retrieval_metadata import detect_metadata, merge_candidates
from scripts.test_retrieval import DIMENSIONS, retrieve_units


def point(number, score, applies="all products", evidence="research-backed"):
    return SimpleNamespace(id=number, score=score, payload={
        "text": "Useful UX guidance", "applies_to": applies,
        "category": "05-forms-multistep-flows", "evidence_level": evidence})


class MetadataRulesTests(unittest.TestCase):
    def test_ambiguous_context_stays_broad(self):
        self.assertIsNone(detect_metadata("Accessible AI dashboard")["detected_category"])
        self.assertIsNone(detect_metadata("desktop and mobile flow")["detected_platform"])
        self.assertEqual(detect_metadata("AI assistant gives uncertain answers")["detected_category"], "human-ai-interaction")

    def test_mobile_preference_preserves_strong_general_match(self):
        broad = [point(i, 0.8 - i * 0.01) for i in range(5)]
        mobile = point(5, 0.759, "mobile apps")
        results, _ = merge_candidates(broad, [mobile], detect_metadata("mobile signup"), 5)
        self.assertIn(mobile, results)
        self.assertIn(broad[0], results)
        self.assertEqual(len(results), 5)

    def test_evidence_never_excludes_more_relevant_item(self):
        broad = [point(0, 0.9, evidence="secondary-reference")]
        broad += [point(i, 0.8 - i * 0.01) for i in range(1, 5)]
        results, _ = merge_candidates(broad, [], detect_metadata("mobile signup"), 5)
        self.assertEqual(results[0].id, 0)

    def test_empty_or_irrelevant_filter_falls_back(self):
        for filtered in ([], [point(99, 0.1, "mobile apps")]):
            with self.subTest(filtered=bool(filtered)):
                client, qdrant = Mock(), Mock()
                qdrant.get_collection.return_value.config.params.vectors = models.VectorParams(
                    size=DIMENSIONS, distance=models.Distance.COSINE)
                client.embeddings.create.return_value.data = [SimpleNamespace(embedding=[0.1] * DIMENSIONS)]
                broad = [point(i, 0.8 - i * 0.01) for i in range(5)]
                qdrant.query_points.side_effect = [SimpleNamespace(points=broad), SimpleNamespace(points=filtered)]
                debug = {}
                results = retrieve_units("mobile signup", client, qdrant, models,
                                         metadata_context=detect_metadata("mobile signup"), debug=debug)
                self.assertEqual(results, broad)
                self.assertTrue(debug["retrieval_fallback_used"])
                self.assertEqual(client.embeddings.create.call_count, 1)
                self.assertIsNotNone(qdrant.query_points.call_args.kwargs["query_filter"])


if __name__ == "__main__":
    unittest.main()

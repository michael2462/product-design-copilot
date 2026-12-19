"""UX Score: rubric normalization, the overall score, consistency checks, and how the
graph asks for and enforces it (app/graph/score.py)."""

import unittest

from app.graph import score
from app.graph.product_design_graph import build_graph, initial_state
from app.rag.prompts import TRIAGE_FOLLOWUP, VERIFY_FOLLOWUP, VERIFY_SCORE
from tests.fakes import (FakeOpenAI, FakeQdrant, assessment, dim, review_doc, scored_review,
                         triage, unit_point, verdict)

UNITS = [unit_point(f"05-0{i}", 0.6 - i * 0.01) for i in range(1, 6)]
IMAGE = "data:image/png;base64,iVBORw0KGgo="
HISTORY = {"screen_description": "A signup form with seven fields.",
           "earlier_review": {"summary": "Too many fields.", "points": []},
           "recent_turns": [{"question": "Review this", "answer": "Too many fields."}]}


def graph_run(client, query="", image=IMAGE, history=None):
    return build_graph(client, FakeQdrant([UNITS, UNITS])).invoke(initial_state(query, image, history))


class RubricTests(unittest.TestCase):
    def test_overall_is_the_mean_rounded_to_half_stars(self):
        result = score.normalize_assessment(assessment(2, 4, 3, 0, 4))   # mean 3.25
        self.assertEqual((result["overall"], result["band"], result["assessed"]), (3.5, "Good", 4))
        self.assertIsNone(result["withheld_reason"])
        self.assertEqual(score.normalize_assessment(assessment(5, 5, 4, 0, 4))["overall"], 4.5)
        self.assertEqual(score.normalize_assessment(assessment(1, 2, 1, 0, 2))["band"],
                         "Significant problems")

    def test_too_few_assessed_dimensions_means_no_overall_score(self):
        result = score.normalize_assessment(assessment(3, 4, 0, 0, 0))
        self.assertIsNone(result["overall"])
        self.assertIn("Only 2 of 5", result["withheld_reason"])
        self.assertEqual(len(result["dimensions"]), 5)   # the breakdown is still shown

    def test_assessed_without_visible_evidence_is_downgraded(self):
        raw = assessment()
        raw["clarity"]["factors"] = []
        clarity = score.normalize_assessment(raw)["dimensions"][0]
        self.assertEqual((clarity["status"], clarity["score"]), ("not_assessed", None))
        self.assertIn("Not enough visible evidence", clarity["note"])

    def test_not_assessed_carries_no_score_or_factors(self):
        nav = score.normalize_assessment(assessment())["dimensions"][3]
        self.assertEqual((nav["status"], nav["score"], nav["factors"], nav["confidence"]),
                         ("not_assessed", None, [], None))

    def test_missing_or_malformed_assessment_scores_nothing(self):
        result = score.normalize_assessment({"clarity": "great"})
        self.assertEqual(result["assessed"], 0)
        self.assertIsNone(result["overall"])

    def test_consistency_checks(self):
        review = {"sections": [{"points": [
            {"dimension": "clarity", "basis": "observed", "priority": "high"}]}]}
        def problems(**dims):
            return score.consistency_problems(score.normalize_assessment(assessment(**dims)), review)
        self.assertEqual(problems(clarity=2, accessibility=3), [])
        self.assertTrue(any("high-priority visible problem" in p for p in problems(clarity=4)))
        self.assertEqual(problems(clarity=2, hierarchy=2), [])   # one point may cover two areas

    def test_score_is_set_by_the_worst_problem(self):
        raw = assessment()
        raw["clarity"]["factors"] = [
            {"effect": "positive", "severity": "none", "text": "The heading names the task."},
            {"effect": "negative", "severity": "friction", "text": "Nine fields are shown at once."},
            {"effect": "negative", "severity": "errors", "text": "Labels are placeholders only."}]
        clarity = score.normalize_assessment(raw)["dimensions"][0]
        self.assertEqual(clarity["score"], 2)
        self.assertEqual([f["severity"] for f in clarity["factors"]], [None, "friction", "errors"])
        raw["clarity"]["factors"] = raw["clarity"]["factors"][:1]          # strengths only
        self.assertEqual(score.normalize_assessment(raw)["dimensions"][0]["score"], 5)
        raw["clarity"]["factors"] = [{"effect": "negative", "severity": "none", "text": "Odd."}]
        self.assertEqual(score.normalize_assessment(raw)["dimensions"][0]["score"], 4)   # mildest
        raw["clarity"]["score"] = 1                                         # a model number is ignored
        self.assertEqual(score.normalize_assessment(raw)["dimensions"][0]["score"], 4)

    def test_a_problem_worded_as_uncertain_counts_as_minor(self):
        raw = assessment()
        raw["accessibility"]["factors"] = [{"effect": "negative", "severity": "errors",
                                            "text": "The error text contrast may be insufficient."}]
        dims = score.normalize_assessment(raw)["dimensions"]
        self.assertEqual((dims[2]["score"], dims[2]["factors"][0]["severity"]), (4, "minor"))
        self.assertEqual(dims[0]["score"], 2)    # a definite problem keeps its severity

    def test_score_text_shows_each_problems_severity(self):
        text = score.render_text(score.normalize_assessment(assessment()))
        self.assertIn("- Clarity and content: 2/5 (high confidence). - (likely to cause errors)", text)

    def test_rubric_names_existing_knowledge_units(self):
        from pathlib import Path
        ids = {p.name[:5] for p in Path("knowledge-base").rglob("*.md")}
        for dimension in score.DIMENSIONS:
            self.assertTrue(set(dimension["kb"]) <= ids, dimension["id"])


class ScoringGraphTests(unittest.TestCase):
    def test_first_screenshot_review_asks_for_score_at_temperature_zero(self):
        client = FakeOpenAI(triage=triage(), ux_review=scored_review(), verification=verdict())
        state = graph_run(client)
        call = client.calls[1][1]
        schema = call["response_format"]["json_schema"]["schema"]
        self.assertEqual(schema["required"], ["summary", "based_on", "screen_description",
                                              "sections", "assessment"])
        self.assertEqual(call["temperature"], 0.0)
        self.assertIn("UX Score", call["messages"][0]["content"])
        self.assertTrue(state["validated"])
        self.assertEqual(state["review"]["assessment"]["overall"], 3.5)
        self.assertIn(VERIFY_SCORE.strip()[:40], client.calls[2][1]["messages"][0]["content"])
        self.assertIn("UX Score (AI heuristic estimate): 3.5 / 5", client.payload(2)["answer"])

    def test_text_review_is_never_scored(self):
        client = FakeOpenAI(triage=triage(), ux_review=review_doc(), verification=verdict())
        state = graph_run(client, query="Our signup is long", image=None)
        schema = client.calls[1][1]["response_format"]["json_schema"]["schema"]
        self.assertNotIn("assessment", schema["properties"])
        self.assertNotIn("assessment", state["review"])

    def test_inconsistent_score_is_sent_back_and_fixed(self):
        bad = scored_review(assessment_doc=assessment(clarity=5))   # high clarity problem shown
        client = FakeOpenAI(triage=triage(), ux_review=[bad, scored_review()], verification=verdict())
        state = graph_run(client)
        self.assertEqual(client.names(), ["triage", "ux_review", "ux_review", "verification"])
        self.assertIn("Clarity and content has no problem rated worse than minor",
                      client.payload(2)["revision_feedback"])
        self.assertTrue(state["validated"])


class FollowUpGraphTests(unittest.TestCase):
    def test_every_call_sees_the_conversation_and_answers_are_short(self):
        client = FakeOpenAI(triage=triage(), ux_review=review_doc(), verification=verdict())
        state = graph_run(client, query="What about point 1 on mobile?", image=None, history=HISTORY)
        self.assertTrue(all(client.payload(i)["conversation"] == HISTORY for i in range(3)))
        self.assertTrue(client.calls[0][1]["messages"][0]["content"].endswith(TRIAGE_FOLLOWUP))
        self.assertIn(VERIFY_FOLLOWUP.strip()[:40], client.calls[2][1]["messages"][0]["content"])
        schema = client.calls[1][1]["response_format"]["json_schema"]["schema"]
        sections = schema["properties"]["sections"]
        point = sections["items"]["properties"]["points"]["items"]
        self.assertEqual((sections["maxItems"], sections["items"]["properties"]["points"]["maxItems"]), (2, 3))
        self.assertEqual(point["properties"]["basis"]["enum"], ["reported", "context", "assumed"])
        self.assertNotIn("assessment", schema["properties"])
        self.assertFalse(state["scoring"])

    def test_follow_up_with_reattached_screenshot_can_observe_but_is_not_rescored(self):
        client = FakeOpenAI(triage=triage(), ux_review=review_doc(), verification=verdict())
        graph_run(client, query="Is the button better now?", history=HISTORY)
        schema = client.calls[1][1]["response_format"]["json_schema"]["schema"]
        bases = schema["properties"]["sections"]["items"]["properties"]["points"]["items"][
            "properties"]["basis"]["enum"]
        self.assertEqual(bases, ["observed", "reported", "context", "assumed"])
        self.assertNotIn("assessment", schema["properties"])

    def test_single_turn_prompts_are_unchanged(self):
        from app.rag.prompts import REVIEW_PROMPT, TRIAGE_PROMPT, VERIFY_PROMPT
        client = FakeOpenAI(triage=triage(), ux_review=review_doc(), verification=verdict())
        graph_run(client, query="Our signup is long", image=None)
        systems = [client.calls[i][1]["messages"][0]["content"] for i in range(3)]
        self.assertEqual(systems, [TRIAGE_PROMPT, REVIEW_PROMPT, VERIFY_PROMPT])
        self.assertNotIn("conversation", client.payload(0))


class ConversationHelperTests(unittest.TestCase):
    def test_history_is_built_from_stored_messages_and_bounded(self):
        from app.conversations import build_history
        completed = {"status": "completed", "review": {"summary": "S" * 2000, "sections": [
            {"points": [{"heading": "H", "basis": "observed", "priority": "high", "body": "B"}]}]},
            "score": score.normalize_assessment(assessment())}
        messages = []
        for i in range(5):
            messages += [{"role": "user", "content": f"q{i}"},
                         {"role": "assistant", "result": completed,
                          "screen_description": "A form." if i == 0 else ""}]
        history = build_history(messages)
        self.assertEqual([t["question"] for t in history["recent_turns"]], ["q2", "q3", "q4"])
        self.assertEqual(history["screen_description"], "A form.")
        self.assertLessEqual(len(history["earlier_review"]["summary"]), 600)
        self.assertEqual(history["earlier_review"]["ux_score"]["dimensions"]["navigation"], "not assessed")

    def test_titles(self):
        from app.conversations import make_title
        self.assertEqual(make_title("  Our   checkout  ", None), "Our checkout")
        self.assertEqual(make_title("", {"review": {"summary": "Too many fields. Cut them."}}),
                         "Too many fields.")
        self.assertEqual(make_title("", None), "Screenshot review")
        self.assertEqual(len(make_title("x" * 300, None)), 80)


if __name__ == "__main__":
    unittest.main()


class NavigationRuleTests(unittest.TestCase):
    def test_no_visible_navigation_means_navigation_is_not_assessed(self):
        raw = assessment(navigation=5)
        raw["navigation_elements"] = []
        nav = score.normalize_assessment(raw)["dimensions"][3]
        self.assertEqual((nav["status"], nav["score"], nav["note"]),
                         ("not_assessed", None, score.NO_NAVIGATION_NOTE))

    def test_visible_navigation_keeps_the_score(self):
        raw = assessment(navigation=4)
        raw["navigation_elements"] = ["step_indicator"]
        self.assertEqual(score.normalize_assessment(raw)["dimensions"][3]["score"], 4)

    def test_schema_asks_for_navigation_elements_first(self):
        schema = score.assessment_schema()
        self.assertEqual(schema["required"][0], "navigation_elements")
        self.assertIn("- \"errors\" = score 2", score.rubric_prompt())
        self.assertNotIn("score", schema["properties"]["clarity"]["properties"])

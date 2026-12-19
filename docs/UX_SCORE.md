# UX Score

A five-star heuristic rating shown with the first review of a screenshot. This
document covers what it measures, how the number is produced, how consistent it is,
and what it can't tell you. The same rubric is published for users at `/ux-score`.

Code: `app/graph/score.py` (rubric, schema, calculation, checks); `app/rag/prompts.py`
(`review_schema(scoring=True)`, `VERIFY_SCORE`); `app/static/app.js` (`scoreCard`);
`eval/score_eval.py` (consistency eval). Rubric version: **1**.

---

## 1. Principles (from the product brief)

Consistency, explainability and honest assessment come before precision:

* Every score can be traced to visible problems in the screenshot.
* An area that the screenshot can't show is **not assessed**, rather than guessed.
* The overall score is calculated by the app, never chosen by the model.
* Scores move in half stars, not decimals.
* The score is labelled as an AI heuristic estimate, not a validated usability
  metric, wherever it appears.

## 2. Dimensions

| Dimension | Looks at | Knowledge-base units |
|---|---|---|
| Clarity and content | labels, button and link wording, headings, instructions, terminology | 02-01, 01-02, 05-01, 08-02 |
| Visual hierarchy and layout | prominence of the primary action, grouping, spacing, alignment, density | 02-02, 03-06, 08-01, 08-04, 01-08 |
| Accessibility (visible aspects) | text contrast and size, target size, colour-only meaning, visible labels | 06-03, 06-02, 06-05, 07-02, 06-07 |
| Navigation and wayfinding | where am I, where can I go, how do I go back | 02-04, 02-03, 02-05, 02-06, 07-03 |
| Interaction design | affordances, states and feedback, error prevention and messages, undo | 03-07, 01-01, 01-05, 05-03, 01-03 |

Keyboard use, focus order and screen-reader support can't be seen in a picture and
are never scored.

## 3. How the number is produced

The scoring is part of the review call that already runs (no extra model call), at
temperature 0.

1. **The model lists evidence, not numbers.** For each dimension it gives 1 to 3
   visible factors:
   * a strength (`positive`), or
   * a problem (`negative`) with a severity: `blocking`, `errors`, `friction` or `minor`.

   Each severity comes with fixed examples taken from the cited knowledge-base units.
   For example, placeholder-only labels count as `errors`, and very light grey text
   counts as `blocking`.
2. **The code derives each dimension's score from its worst problem.** The scale is
   blocking 1, errors 2, friction 3, minor 4, and 5 when no problem was found. These
   are the published anchors:
   * 1: blocks a key task or excludes some users
   * 2: likely to cause errors, mistakes or abandonment
   * 3: noticeable friction
   * 4: minor polish only
   * 5: no visible issues

   Strengths explain a score but never cancel a problem.
3. **Code rules that protect honesty:**
   * An "assessed" dimension with no factors becomes "not assessed".
   * Navigation is assessed only when the model lists a visible navigation element
     (menu, tab bar, sidebar, breadcrumb, back button, step indicator, pagination). A
     single "Sign in" link is not navigation.
   * A problem the model words as uncertain ("may be", "could be", "seems to") counts as
     `minor` at most, so speculation can't pull a score down.
4. **Overall score:** the mean of the assessed dimensions, rounded to the nearest half
   star. There is none when fewer than 3 dimensions could be assessed. The bands are
   Strong (4.5 and above), Good (3.5), Needs work (2.5) and Significant problems
   (below 2.5).
5. **Consistency check against the review:** a dimension rated 4 or 5 while the review
   lists a high-priority visible problem in it goes back to the generator as revision
   feedback, the same way an invalid citation does.
6. **Verification:** the verifier checks that every factor is visible in the
   screenshot. If the review as a whole can't be verified, **no score is shown**.

### Why classification instead of a 1–5 rating

The first version asked the model for a score per dimension, with anchors and
calibration examples. On the eval screens it was lenient and unstable:
* the deliberately poor signup form scored 3.5 ("Good")
* a single "Sign in" link earned navigation 5/5
* the same dialog drew accessibility scores of 5, 3 and 4

Asking the model to *classify one concrete problem* is far more repeatable than asking
for a holistic number, and the user can see which problem set the score.

## 4. Consistency: measured

`python eval/score_eval.py --runs 4 --out eval/results/score_consistency.json` reviews
four synthetic screens (`eval/datasets/screens/`) four times each through the full
graph, with retrieval and verification. Final run, 2026-12-19, gpt-4.1-mini:

| Screen | Built to be | Overall per run | Median | Expected | Navigation |
|---|---|---|---|---|---|
| weak_signup | poor | 2.5, 3.0, 2.5, 2.5 | 2.5 | ≤ 3.0 ✔ | not assessed ✔ |
| delete_dialog | poor | 3.5, 3.0, 3.5, 3.0 | 3.25 | ≤ 3.5 ✔ | not assessed ✔ |
| dashboard | mixed | 4.0, 3.5, 4.0, 4.0 | 4.0 | 2.0–4.0 ✔ | assessed |
| clear_signup | good | 3.5, 4.5, 4.0, withheld | 4.0 | ≥ 3.5 ✔ | assessed (step indicator) |

* 15 of 16 runs passed verification and showed a score.
* All 15 shown scores were within **half a star** of their screen's median.
* The order of better and worse screens held in every run.
* Cost: about $0.075 per eval run.

How the rubric got here (same eval, 3 runs per screen unless noted):

| Rubric | Problem seen | Result |
|---|---|---|
| Model picks 1–5 | lenient; navigation scored on dialogs | weak form 3.5, 2 of 4 screens in bounds |
| + navigation-element list | navigation fixed | dialog still 4.0 |
| + severity classification, code-derived score | right order, but speculative problems on the good form | good form 3.0–4.0 |
| + hedged-wording rule | the "1–2 needs its own point" check failed sound reviews (8 of 12 shown) | check removed |
| final (4 runs) | | above |

The removed check required every dimension scored 1 or 2 to have its own high- or
medium-priority point. A review point carries one dimension tag, while one problem
often lowers two dimensions (placeholder-only labels hurt both clarity and
accessibility). So the model couldn't satisfy the check, and good reviews were
withheld.

## 5. Limits (also stated on `/ux-score`)

* The score is a heuristic judgement of one static image. It hasn't been validated
  against usability testing, and it can't see behaviour, real content, performance or
  users.
* **Run-to-run variation of about half a star is normal:** borderline problems are not
  always classified the same way. Treat a half-star difference as noise.
* Contrast is judged by eye from a possibly downscaled image. The model has called
  readable dark red text insufficient. Contrast findings carry medium confidence.
* The eval uses four synthetic screens. It shows stability and ordering, not accuracy
  against expert ratings. Extending it with real screenshots that have expert scores
  is the obvious next step.

## 6. Changing the rubric

1. Edit `DIMENSIONS`, `ANCHORS`, `SEVERITY_EXAMPLES` or the rules in `app/graph/score.py`.
   The `/ux-score` page renders from the same constants.
2. Increase `RUBRIC_VERSION`. Every stored score records the version it was made
   with.
3. Run `python -m unittest tests.test_score` and the consistency eval. Compare medians
   and spread with `eval/results/score_consistency.json` before shipping.

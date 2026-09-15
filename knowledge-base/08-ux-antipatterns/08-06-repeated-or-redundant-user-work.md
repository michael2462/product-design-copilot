---
id: "08-06-repeated-or-redundant-user-work"
title: "Repeated or Redundant User Work"
category: "08-ux-antipatterns"
applies_to: "forms, workflows, enterprise systems"
tags: ["anti-pattern", "redundant-entry", "state"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-standard"
---
## Principle
Do not ask users to re-enter, reselect, or manually repeat information the system already knows unless there is a valid reason.

## Why it matters
Redundant work increases time, error risk, and frustration.

## Look for
- Same data entered multiple times
- Filters reset after viewing detail
- Users rebuild the same view every session

## Review questions
- Does the system already know this?
- Can state be safely preserved?

## Possible improvements
- Carry forward data
- Preserve useful state
- Support saved views for recurring work
- Prepopulate safely

## Context and exceptions
Sensitive or rapidly changing data may need reconfirmation. Make the reason visible.

## Sources
- GOV.UK Design System - Question Pages (primary): https://design-system.service.gov.uk/patterns/question-pages/
- W3C - WCAG 2.2 Quick Reference (primary): https://www.w3.org/WAI/WCAG22/quickref/

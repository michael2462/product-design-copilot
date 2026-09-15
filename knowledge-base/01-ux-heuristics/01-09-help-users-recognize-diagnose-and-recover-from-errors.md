---
id: "01-09-help-users-recognize-diagnose-and-recover-from-errors"
title: "Help Users Recognize, Diagnose, and Recover from Errors"
category: "01-ux-heuristics"
applies_to: "forms and systems with failures"
tags: ["errors", "recovery", "error-message"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
Error feedback should identify what went wrong, where it happened, and what the user can do next.

## Why it matters
Vague errors force users to debug the system themselves.

## Look for
- Generic error codes
- Messages far from the problem
- No recovery action
- Input cleared after an error

## Review questions
- Can the user identify the exact problem?
- Does the message explain how to fix it?

## Possible improvements
- Use plain-language specific errors
- Place field errors near fields
- Preserve valid input
- Offer a direct recovery action

## Context and exceptions
Simple issues can use concise messages. High-impact failures need more context.

## Sources
- Nielsen Norman Group - 10 Usability Heuristics (primary): https://www.nngroup.com/articles/ten-usability-heuristics/
- GOV.UK Design System - Validation (primary): https://design-system.service.gov.uk/patterns/validation/

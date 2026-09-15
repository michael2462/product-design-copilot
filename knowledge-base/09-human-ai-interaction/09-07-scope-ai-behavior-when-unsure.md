---
id: "09-07-scope-ai-behavior-when-unsure"
title: "Scope AI Behavior When Unsure"
category: "09-human-ai-interaction"
applies_to: "AI automation, assistants"
tags: ["ai", "uncertainty", "clarification"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "research-backed"
---
## Principle
When the system lacks enough confidence or context, reduce the scope of action, ask for clarification, or defer to the user.

## Why it matters
Acting broadly under uncertainty can turn a small prediction error into a large user-impacting error.

## Look for
- AI performs irreversible action from ambiguous input
- Assistant guesses missing critical parameters
- Low-confidence prediction treated as final

## Review questions
- What happens when the system is unsure?
- Can it ask one focused question?

## Possible improvements
- Ask for clarification
- Suggest instead of execute when risk is high
- Limit action scope
- Require confirmation for consequential uncertain actions

## Context and exceptions
Repeated clarification becomes frustrating. Ask only for information that materially changes the outcome.

## Sources
- Microsoft HAX - Human-AI Interaction Guidelines (research): https://www.microsoft.com/en-us/haxtoolkit/ai-guidelines/

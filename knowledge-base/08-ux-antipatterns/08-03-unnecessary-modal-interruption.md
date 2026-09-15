---
id: "08-03-unnecessary-modal-interruption"
title: "Unnecessary Modal Interruption"
category: "08-ux-antipatterns"
applies_to: "web and app interfaces"
tags: ["anti-pattern", "modal", "interruption"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
Do not interrupt the user's flow with a modal when the information or choice can be handled inline or after the current task.

## Why it matters
Frequent interruptions fragment attention and create dismissal work.

## Look for
- Newsletter prompt before value is delivered
- Confirmation for harmless reversible actions
- Nested dialogs

## Review questions
- Does the user need to decide this now?
- Could this be deferred or handled inline?

## Possible improvements
- Move nonurgent prompts later
- Use inline disclosure
- Use undo for low-risk reversible actions

## Context and exceptions
Critical safety, privacy, or irreversible decisions can justify interruption.

## Sources
- Google Material Design 3 - Dialogs (primary): https://m3.material.io/components/dialogs/overview
- Nielsen Norman Group - 10 Usability Heuristics (primary): https://www.nngroup.com/articles/ten-usability-heuristics/

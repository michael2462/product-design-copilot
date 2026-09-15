---
id: "04-02-dialogs-and-interruptions"
title: "Dialogs and Interruptions"
category: "04-common-ux-patterns"
applies_to: "web and app interfaces"
tags: ["dialog", "modal", "interruption"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
Use dialogs for focused decisions or information that genuinely needs to interrupt the current context, not as a default container for ordinary content.

## Why it matters
Interruptions compete with the user's current goal and can hide surrounding context.

## Look for
- Routine content opened in modal dialogs
- Nested dialogs
- Long workflows squeezed into small overlays

## Review questions
- Does this require attention before the user can continue?
- Would inline or full-page content preserve context better?

## Possible improvements
- Reserve dialogs for focused decisions
- Keep dialog scope narrow
- Provide clear primary and secondary actions
- Use full pages or panels for longer workflows

## Context and exceptions
Dialogs are appropriate for short self-contained actions and high-impact confirmations.

## Sources
- Google Material Design 3 - Dialogs (primary): https://m3.material.io/components/dialogs/overview
- GOV.UK Design System - Patterns (primary): https://design-system.service.gov.uk/patterns/

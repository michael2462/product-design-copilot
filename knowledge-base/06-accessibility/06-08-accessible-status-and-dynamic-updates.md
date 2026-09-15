---
id: "06-08-accessible-status-and-dynamic-updates"
title: "Accessible Status and Dynamic Updates"
category: "06-accessibility"
applies_to: "async interfaces, notifications, AI outputs"
tags: ["accessibility", "status", "dynamic-content"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-standard"
---
## Principle
Important dynamic status changes should be perceivable without forcing users to hunt for them or unexpectedly moving focus.

## Why it matters
Visual-only updates can be missed, while aggressive focus changes can be disruptive.

## Look for
- Toast visible only visually
- Background process completes silently
- Live region announces excessive low-value changes

## Review questions
- Does the user need to know this update happened?
- Can assistive technology perceive it?

## Possible improvements
- Use appropriate status semantics
- Keep focus stable unless relocation is needed
- Keep important status persistent
- Avoid noisy announcements

## Context and exceptions
Not every minor state change needs an announcement. Prioritize task-relevant updates.

## Sources
- W3C - WCAG 2.2 Quick Reference (primary): https://www.w3.org/WAI/WCAG22/quickref/

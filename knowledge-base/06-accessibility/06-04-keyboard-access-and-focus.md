---
id: "06-04-keyboard-access-and-focus"
title: "Keyboard Access and Focus"
category: "06-accessibility"
applies_to: "web apps, complex controls"
tags: ["accessibility", "keyboard", "focus"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-standard"
---
## Principle
All essential functionality should be operable without a pointer, with logical focus order and a visible, unobscured focus indicator.

## Why it matters
Keyboard access is essential for many users and also benefits power users.

## Look for
- Clickable elements unreachable by keyboard
- Focus jumps unpredictably
- Modal opens without focus management
- Sticky UI covers focused controls

## Review questions
- Can the task be completed with keyboard only?
- Does focus follow a logical order?

## Possible improvements
- Use semantic controls
- Preserve logical tab order
- Manage focus for dialogs
- Keep focus visible
- Avoid keyboard traps

## Context and exceptions
Custom widgets should follow established ARIA keyboard patterns.

## Sources
- W3C - WCAG 2.2 Quick Reference (primary): https://www.w3.org/WAI/WCAG22/quickref/
- W3C - ARIA Authoring Practices Guide (primary): https://www.w3.org/WAI/ARIA/apg/patterns/

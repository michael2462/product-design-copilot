---
id: "07-06-avoid-unnecessary-time-pressure-and-auto-dismiss"
title: "Avoid Unnecessary Time Pressure and Auto-Dismiss"
category: "07-mobile-web-conventions"
applies_to: "mobile and web interfaces"
tags: ["timing", "auto-dismiss", "accessibility"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-standard"
---
## Principle
Do not make important information or actions disappear on short timers when users may need more time to perceive or act.

## Why it matters
Processing speed, motor ability, distraction, and assistive technology can all increase the time needed.

## Look for
- Important toast disappears quickly
- Modal auto-closes during a task
- Critical instructions are transient

## Review questions
- Is the time limit intrinsic to the task?
- Can users pause, extend, or dismiss explicitly?

## Possible improvements
- Keep important status persistent
- Allow explicit dismissal
- Offer pause or extension when timing is required

## Context and exceptions
Some real-time tasks genuinely depend on timing. Make the constraint visible and offer accommodation where feasible.

## Sources
- W3C - WCAG 2.2 Quick Reference (primary): https://www.w3.org/WAI/WCAG22/quickref/
- Apple HIG - Accessibility (primary): https://developer.apple.com/design/human-interface-guidelines/accessibility

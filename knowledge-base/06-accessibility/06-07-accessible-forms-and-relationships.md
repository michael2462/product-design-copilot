---
id: "06-07-accessible-forms-and-relationships"
title: "Accessible Forms and Relationships"
category: "06-accessibility"
applies_to: "forms"
tags: ["accessibility", "forms", "semantics"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-standard"
---
## Principle
Labels, instructions, groups, and error relationships should be visually clear and programmatically associated with the relevant controls.

## Why it matters
Visual proximity alone may not communicate relationships to assistive technology.

## Look for
- Visual labels are not programmatically associated
- Radio groups have no group label
- Error text is not connected to the input
- Custom controls have missing state

## Review questions
- Can assistive tech identify the control and its label?
- Are group relationships and errors communicated?

## Possible improvements
- Use native semantic controls where possible
- Associate labels and descriptions
- Group related options semantically
- Expose name, role, value, and state

## Context and exceptions
ARIA should supplement semantics, not replace native elements when a native control fits.

## Sources
- W3C - WCAG 2.2 Quick Reference (primary): https://www.w3.org/WAI/WCAG22/quickref/
- W3C - ARIA Authoring Practices Guide (primary): https://www.w3.org/WAI/ARIA/apg/patterns/

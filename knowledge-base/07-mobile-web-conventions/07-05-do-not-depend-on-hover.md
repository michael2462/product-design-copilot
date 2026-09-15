---
id: "07-05-do-not-depend-on-hover"
title: "Do Not Depend on Hover"
category: "07-mobile-web-conventions"
applies_to: "responsive web, touch devices"
tags: ["hover", "touch", "responsive"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-standard"
---
## Principle
Critical information and essential actions should not require hover because many input methods do not provide persistent hover.

## Why it matters
Touch and keyboard users can miss controls that only appear on pointer hover.

## Look for
- Primary action visible only on row hover
- Tooltip is the only label
- Hover menu has no keyboard or touch equivalent

## Review questions
- Can the task be completed on touch?
- Can focus reveal equivalent information?

## Possible improvements
- Keep critical actions visible or accessible through a clear menu
- Pair hover with focus
- Use persistent labels for essential meaning

## Context and exceptions
Hover can still enhance pointer experiences when an equivalent path exists.

## Sources
- W3C - WCAG 2.2 Quick Reference (primary): https://www.w3.org/WAI/WCAG22/quickref/
- Apple HIG - Accessibility (primary): https://developer.apple.com/design/human-interface-guidelines/accessibility

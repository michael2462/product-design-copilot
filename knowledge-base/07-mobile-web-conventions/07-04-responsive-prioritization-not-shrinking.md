---
id: "07-04-responsive-prioritization-not-shrinking"
title: "Responsive Prioritization, Not Shrinking"
category: "07-mobile-web-conventions"
applies_to: "responsive web and apps"
tags: ["responsive", "mobile", "priority"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
On smaller screens, preserve the task and most important information by reorganizing or disclosing secondary content rather than simply shrinking the desktop layout.

## Why it matters
Small screens reduce simultaneous visibility and increase the cost of scanning dense layouts.

## Look for
- Desktop grid compressed until unreadable
- All table columns forced into narrow width
- Important actions pushed below secondary content

## Review questions
- What information is essential to the mobile task?
- Which details can be moved on demand?

## Possible improvements
- Reorder by task priority
- Use responsive table or card transformations where appropriate
- Move secondary details into drill-down

## Context and exceptions
Some professional workflows are genuinely desktop-first. A reduced mobile scope can be more honest than a compromised full-feature layout.

## Sources
- SAP Fiori - Table Overview (primary): https://experience.sap.com/fiori-design-web/table-overview/
- Apple HIG - Accessibility (primary): https://developer.apple.com/design/human-interface-guidelines/accessibility

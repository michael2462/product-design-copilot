---
id: "06-06-responsive-reflow-and-zoom"
title: "Responsive Reflow and Zoom"
category: "06-accessibility"
applies_to: "responsive web, dashboards"
tags: ["accessibility", "reflow", "responsive"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-standard"
---
## Principle
Content should remain usable when the viewport narrows or text is enlarged without losing essential information.

## Why it matters
Users with low vision often zoom content, and small screens create similar constraints.

## Look for
- Critical columns disappear with no alternative
- Text overlaps when enlarged
- Ordinary content requires two-dimensional scrolling

## Review questions
- What happens at high zoom?
- Can users still access essential information?

## Possible improvements
- Reflow layouts
- Prioritize essential data
- Move secondary details into expandable regions
- Test zoom and browser text resizing

## Context and exceptions
Large data tables may need controlled horizontal scrolling. Preserve orientation and alternatives.

## Sources
- W3C - WCAG 2.2 Quick Reference (primary): https://www.w3.org/WAI/WCAG22/quickref/
- SAP Fiori - Table Overview (primary): https://experience.sap.com/fiori-design-web/table-overview/

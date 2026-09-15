---
id: "11-08-design-data-visualization-for-accessibility"
title: "Design Data Visualization for Accessibility"
category: "11-dashboards-data-visualization"
applies_to: "charts, dashboards"
tags: ["data-viz", "accessibility", "charts"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-standard"
---
## Principle
Ensure important chart information is not available only through color or geometry and provide keyboard, screen-reader, or tabular alternatives where needed.

## Why it matters
Visualization can exclude users when underlying values and relationships are inaccessible.

## Look for
- No textual summary
- Series identified only by color
- Interactive points reachable only by mouse
- Tooltip is the only place exact values appear

## Review questions
- Can users access essential values without relying on vision?
- Are interactions keyboard accessible?

## Possible improvements
- Provide meaningful title and summary
- Offer accessible data table where appropriate
- Use redundant series cues
- Give interactive controls accessible names

## Context and exceptions
An accessible table complements rather than replaces a useful chart.

## Sources
- W3C - WCAG 2.2 Quick Reference (primary): https://www.w3.org/WAI/WCAG22/quickref/
- IBM Carbon - Data Table Accessibility (primary): https://carbondesignsystem.com/components/data-table/accessibility/

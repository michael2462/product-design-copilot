---
id: "11-05-keep-color-assignments-consistent-and-meaningful"
title: "Keep Color Assignments Consistent and Meaningful"
category: "11-dashboards-data-visualization"
applies_to: "dashboards, multi-chart views"
tags: ["data-viz", "color", "consistency"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-standard"
---
## Principle
Use color consistently for the same concept across a dashboard and avoid arbitrary semantic changes between charts.

## Why it matters
Users build a visual mapping between color and meaning. Inconsistency forces repeated interpretation.

## Look for
- Same category changes color across charts
- Red means error in one place and neutral data elsewhere
- Too many saturated colors

## Review questions
- Does a color keep the same meaning across related views?
- Can users distinguish series without color alone?

## Possible improvements
- Create stable series-to-color mapping
- Reserve semantic colors for status
- Use labels or other cues alongside color
- Reduce palette variety

## Context and exceptions
Too many categorical colors may indicate the visualization itself needs restructuring.

## Sources
- IBM Carbon - Dashboards (primary): https://carbondesignsystem.com/data-visualization/dashboards/
- W3C - WCAG 2.2 Quick Reference (primary): https://www.w3.org/WAI/WCAG22/quickref/

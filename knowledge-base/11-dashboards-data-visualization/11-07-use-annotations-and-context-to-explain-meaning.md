---
id: "11-07-use-annotations-and-context-to-explain-meaning"
title: "Use Annotations and Context to Explain Meaning"
category: "11-dashboards-data-visualization"
applies_to: "charts, monitoring dashboards"
tags: ["data-viz", "annotation", "context"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
Provide labels, targets, thresholds, annotations, and units when they help users interpret why a value matters, not only what the value is.

## Why it matters
A number without context can be technically correct but useless for decisions.

## Look for
- KPI has no unit or time range
- Spike shown with no event context
- Target not visible

## Review questions
- What baseline or target makes this meaningful?
- Does the user know the time period and unit?

## Possible improvements
- Show units and time range
- Add targets or reference lines
- Annotate significant events sparingly
- Use descriptive titles

## Context and exceptions
Too many annotations obscure the data. Use them only for decision-relevant context.

## Sources
- IBM Carbon - Dashboards (primary): https://carbondesignsystem.com/data-visualization/dashboards/
- Microsoft Power BI - Dashboard Design Tips (primary): https://learn.microsoft.com/en-us/power-bi/create-reports/service-dashboards-design-tips

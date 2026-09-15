---
id: "11-03-limit-metrics-to-what-supports-the-decision"
title: "Limit Metrics to What Supports the Decision"
category: "11-dashboards-data-visualization"
applies_to: "dashboards"
tags: ["dashboard", "metrics", "clutter"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
Do not include a metric simply because it is available. Every measure should support monitoring, diagnosis, or a likely decision.

## Why it matters
Extra metrics increase scanning cost and weaken the prominence of what matters.

## Look for
- Dashboard mirrors database schema
- Multiple versions of the same KPI
- Tiles added because there is empty space

## Review questions
- What decision or question does this metric support?
- Would removing it harm the task?

## Possible improvements
- Remove low-value metrics
- Move secondary detail into drill-down
- Group related measures
- Use task-specific views when audiences differ

## Context and exceptions
Exploration dashboards can expose more measures, but still need a clear starting point.

## Sources
- IBM Carbon - Dashboards (primary): https://carbondesignsystem.com/data-visualization/dashboards/
- Microsoft Power BI - Dashboard Design Tips (primary): https://learn.microsoft.com/en-us/power-bi/create-reports/service-dashboards-design-tips

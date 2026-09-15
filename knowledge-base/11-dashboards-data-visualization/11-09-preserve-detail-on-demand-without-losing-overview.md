---
id: "11-09-preserve-detail-on-demand-without-losing-overview"
title: "Preserve Detail-on-Demand Without Losing Overview"
category: "11-dashboards-data-visualization"
applies_to: "analytical dashboards"
tags: ["dashboard", "drill-down", "context"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
Let users drill into a subset or record while preserving broader analytical context and a clear path back.

## Why it matters
Exploration breaks down when every drill-down resets filters, selections, or orientation.

## Look for
- Drill-down loses filters
- No clear back path
- Returning resets analytical state

## Review questions
- Can users investigate an anomaly without rebuilding the view?
- Is parent context recoverable?

## Possible improvements
- Preserve filters and selections
- Use contextual drill-down
- Provide a clear return path
- Keep global state stable unless intentionally changed

## Context and exceptions
Deep analysis may warrant a full-page transition. The requirement is continuity of context.

## Sources
- SAP Fiori - Analytical List Page (primary): https://experience.sap.com/fiori-design-web/analytical-list-page/
- IBM Carbon - Dashboards (primary): https://carbondesignsystem.com/data-visualization/dashboards/

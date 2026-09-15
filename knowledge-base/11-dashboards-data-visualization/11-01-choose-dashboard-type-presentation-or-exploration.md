---
id: "11-01-choose-dashboard-type-presentation-or-exploration"
title: "Choose Dashboard Type: Presentation or Exploration"
category: "11-dashboards-data-visualization"
applies_to: "dashboards"
tags: ["dashboard", "presentation", "exploration"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
Decide whether the primary job is to communicate status at a glance or let users explore data, then design interaction depth accordingly.

## Why it matters
Presentation and exploration dashboards have different information and interaction needs.

## Look for
- Static KPI board overloaded with filters
- Exploration tool with no drill-down
- Monitoring dashboard requires many clicks to understand status

## Review questions
- Is the user mainly monitoring or investigating?
- What decisions follow from the dashboard?

## Possible improvements
- Use strong summary hierarchy for presentation dashboards
- Provide filtering and drill-down for exploration
- Separate summary and exploration layers when both are needed

## Context and exceptions
Many products need both modes, but one screen should not try to do both equally.

## Sources
- IBM Carbon - Dashboards (primary): https://carbondesignsystem.com/data-visualization/dashboards/

---
id: "10-07-combine-analysis-and-action-carefully"
title: "Combine Analysis and Action Carefully"
category: "10-complex-enterprise-systems"
applies_to: "analytical enterprise tools"
tags: ["enterprise", "analytics", "transactional"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
When users need to identify an issue in data and act on the underlying object, connect analysis and transactional actions without making the view chaotic.

## Why it matters
Separating analysis and action into unrelated systems adds context switching.

## Look for
- Dashboard reveals issue but offers no path to records
- Actions appear everywhere with no hierarchy
- Chart and table have different filter states

## Review questions
- What decisions should the analysis lead to?
- Can users reach affected records directly?

## Possible improvements
- Link findings to underlying objects
- Keep filter context consistent
- Prioritize a few relevant actions
- Allow drill-down and return without losing state

## Context and exceptions
Some dashboards are for monitoring only. Do not force transactional actions into every analytical view.

## Sources
- SAP Fiori - Analytical List Page (primary): https://experience.sap.com/fiori-design-web/analytical-list-page/
- IBM Carbon - Dashboards (primary): https://carbondesignsystem.com/data-visualization/dashboards/

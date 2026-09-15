---
id: "11-06-synchronize-linked-charts-and-filters"
title: "Synchronize Linked Charts and Filters"
category: "11-dashboards-data-visualization"
applies_to: "exploration dashboards"
tags: ["dashboard", "linked-charts", "filters"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
When multiple views represent the same filtered dataset, interactions such as filter, selection, and zoom should have predictable effects across related views.

## Why it matters
Unsynchronized views can lead users to compare data from different states without realizing it.

## Look for
- Chart filtered but table is not
- Global and local filters look identical
- Selection scope is unclear

## Review questions
- Which views share the same data context?
- Is filter scope visible?

## Possible improvements
- Synchronize truly linked views
- Make global versus local filters distinct
- Show active state clearly
- Preserve context during drill-down

## Context and exceptions
Not every chart should be linked. Independent views should clearly communicate their separate scope.

## Sources
- IBM Carbon - Dashboards (primary): https://carbondesignsystem.com/data-visualization/dashboards/
- SAP Fiori - Analytical List Page (primary): https://experience.sap.com/fiori-design-web/analytical-list-page/

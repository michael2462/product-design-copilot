---
id: "10-01-choose-the-right-data-container"
title: "Choose the Right Data Container"
category: "10-complex-enterprise-systems"
applies_to: "enterprise apps, admin systems, B2B SaaS"
tags: ["enterprise", "table", "list", "data-density"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
Use tables when users need to compare structured attributes across many items; use lists or other layouts when scanning depends more on a few descriptive details.

## Why it matters
The container should match the operations users perform on the data, not simply the amount of data.

## Look for
- Table used for a handful of simple items
- Cards used where users need column comparison
- Hierarchy flattened into an ordinary table

## Review questions
- Do users compare values across rows or columns?
- Do they need sorting, selection, or batch actions?

## Possible improvements
- Use tables for structured comparison
- Use lists for simpler scanning
- Use tree patterns for meaningful hierarchy
- Match table type to volume and device

## Context and exceptions
No single table pattern fits all volumes. Large analytical datasets may require desktop-centric interaction.

## Sources
- SAP Fiori - Table Overview (primary): https://experience.sap.com/fiori-design-web/table-overview/
- IBM Carbon - Data Table (primary): https://carbondesignsystem.com/components/data-table/

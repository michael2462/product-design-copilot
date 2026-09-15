---
id: "10-04-bulk-selection-and-batch-actions"
title: "Bulk Selection and Batch Actions"
category: "10-complex-enterprise-systems"
applies_to: "tables, queues, admin systems"
tags: ["enterprise", "bulk-actions", "selection"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
When users repeatedly perform the same action across multiple items, support multi-selection and batch actions with clear scope and feedback.

## Why it matters
Batch operations reduce repetitive work, but ambiguity about scope increases risk.

## Look for
- Users edit rows one by one for identical changes
- Batch action has unclear scope
- Selection is lost unexpectedly

## Review questions
- Is this action commonly repeated across items?
- Can users tell exactly which rows are selected?

## Possible improvements
- Support explicit multi-selection
- Show selection count
- Place batch actions near selection state
- Preview high-impact batch changes

## Context and exceptions
Do not add batch actions for rare tasks or when each item requires independent judgment.

## Sources
- IBM Carbon - Data Table (primary): https://carbondesignsystem.com/components/data-table/
- SAP Fiori - Table Overview (primary): https://experience.sap.com/fiori-design-web/table-overview/

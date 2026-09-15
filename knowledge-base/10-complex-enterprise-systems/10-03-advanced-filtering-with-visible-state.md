---
id: "10-03-advanced-filtering-with-visible-state"
title: "Advanced Filtering with Visible State"
category: "10-complex-enterprise-systems"
applies_to: "large datasets, enterprise search"
tags: ["enterprise", "filters", "saved-view"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
Complex filters should support powerful narrowing while keeping active criteria, result state, and reset paths visible.

## Why it matters
Users lose confidence when they cannot tell why rows disappeared or which filter caused the current result.

## Look for
- Many hidden active filters
- No summary of applied criteria
- No saved configuration for repeated analysis

## Review questions
- Can users see what is filtering the data?
- Can they remove one criterion without rebuilding everything?

## Possible improvements
- Show active filter summary
- Prioritize common filters
- Allow clear/reset
- Support saved filter variants for recurring work

## Context and exceptions
Manual update can be appropriate for expensive queries. Make the apply model explicit.

## Sources
- SAP Fiori - Filter Bar (primary): https://experience.sap.com/fiori-design-web/filter-bar/

---
id: "10-05-list-detail-and-drill-down-workflows"
title: "List-Detail and Drill-Down Workflows"
category: "10-complex-enterprise-systems"
applies_to: "enterprise apps, management systems"
tags: ["enterprise", "list-detail", "drill-down"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
Keep a stable list or context visible while users inspect individual records when rapid comparison and movement between records is common.

## Why it matters
List-detail patterns reduce repeated back-and-forth and preserve orientation.

## Look for
- Users repeatedly open a record and lose list position
- Detail replaces context even during comparison
- Too many columns open at once

## Review questions
- Do users move rapidly among neighboring records?
- How much detail is needed while the list remains visible?

## Possible improvements
- Use list-detail layouts for repeated drill-down
- Preserve scroll and filters
- Allow detail full-screen when needed
- Prioritize active column on small screens

## Context and exceptions
Do not use multi-column layout simply to show extra content. Use it for a real navigation relationship.

## Sources
- SAP Fiori - Flexible Column Layout (primary): https://experience.sap.com/fiori-design-web/flexible-column-layout/

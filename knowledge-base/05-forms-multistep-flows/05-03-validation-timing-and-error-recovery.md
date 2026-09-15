---
id: "05-03-validation-timing-and-error-recovery"
title: "Validation Timing and Error Recovery"
category: "05-forms-multistep-flows"
applies_to: "forms, transactional flows"
tags: ["validation", "errors", "forms"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "research-backed"
---
## Principle
Validate at a moment that helps rather than interrupts, identify the exact problem, preserve input, and remove the error once fixed.

## Why it matters
Poorly timed or vague validation creates extra work and can make users feel the system is rejecting correct input.

## Look for
- Errors before the user finishes typing
- All errors shown only in a generic summary
- Corrected fields remain in error
- Submission clears entered data

## Review questions
- When does validation trigger?
- Can users locate and fix the failing field quickly?

## Possible improvements
- Avoid premature negative validation
- Place specific messages near fields
- Preserve submitted values
- Clear resolved errors promptly

## Context and exceptions
Real-time validation can help for meaningful live constraints such as password rules.

## Sources
- GOV.UK Design System - Validation (primary): https://design-system.service.gov.uk/patterns/validation/
- Baymard - Inline Form Validation (research): https://baymard.com/blog/inline-form-validation

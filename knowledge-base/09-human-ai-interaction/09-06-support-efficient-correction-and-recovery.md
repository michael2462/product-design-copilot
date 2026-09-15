---
id: "09-06-support-efficient-correction-and-recovery"
title: "Support Efficient Correction and Recovery"
category: "09-human-ai-interaction"
applies_to: "generative AI, predictions, automation"
tags: ["ai", "correction", "recovery"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "research-backed"
---
## Principle
Design for AI being wrong by making it easy to correct input, revise output, retry, or choose a non-AI path.

## Why it matters
AI errors are inevitable; recovery quality often determines whether users can continue productively.

## Look for
- Only Regenerate with no targeted correction
- AI overwrites original work
- No way to edit generated output

## Review questions
- What is the cheapest way to correct this result?
- Can users preserve good parts while fixing bad ones?

## Possible improvements
- Allow direct editing
- Support targeted retry
- Preserve previous versions
- Offer manual fallback

## Context and exceptions
Regeneration is useful for exploration but should not be the only repair mechanism for structured work.

## Sources
- Microsoft HAX - Human-AI Interaction Guidelines (research): https://www.microsoft.com/en-us/haxtoolkit/ai-guidelines/

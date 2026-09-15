---
id: "04-06-tabs-and-peer-section-switching"
title: "Tabs and Peer Section Switching"
category: "04-common-ux-patterns"
applies_to: "apps, settings, multi-section views"
tags: ["tabs", "navigation", "sections"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
Use tabs for stable peer sections that users may switch among freely, not for unrelated actions or arbitrary sequential steps.

## Why it matters
Peer navigation works when users expect non-linear switching among sibling sections.

## Look for
- Action buttons placed in a tab bar
- Wizard steps presented as tabs
- Too many tabs to scan
- Current tab unclear

## Review questions
- Are these sections peers?
- Should users be able to switch freely?

## Possible improvements
- Use tabs for sibling sections
- Keep labels concise and distinct
- Show the active section clearly
- Use a step flow when order matters

## Context and exceptions
On small screens, persistent top-level destinations should remain manageable.

## Sources
- Apple HIG - Tab Bars (primary): https://developer.apple.com/design/human-interface-guidelines/tab-bars
- Google Material Design 3 - Navigation Bar (primary): https://m3.material.io/components/navigation-bar/overview

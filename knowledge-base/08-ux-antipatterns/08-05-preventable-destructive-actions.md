---
id: "08-05-preventable-destructive-actions"
title: "Preventable Destructive Actions"
category: "08-ux-antipatterns"
applies_to: "editors, admin tools, transactional systems"
tags: ["anti-pattern", "destructive", "undo"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "established-ux-guideline"
---
## Principle
Destructive actions should be clearly distinguished, proportionate to risk, and recoverable when feasible.

## Why it matters
Accidental deletion or irreversible changes create high user cost and reduce confidence.

## Look for
- Delete next to frequent actions
- No undo or restore
- Destructive action styled like a neutral action

## Review questions
- How likely is accidental activation?
- Can the action be reversed?

## Possible improvements
- Separate destructive controls
- Offer undo or soft delete
- Use specific confirmation for irreversible loss

## Context and exceptions
Over-confirming low-risk actions slows expert work. Prefer recovery when reliable.

## Sources
- Nielsen Norman Group - Preventing User Errors (primary): https://www.nngroup.com/articles/user-mistakes/
- Nielsen Norman Group - 10 Usability Heuristics (primary): https://www.nngroup.com/articles/ten-usability-heuristics/

# Knowledge Unit Schema

Every knowledge unit uses this structure:

```yaml
---
id: "unique-id"
title: "Human-readable title"
category: "domain-folder"
applies_to: "contexts where the guidance is relevant"
tags: ["retrieval", "metadata", "tags"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-standard | research-backed | official-guideline | established-ux-guideline | secondary-reference"
---
```

Then:

- `## Principle`
- `## Why it matters`
- `## Look for`
- `## Review questions`
- `## Possible improvements`
- `## Context and exceptions`
- `## Sources`

## Why this structure

The goal is to help the retrieval layer find not only topic matches, but actionable UX-review knowledge.

For example, a query about a confusing checkout form can match:
- forms,
- validation,
- field count,
- cognitive load,
- error prevention,
- and accessibility.

The `Context and exceptions` section is important because UX guidance is rarely universal.

## Evidence level

`evidence_level` is lightweight metadata for ranking and reasoning. It describes the strongest evidence type cited by the knowledge unit. It does not replace contextual judgment.

- `official-standard`: formal standards, such as WCAG.
- `research-backed`: guidance grounded in documented UX research or testing, such as Microsoft HAX or Baymard.
- `official-guideline`: official platform, government, or design-system guidance, such as Apple HIG, Material, GOV.UK, SAP Fiori, or IBM Carbon.
- `established-ux-guideline`: recognized expert UX guidance, such as Nielsen Norman Group.
- `secondary-reference`: a secondary synthesis of underlying research, such as Laws of UX.

This field can later help the retrieval or reasoning layer prefer stronger evidence when multiple relevant chunks conflict.

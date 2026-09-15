# AI Product Design Copilot Knowledge Base v1

This knowledge base is designed for a RAG-based Product Design Copilot whose core job is to review a screen, feature, product, flow, dashboard, or AI interaction and answer:

- What appears to work well from a UX perspective?
- What usability risks or issues are present?
- Why might they be problematic?
- What could be improved?
- What alternative patterns should be considered?

## Structure

The KB contains 11 domains and 82 standalone semantic knowledge units:

1. UX Heuristics
2. Information Architecture and Navigation
3. Interaction and Cognitive Principles
4. Common UX Patterns
5. Forms and Multi-step Flows
6. Accessibility
7. Mobile and Web Conventions
8. UX Anti-patterns
9. Human-AI Interaction
10. Complex and Enterprise Systems
11. Dashboards and Data Visualization

Each Markdown file is intentionally written as a compact, self-contained retrieval unit with:

- Principle
- Why it matters
- Look for
- Review questions
- Possible improvements
- Context and exceptions
- Source references
- Retrieval metadata in YAML frontmatter
- Evidence-level metadata describing the strongest source type behind each unit

## Evidence metadata

Each unit includes an `evidence_level` field. It helps distinguish formal standards, research-backed guidance, official platform or design-system guidance, established UX guidance, and secondary references. This can later support ranking when multiple retrieved chunks disagree.

## Important RAG note

The files are designed so that one file can serve as one semantic chunk for the first implementation. This is a practical starting point, not a rule.

During evaluation, test whether retrieval improves by:
- keeping one file per chunk,
- splitting unusually large files,
- adding metadata filters,
- changing top-k,
- adding reranking,
- or merging highly related chunks.

Do not blindly chunk by character count if it breaks the meaning of a knowledge unit.

## Source strategy

The KB prioritizes:
- official standards,
- primary design guidelines,
- research-backed UX organizations,
- established enterprise design systems,
- and clearly marked secondary sources only where useful.

The content is synthesized and paraphrased for retrieval use. It is not a copy of source webpages.

## Review behavior

The copilot should treat these units as evidence and guidance, not universal laws.

A recommendation should consider context such as:
- user type and expertise,
- device and platform,
- business and user goal,
- task frequency,
- data density,
- risk and reversibility,
- B2C vs B2B/enterprise,
- AI vs deterministic interaction,
- and whether the interface is exploratory or transactional.

Accessibility guidance should not be presented as a compliance certification unless the product has been formally tested against the relevant requirements.

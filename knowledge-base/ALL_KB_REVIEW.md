# AI Product Design Copilot Knowledge Base - Review Copy

This file concatenates all knowledge units for human review. The source of truth remains the individual Markdown files.


# 01-ux-heuristics


---

---
id: "01-01-visibility-of-system-status"
title: "Visibility of System Status"
category: "01-ux-heuristics"
applies_to: "all interactive products"
tags: ["feedback", "status", "loading", "state"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "established-ux-guideline"
---
## Principle
Keep users informed about meaningful state changes and the result of their actions.

## Why it matters
Without feedback, users cannot tell whether an action worked, whether the system is busy, or what state they are in.

## Look for
- Actions with no visible response
- Loading with no status
- Unclear selected, saved, synced, or processing states

## Review questions
- After an important action, can the user tell what happened?
- Is the current state visible without guessing?

## Possible improvements
- Add immediate acknowledgement
- Use loading, progress, success, or failure states when meaningful
- Show selected and current states clearly

## Context and exceptions
Do not add noisy feedback for trivial actions. Match feedback to consequence and duration.

## Sources
- Nielsen Norman Group - 10 Usability Heuristics (primary): https://www.nngroup.com/articles/ten-usability-heuristics/


---

---
id: "01-02-match-between-system-and-the-real-world"
title: "Match Between System and the Real World"
category: "01-ux-heuristics"
applies_to: "all products"
tags: ["mental-model", "language", "terminology"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "established-ux-guideline"
---
## Principle
Use language, concepts, and ordering that fit the user's world rather than the implementation model.

## Why it matters
Familiar concepts reduce interpretation effort and help users predict what will happen.

## Look for
- Internal company terminology
- Technical structures exposed directly to users
- Unfamiliar ordering or naming

## Review questions
- Would the target user naturally use these terms?
- Does the sequence match how the task happens in the real world?

## Possible improvements
- Replace internal jargon with user language
- Order information around the user's task
- Use familiar domain concepts

## Context and exceptions
Specialist tools can use domain terminology when the audience genuinely knows it.

## Sources
- Nielsen Norman Group - 10 Usability Heuristics (primary): https://www.nngroup.com/articles/ten-usability-heuristics/


---

---
id: "01-03-user-control-and-freedom"
title: "User Control and Freedom"
category: "01-ux-heuristics"
applies_to: "interactive products, editors, transactional flows"
tags: ["undo", "cancel", "recovery", "control"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "established-ux-guideline"
---
## Principle
Provide clear exits and reasonable ways to undo, cancel, go back, or recover from unintended actions.

## Why it matters
People make slips and change their minds. Reversible interaction reduces anxiety and the cost of experimentation.

## Look for
- Dead ends
- No cancel path
- Destructive actions that cannot be reversed
- Back navigation that loses work

## Review questions
- Can the user safely change their mind?
- What happens after an accidental action?

## Possible improvements
- Provide cancel, undo, back, or restore where appropriate
- Preserve entered data when navigating backward
- Confirm high-cost irreversible actions

## Context and exceptions
Not every action needs undo. Stronger consequences justify stronger recovery.

## Sources
- Nielsen Norman Group - 10 Usability Heuristics (primary): https://www.nngroup.com/articles/ten-usability-heuristics/


---

---
id: "01-04-consistency-and-standards"
title: "Consistency and Standards"
category: "01-ux-heuristics"
applies_to: "all products"
tags: ["consistency", "standards", "conventions"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "established-ux-guideline"
---
## Principle
Similar things should look and behave similarly, and the product should follow established platform and domain conventions unless there is a strong reason not to.

## Why it matters
Consistency lets users transfer learning instead of interpreting every screen from scratch.

## Look for
- Same action with different labels
- Same component behaving differently
- Custom controls replacing familiar conventions without benefit

## Review questions
- Would users interpret the same control the same way everywhere?
- Is a familiar convention being broken?

## Possible improvements
- Standardize labels and component behavior
- Reuse design-system patterns
- Follow platform conventions

## Context and exceptions
Consistency is not sameness. Different states can look different when the distinction helps.

## Sources
- Nielsen Norman Group - 10 Usability Heuristics (primary): https://www.nngroup.com/articles/ten-usability-heuristics/
- Nielsen Norman Group - Consistency and Standards (primary): https://www.nngroup.com/articles/consistency-and-standards/


---

---
id: "01-05-error-prevention"
title: "Error Prevention"
category: "01-ux-heuristics"
applies_to: "forms, editors, transactional workflows"
tags: ["errors", "prevention", "constraints"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "established-ux-guideline"
---
## Principle
Design interactions so likely errors are difficult to make, rather than relying only on messages after the fact.

## Why it matters
Preventing an error usually costs less than diagnosing and recovering from one.

## Look for
- Easy destructive actions
- Invalid choices remain selectable
- Ambiguous input formats
- No review before high-impact submission

## Review questions
- What mistakes are predictable here?
- Can the interface constrain or clarify before the mistake?

## Possible improvements
- Use sensible constraints and defaults
- Separate destructive actions
- Provide previews or review for high-impact changes
- Accept reasonable input variation

## Context and exceptions
Do not over-constrain legitimate expert workflows.

## Sources
- Nielsen Norman Group - 10 Usability Heuristics (primary): https://www.nngroup.com/articles/ten-usability-heuristics/
- Nielsen Norman Group - Preventing User Errors (primary): https://www.nngroup.com/articles/user-mistakes/


---

---
id: "01-06-recognition-rather-than-recall"
title: "Recognition Rather Than Recall"
category: "01-ux-heuristics"
applies_to: "navigation, forms, complex tools"
tags: ["memory", "recognition", "context"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "established-ux-guideline"
---
## Principle
Keep relevant options, instructions, and prior context visible so users do not have to remember information across steps.

## Why it matters
Working memory is limited. Recognition is usually easier than recall.

## Look for
- Users must remember values from a previous screen
- Hidden commands with no cues
- Instructions disappear while typing

## Review questions
- What must the user remember to complete this step?
- Could the interface show or carry forward that information?

## Possible improvements
- Show relevant context near the decision
- Use persistent labels
- Carry forward previous choices
- Expose recent or common items

## Context and exceptions
Expert shortcuts may rely on memory, but should supplement discoverable paths.

## Sources
- Nielsen Norman Group - 10 Usability Heuristics (primary): https://www.nngroup.com/articles/ten-usability-heuristics/


---

---
id: "01-07-flexibility-and-efficiency-of-use"
title: "Flexibility and Efficiency of Use"
category: "01-ux-heuristics"
applies_to: "repeated-use products, professional tools"
tags: ["efficiency", "shortcuts", "power-users"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "established-ux-guideline"
---
## Principle
Support efficient paths for experienced users while keeping core tasks learnable for less experienced users.

## Why it matters
Frequent users benefit from shortcuts, customization, defaults, and batch operations.

## Look for
- Repeated manual steps
- No batch operations
- Power features overwhelm novices

## Review questions
- Which actions are repeated often?
- Can experienced users accelerate them without hiding the basic path?

## Possible improvements
- Add shortcuts or bulk actions
- Remember sensible preferences
- Use progressive disclosure for advanced controls

## Context and exceptions
Optimize for actual task frequency, not imagined power-user behavior.

## Sources
- Nielsen Norman Group - 10 Usability Heuristics (primary): https://www.nngroup.com/articles/ten-usability-heuristics/


---

---
id: "01-08-aesthetic-and-minimalist-design"
title: "Aesthetic and Minimalist Design"
category: "01-ux-heuristics"
applies_to: "all interfaces"
tags: ["minimalism", "hierarchy", "clutter"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "established-ux-guideline"
---
## Principle
Every visible element should support the current task, comprehension, or necessary context.

## Why it matters
Unnecessary content competes with important content and weakens hierarchy.

## Look for
- Decorative elements competing with actions
- Repeated explanations
- Too many equally prominent controls
- Secondary data dominates primary decisions

## Review questions
- What can be removed without harming the task?
- Is the most important information visually dominant?

## Possible improvements
- Reduce redundant content
- Group and prioritize information
- Move secondary controls behind disclosure

## Context and exceptions
Minimalism is not the goal by itself. Complex expert products may need density.

## Sources
- Nielsen Norman Group - 10 Usability Heuristics (primary): https://www.nngroup.com/articles/ten-usability-heuristics/


---

---
id: "01-09-help-users-recognize-diagnose-and-recover-from-errors"
title: "Help Users Recognize, Diagnose, and Recover from Errors"
category: "01-ux-heuristics"
applies_to: "forms and systems with failures"
tags: ["errors", "recovery", "error-message"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
Error feedback should identify what went wrong, where it happened, and what the user can do next.

## Why it matters
Vague errors force users to debug the system themselves.

## Look for
- Generic error codes
- Messages far from the problem
- No recovery action
- Input cleared after an error

## Review questions
- Can the user identify the exact problem?
- Does the message explain how to fix it?

## Possible improvements
- Use plain-language specific errors
- Place field errors near fields
- Preserve valid input
- Offer a direct recovery action

## Context and exceptions
Simple issues can use concise messages. High-impact failures need more context.

## Sources
- Nielsen Norman Group - 10 Usability Heuristics (primary): https://www.nngroup.com/articles/ten-usability-heuristics/
- GOV.UK Design System - Validation (primary): https://design-system.service.gov.uk/patterns/validation/


---

---
id: "01-10-help-and-documentation"
title: "Help and Documentation"
category: "01-ux-heuristics"
applies_to: "complex, unfamiliar, or high-stakes products"
tags: ["help", "documentation", "support"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "established-ux-guideline"
---
## Principle
Design for self-explanation first, but provide searchable, contextual help when users cannot reasonably infer the correct action.

## Why it matters
Rare, advanced, or high-stakes tasks may still require assistance.

## Look for
- Help hidden far from the task
- Documentation organized around internal structure
- Long explanations where a hint would work

## Review questions
- Can most users complete the core task without docs?
- Is help available at the moment of need?

## Possible improvements
- Add contextual help
- Write task-oriented documentation
- Make help searchable
- Deep-link to relevant guidance

## Context and exceptions
Do not use documentation to compensate for an avoidably confusing core flow.

## Sources
- Nielsen Norman Group - 10 Usability Heuristics (primary): https://www.nngroup.com/articles/ten-usability-heuristics/


# 02-information-architecture-navigation


---

---
id: "02-01-clear-and-predictive-labels"
title: "Clear and Predictive Labels"
category: "02-information-architecture-navigation"
applies_to: "websites, apps, menus, links"
tags: ["labels", "information-scent", "navigation"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "established-ux-guideline"
---
## Principle
Navigation labels should use familiar, specific language that lets users predict the destination before selecting it.

## Why it matters
Good labels create information scent and reduce wrong turns.

## Look for
- Generic labels repeated across a page
- Internal jargon
- Overlapping categories
- Creative names that hide meaning

## Review questions
- Can the label stand on its own?
- Can a user predict what is behind it?

## Possible improvements
- Use specific task or content labels
- Front-load meaningful words
- Replace jargon with user language

## Context and exceptions
Brand language can coexist with clarity, but primary navigation should not require interpretation.

## Sources
- Nielsen Norman Group - Better Link Labels (primary): https://www.nngroup.com/articles/better-link-labels/
- Nielsen Norman Group - Information Architecture (primary): https://www.nngroup.com/articles/ia-study-guide/


---

---
id: "02-02-information-hierarchy-and-grouping"
title: "Information Hierarchy and Grouping"
category: "02-information-architecture-navigation"
applies_to: "content-heavy products, settings, navigation"
tags: ["hierarchy", "grouping", "taxonomy"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "established-ux-guideline"
---
## Principle
Group related information around user tasks and mental models, then expose hierarchy through structure, order, and visual grouping.

## Why it matters
Users scan relationships and hierarchy before reading every detail.

## Look for
- Related items separated
- Unrelated items grouped together
- Too many unclear levels
- Everything has equal prominence

## Review questions
- Can users infer which items belong together?
- Does the hierarchy match how users think about the domain?

## Possible improvements
- Regroup around user goals
- Rename ambiguous categories
- Use headings and spacing
- Reduce meaningless hierarchy levels

## Context and exceptions
Deep hierarchies can be fine when each level is meaningful and predictable.

## Sources
- Nielsen Norman Group - Information Architecture (primary): https://www.nngroup.com/articles/ia-study-guide/
- Laws of UX - Law of Proximity (secondary): https://lawsofux.com/law-of-proximity/


---

---
id: "02-03-findability-and-discoverability"
title: "Findability and Discoverability"
category: "02-information-architecture-navigation"
applies_to: "navigation, feature-rich products"
tags: ["findability", "discoverability", "visibility"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "established-ux-guideline"
---
## Principle
Important known items should be easy to find, and valuable unknown features should be visible enough to discover.

## Why it matters
Users fail when useful content exists but the IA or interface gives too little scent or visibility.

## Look for
- Users search for basic destinations
- Important features hidden behind vague icons
- Mission-critical pages are overlooked

## Review questions
- Would users know where to look?
- Is the problem classification or visual visibility?

## Possible improvements
- Improve category labels
- Increase visibility of high-value destinations
- Expose relevant actions in context
- Validate with tree, click, or usability testing

## Context and exceptions
Do not surface every feature equally. Discoverability should reflect task importance.

## Sources
- Nielsen Norman Group - Findability and Discoverability (primary): https://www.nngroup.com/articles/navigation-ia-tests/


---

---
id: "02-04-wayfinding-and-current-location"
title: "Wayfinding and Current Location"
category: "02-information-architecture-navigation"
applies_to: "multi-page sites, nested apps, long flows"
tags: ["wayfinding", "orientation", "current-location"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "established-ux-guideline"
---
## Principle
Users should be able to tell where they are and how the current view relates to the larger structure.

## Why it matters
People often arrive deep inside a product and need orientation before moving confidently.

## Look for
- No current-item indication
- Page title does not match navigation
- Deep pages with no parent context

## Review questions
- Can the user identify the current section at a glance?
- If this page were the entry point, would context be clear?

## Possible improvements
- Highlight the active section
- Use clear page titles
- Add breadcrumbs when hierarchy is meaningful
- Preserve navigation state

## Context and exceptions
Simple focused flows may rely on step labels rather than global navigation.

## Sources
- Nielsen Norman Group - Navigation: You Are Here (primary): https://www.nngroup.com/articles/navigation-you-are-here/


---

---
id: "02-05-choose-navigation-for-the-task-model"
title: "Choose Navigation for the Task Model"
category: "02-information-architecture-navigation"
applies_to: "apps, services, workflows"
tags: ["navigation-model", "workflow", "linear-flow"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
Use persistent navigation for repeated switching among independent areas, and focused sequential flows for tasks with a clear start and end.

## Why it matters
Navigation should match how the work is performed, not be added by habit.

## Look for
- Global navigation inside a simple one-way task
- Sequential task forced into unrelated tabs
- Too many persistent links distracting from completion

## Review questions
- Is this a journey or a workspace?
- Do users need frequent non-linear movement?

## Possible improvements
- Use linear flows for clear end-to-end tasks
- Use persistent navigation for repeated multi-task services
- Keep local flow logic clear

## Context and exceptions
Products can combine a persistent app shell with focused flows.

## Sources
- GOV.UK Design System - Navigate a Service (primary): https://design-system.service.gov.uk/patterns/navigate-a-service/
- GOV.UK Design System - Patterns (primary): https://design-system.service.gov.uk/patterns/


---

---
id: "02-06-breadcrumbs-and-hierarchical-navigation"
title: "Breadcrumbs and Hierarchical Navigation"
category: "02-information-architecture-navigation"
applies_to: "deep sites and hierarchical products"
tags: ["breadcrumbs", "hierarchy", "navigation"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "established-ux-guideline"
---
## Principle
Breadcrumbs can expose parent-child structure and provide a compact route to higher levels.

## Why it matters
They improve orientation and reduce the cost of moving upward through a hierarchy.

## Look for
- Deep pages with no parent context
- Users repeatedly use Back to move up hierarchy
- Breadcrumbs mirror history instead of structure

## Review questions
- Is there a stable hierarchy worth showing?
- Would users benefit from jumping to a parent level?

## Possible improvements
- Use concise hierarchy-based breadcrumbs
- Pair with clear page titles
- Keep current page distinct from parent links

## Context and exceptions
Breadcrumbs add little value in flat apps or short flows.

## Sources
- Nielsen Norman Group - Navigation: You Are Here (primary): https://www.nngroup.com/articles/navigation-you-are-here/
- Nielsen Norman Group - Information Architecture (primary): https://www.nngroup.com/articles/ia-study-guide/


# 03-interaction-cognitive-principles


---

---
id: "03-01-progressive-disclosure"
title: "Progressive Disclosure"
category: "03-interaction-cognitive-principles"
applies_to: "feature-rich interfaces, advanced settings, enterprise tools"
tags: ["progressive-disclosure", "complexity", "advanced-options"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "established-ux-guideline"
---
## Principle
Show the most common and important options first, and reveal advanced or infrequent controls on demand.

## Why it matters
This reduces initial complexity without removing capability.

## Look for
- Advanced settings mixed with everyday controls
- Conditional fields shown before relevant
- Secondary detail dominates the first view

## Review questions
- What does most of the audience need immediately?
- Which controls are rare or advanced?

## Possible improvements
- Move secondary options behind clear disclosure
- Show conditional fields only when relevant
- Keep important defaults visible

## Context and exceptions
Do not hide frequently needed controls. The primary-secondary split must reflect user needs.

## Sources
- Nielsen Norman Group - Progressive Disclosure (primary): https://www.nngroup.com/articles/progressive-disclosure/


---

---
id: "03-02-reduce-cognitive-load"
title: "Reduce Cognitive Load"
category: "03-interaction-cognitive-principles"
applies_to: "forms, dense interfaces, complex workflows"
tags: ["cognitive-load", "working-memory", "complexity"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "established-ux-guideline"
---
## Principle
Reduce unnecessary remembering, interpretation, decision-making, and context switching during a task.

## Why it matters
Users have limited attention and working memory, especially in unfamiliar domains.

## Look for
- Unclear labels require guessing
- Too many simultaneous decisions
- Instructions separated from actions
- Users compare distant screens

## Review questions
- What mental work is the interface forcing on the user?
- Can information be recognized instead of recalled?

## Possible improvements
- Show context near the decision
- Use familiar patterns
- Stage complex decisions
- Carry forward known information

## Context and exceptions
The goal is to remove interface-induced load, not the inherent complexity of professional work.

## Sources
- Nielsen Norman Group - Reducing Cognitive Load in Forms (primary): https://www.nngroup.com/articles/4-principles-reduce-cognitive-load/
- Nielsen Norman Group - Progressive Disclosure (primary): https://www.nngroup.com/articles/progressive-disclosure/


---

---
id: "03-03-hicks-law-and-choice-complexity"
title: "Hick's Law and Choice Complexity"
category: "03-interaction-cognitive-principles"
applies_to: "menus, onboarding, decision points"
tags: ["hicks-law", "choice", "decision"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "secondary-reference"
---
## Principle
Decision time generally increases as the number and complexity of choices increase.

## Why it matters
Too many undifferentiated options slow selection and increase uncertainty.

## Look for
- Large flat menus
- Many equally prominent CTAs
- New users see all advanced choices

## Review questions
- Does the user need all these choices now?
- Can choices be grouped or sequenced?

## Possible improvements
- Prioritize common choices
- Group related options
- Use progressive disclosure
- Offer a legitimate default when one exists

## Context and exceptions
Do not remove choices users genuinely need. Simplify the decision structure instead.

## Sources
- Laws of UX - Hick's Law (secondary): https://lawsofux.com/hicks-law/


---

---
id: "03-04-fittss-law-and-target-acquisition"
title: "Fitts's Law and Target Acquisition"
category: "03-interaction-cognitive-principles"
applies_to: "touch and pointer interfaces"
tags: ["fitts-law", "target-size", "touch"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-standard"
---
## Principle
Larger, closer interaction targets are generally faster and easier to acquire than small, distant ones.

## Why it matters
Target size and spacing affect speed, accuracy, and accessibility.

## Look for
- Tiny icon-only controls
- Frequent actions far from the work area
- Crowded touch targets

## Review questions
- Is the target easy to hit with the expected input method?
- Are frequent actions positioned near the task context?

## Possible improvements
- Increase hit areas
- Add spacing
- Place frequent actions near the task area

## Context and exceptions
Dense desktop tools can use compact visuals while preserving usable hit targets.

## Sources
- Laws of UX - Fitts's Law (secondary): https://lawsofux.com/fittss-law/
- Apple HIG - Accessibility (primary): https://developer.apple.com/design/human-interface-guidelines/accessibility
- W3C - WCAG 2.2 Quick Reference (primary): https://www.w3.org/WAI/WCAG22/quickref/


---

---
id: "03-05-familiar-mental-models-and-conventions"
title: "Familiar Mental Models and Conventions"
category: "03-interaction-cognitive-principles"
applies_to: "all interfaces"
tags: ["mental-model", "conventions", "learnability"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "established-ux-guideline"
---
## Principle
Reuse interaction models users already know when they fit the task.

## Why it matters
People transfer expectations from other products and platforms.

## Look for
- Novel controls without clear benefit
- Common actions moved to unexpected places
- Standard icons given different meaning

## Review questions
- What will users expect based on similar products?
- Does the novel pattern solve a real task problem?

## Possible improvements
- Follow platform and domain conventions
- Use standard components
- Explain unavoidable departures

## Context and exceptions
Novel interaction is justified when it solves a user problem, not merely because it looks different.

## Sources
- Laws of UX - Jakob's Law (secondary): https://lawsofux.com/jakobs-law/
- Nielsen Norman Group - Consistency and Standards (primary): https://www.nngroup.com/articles/consistency-and-standards/


---

---
id: "03-06-proximity-and-visual-grouping"
title: "Proximity and Visual Grouping"
category: "03-interaction-cognitive-principles"
applies_to: "forms, dashboards, settings, content layouts"
tags: ["gestalt", "proximity", "grouping"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "secondary-reference"
---
## Principle
Elements placed near one another are perceived as related, while spacing can separate distinct groups.

## Why it matters
Spatial relationships communicate structure before users read labels in detail.

## Look for
- Labels closer to the wrong field
- Actions detached from the content they affect
- Dense panels with uniform spacing

## Review questions
- Which elements will users perceive as belonging together?
- Does spacing reinforce the intended hierarchy?

## Possible improvements
- Tighten spacing within groups
- Increase spacing between groups
- Place actions near their target content

## Context and exceptions
Too many containers can create visual noise. Use the lightest grouping cue that works.

## Sources
- Laws of UX - Law of Proximity (secondary): https://lawsofux.com/law-of-proximity/


---

---
id: "03-07-affordances-and-signifiers"
title: "Affordances and Signifiers"
category: "03-interaction-cognitive-principles"
applies_to: "interactive controls, direct manipulation"
tags: ["affordance", "signifier", "discoverability"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "established-ux-guideline"
---
## Principle
Interactive elements need cues that help users understand what can be done and how to do it.

## Why it matters
An action may technically exist but remain unusable if people cannot perceive it.

## Look for
- Clickable elements look static
- Drag-and-drop has no cue
- Icons have unclear action
- Custom gestures have no explanation

## Review questions
- Can users tell this element is interactive?
- Does the control suggest the expected action?

## Possible improvements
- Use familiar control shapes and states
- Add labels, handles, hover, focus, or motion cues
- Provide feedback during direct manipulation

## Context and exceptions
Expert shortcuts can be subtle, but critical actions still need enough signification to remain discoverable.

## Sources
- Nielsen Norman Group - Preventing User Errors (primary): https://www.nngroup.com/articles/user-mistakes/


# 04-common-ux-patterns


---

---
id: "04-01-onboarding-and-first-use-guidance"
title: "Onboarding and First-Use Guidance"
category: "04-common-ux-patterns"
applies_to: "new products, feature introductions"
tags: ["onboarding", "first-use", "education"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
Teach only what users need to start, preferably in the context of real actions rather than through long pre-use explanations.

## Why it matters
Users learn better when guidance is relevant to a task they are trying to perform.

## Look for
- Long carousel before users can start
- Every feature explained at once
- No indication of the first meaningful action

## Review questions
- What is the smallest knowledge needed to get value?
- Can the user learn through doing?

## Possible improvements
- Lead to a first meaningful action
- Use contextual tips for unfamiliar features
- Delay advanced education
- Allow help to be revisited

## Context and exceptions
Regulated or safety-critical products may require mandatory explanation before action.

## Sources
- GOV.UK Design System - Patterns (primary): https://design-system.service.gov.uk/patterns/
- Nielsen Norman Group - Progressive Disclosure (primary): https://www.nngroup.com/articles/progressive-disclosure/


---

---
id: "04-02-dialogs-and-interruptions"
title: "Dialogs and Interruptions"
category: "04-common-ux-patterns"
applies_to: "web and app interfaces"
tags: ["dialog", "modal", "interruption"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
Use dialogs for focused decisions or information that genuinely needs to interrupt the current context, not as a default container for ordinary content.

## Why it matters
Interruptions compete with the user's current goal and can hide surrounding context.

## Look for
- Routine content opened in modal dialogs
- Nested dialogs
- Long workflows squeezed into small overlays

## Review questions
- Does this require attention before the user can continue?
- Would inline or full-page content preserve context better?

## Possible improvements
- Reserve dialogs for focused decisions
- Keep dialog scope narrow
- Provide clear primary and secondary actions
- Use full pages or panels for longer workflows

## Context and exceptions
Dialogs are appropriate for short self-contained actions and high-impact confirmations.

## Sources
- Google Material Design 3 - Dialogs (primary): https://m3.material.io/components/dialogs/overview
- GOV.UK Design System - Patterns (primary): https://design-system.service.gov.uk/patterns/


---

---
id: "04-03-search-as-direct-access-and-recovery"
title: "Search as Direct Access and Recovery"
category: "04-common-ux-patterns"
applies_to: "content-heavy products, catalogues, enterprise apps"
tags: ["search", "findability", "results"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "research-backed"
---
## Principle
Search should help users directly locate known items and recover when browsing or navigation is inefficient.

## Why it matters
For large information spaces, direct query can be faster than traversing hierarchy.

## Look for
- Search does not support common query types
- No useful zero-results recovery
- Search is hidden despite large content volume

## Review questions
- What are users likely to search by?
- Can they refine or recover from weak results?

## Possible improvements
- Support high-value query types
- Use tolerant matching where appropriate
- Provide refinements for large result sets
- Design useful zero-results guidance

## Context and exceptions
Small or highly structured products may not need search.

## Sources
- Baymard - Ecommerce Search UX (research): https://baymard.com/blog/ecommerce-search-query-types
- Apple HIG - Navigation and Search (primary): https://developer.apple.com/design/human-interface-guidelines/navigation-and-search


---

---
id: "04-04-filtering-and-refinement"
title: "Filtering and Refinement"
category: "04-common-ux-patterns"
applies_to: "large lists, catalogues, dashboards"
tags: ["filters", "refinement", "lists"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "research-backed"
---
## Principle
Filters should help users reduce a large data set while keeping the active criteria visible and easy to change.

## Why it matters
Good filtering narrows complexity without making users lose track of what is excluded.

## Look for
- Applied filters are hidden
- Too many filters shown by default
- No easy reset
- Filter changes produce unclear results

## Review questions
- Can users see what is currently applied?
- Can they remove or reset individual criteria?

## Possible improvements
- Show active filter summary
- Prioritize common filters
- Allow clear/reset actions
- Preserve filters when users inspect and return

## Context and exceptions
Manual Apply can be useful when live updates are expensive or disruptive. Make the update model clear.

## Sources
- SAP Fiori - Filter Bar (primary): https://experience.sap.com/fiori-design-web/filter-bar/
- Baymard - Ecommerce Search UX (research): https://baymard.com/blog/ecommerce-search-query-types


---

---
id: "04-05-empty-and-zero-states"
title: "Empty and Zero States"
category: "04-common-ux-patterns"
applies_to: "lists, dashboards, newly configured products"
tags: ["empty-state", "zero-state", "no-results"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
An empty state should explain why nothing is shown and, when useful, offer the most relevant next action.

## Why it matters
Blank space without explanation can look broken and leave users unsure how to proceed.

## Look for
- Empty table with only headers
- No distinction between no data and no search results
- Generic illustration with no next action

## Review questions
- Why is this state empty?
- What is the most likely next action?

## Possible improvements
- Name the state clearly
- Offer a relevant action
- Provide recovery for zero search results
- Differentiate first-use, filtered-empty, and no-data states

## Context and exceptions
A completed or intentionally empty state may not need a call to action.

## Sources
- GOV.UK Design System - Patterns (primary): https://design-system.service.gov.uk/patterns/


---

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


# 05-forms-multistep-flows


---

---
id: "05-01-clear-labels-and-input-instructions"
title: "Clear Labels and Input Instructions"
category: "05-forms-multistep-flows"
applies_to: "forms, data entry"
tags: ["forms", "labels", "instructions"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-standard"
---
## Principle
Inputs need persistent labels and enough instruction for users to understand what information is expected and in what format.

## Why it matters
Users cannot provide valid information if the request is ambiguous or disappears while they type.

## Look for
- Placeholder used as the only label
- Unexplained format rules
- Ambiguous field names

## Review questions
- Does the label identify the requested information?
- Are unusual formats explained before submission?

## Possible improvements
- Use persistent labels
- Add concise examples for unusual formats
- Associate labels programmatically
- Keep hints near controls

## Context and exceptions
Do not over-explain obvious fields. Extra instructions can create noise.

## Sources
- W3C - WCAG Labels or Instructions (primary): https://www.w3.org/WAI/WCAG22/Understanding/labels-or-instructions.html
- Google Material Design 3 - Text Fields (primary): https://m3.material.io/components/text-fields/overview


---

---
id: "05-02-minimize-unnecessary-input"
title: "Minimize Unnecessary Input"
category: "05-forms-multistep-flows"
applies_to: "forms, checkout, onboarding"
tags: ["forms", "field-count", "friction"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "research-backed"
---
## Principle
Ask only for information needed to complete the current goal, and reduce visible fields when information can be derived, delayed, or safely omitted.

## Why it matters
Every field adds attention, effort, and another opportunity for error.

## Look for
- Optional business data mixed with essential fields
- Repeated information
- Fields that can be inferred reliably

## Review questions
- Why is each field needed now?
- Can the system reuse known data?

## Possible improvements
- Remove low-value fields
- Reuse previously entered information
- Delay nonessential profile enrichment
- Hide rare optional fields behind clear disclosure

## Context and exceptions
Do not remove information genuinely required for safety, legal, or task completion.

## Sources
- Baymard - Minimize Checkout Form Fields (research): https://baymard.com/blog/checkout-flow-average-form-fields
- GOV.UK Design System - Question Pages (primary): https://design-system.service.gov.uk/patterns/question-pages/


---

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


---

---
id: "05-04-required-and-optional-fields"
title: "Required and Optional Fields"
category: "05-forms-multistep-flows"
applies_to: "long forms, checkout, account creation"
tags: ["required", "optional", "forms"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "research-backed"
---
## Principle
Make field requirements explicit enough that users can move through the form without guessing what can be skipped.

## Why it matters
Ambiguity causes avoidable validation failures and backtracking.

## Look for
- No distinction between required and optional
- Inconsistent marking
- Asterisk with unclear meaning

## Review questions
- Can users tell what they must complete before submission?
- Is the convention consistent?

## Possible improvements
- Use a consistent required/optional convention
- Label optional fields where that is clearer
- Reduce unnecessary optional fields
- Explain unusual mandatory information

## Context and exceptions
Very short forms with all fields required may not need per-field markers.

## Sources
- Baymard - Required and Optional Fields (research): https://baymard.com/blog/required-optional-form-fields
- GOV.UK Design System - Question Pages (primary): https://design-system.service.gov.uk/patterns/question-pages/


---

---
id: "05-05-break-complex-flows-into-meaningful-steps"
title: "Break Complex Flows into Meaningful Steps"
category: "05-forms-multistep-flows"
applies_to: "long forms, onboarding, applications"
tags: ["multi-step", "flow", "chunking"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "research-backed"
---
## Principle
Split complex work when each step forms a meaningful unit, while keeping the work and number of steps proportionate.

## Why it matters
Chunking can reduce perceived complexity, but arbitrary extra screens can also increase effort.

## Look for
- One long page mixing unrelated tasks
- Many tiny trivial steps
- Conditional questions shown before relevant

## Review questions
- Does each step have a coherent purpose?
- Are users seeing only relevant questions?

## Possible improvements
- Group related questions
- Use conditional logic
- Use focused question pages when appropriate
- Combine trivial steps that add navigation overhead

## Context and exceptions
More steps are not automatically worse. Perceived effort often matters more than step count.

## Sources
- GOV.UK Design System - Question Pages (primary): https://design-system.service.gov.uk/patterns/question-pages/
- Baymard - Minimize Checkout Form Fields (research): https://baymard.com/blog/checkout-flow-average-form-fields


---

---
id: "05-06-progress-indicators-for-long-flows"
title: "Progress Indicators for Long Flows"
category: "05-forms-multistep-flows"
applies_to: "multi-step tasks"
tags: ["progress", "stepper", "wizard"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
Show progress when it reduces uncertainty about a meaningful multi-step task, but avoid elaborate steppers that add complexity without helping completion.

## Why it matters
Users may need orientation and a sense of remaining work in longer flows.

## Look for
- Stepper lists every conditional future step
- Indicator takes more space than the task
- Inaccurate total count

## Review questions
- Does the user need to know how much remains?
- Can progress be represented accurately?

## Possible improvements
- Use simple stage or question indicators
- Keep progress accurate
- Show current stage clearly
- Improve task structure before adding a complex stepper

## Context and exceptions
Short or branching flows may work better without a total-step indicator.

## Sources
- GOV.UK Design System - Question Pages (primary): https://design-system.service.gov.uk/patterns/question-pages/
- Google Material Design 3 - Progress Indicators (primary): https://m3.material.io/components/progress-indicators/overview


---

---
id: "05-07-review-confirmation-and-safe-submission"
title: "Review, Confirmation, and Safe Submission"
category: "05-forms-multistep-flows"
applies_to: "applications, payments, high-impact changes"
tags: ["review", "confirmation", "submission"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
Before a consequential submission, let users review important information, correct it, and understand what the final action will do.

## Why it matters
Review reduces preventable errors and increases confidence when submission has real consequences.

## Look for
- Generic final button for high-stakes action
- No way to edit reviewed information
- Review repeats irrelevant sections

## Review questions
- What is the consequence of submission?
- Can users inspect and change important values before committing?

## Possible improvements
- Provide concise review for consequential tasks
- Use explicit final action labels
- Allow direct editing
- Show a clear confirmation state

## Context and exceptions
Low-risk reversible actions do not need a dedicated review page.

## Sources
- GOV.UK Design System - Check Answers (primary): https://design-system.service.gov.uk/patterns/check-answers/
- Nielsen Norman Group - Preventing User Errors (primary): https://www.nngroup.com/articles/user-mistakes/


# 06-accessibility


---

---
id: "06-01-text-alternatives-for-non-text-content"
title: "Text Alternatives for Non-Text Content"
category: "06-accessibility"
applies_to: "web and app content"
tags: ["accessibility", "alt-text", "non-text"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-standard"
---
## Principle
Meaningful non-text content should have an equivalent text alternative, while decorative content should not create unnecessary noise for assistive technology.

## Why it matters
Users who cannot perceive an image, icon, or chart visually still need its purpose or information.

## Look for
- Meaningful images with no alt text
- Icon-only controls with no accessible name
- Charts with no textual summary

## Review questions
- What information or action does this visual convey?
- Can a nonvisual user get the same essential meaning?

## Possible improvements
- Provide concise alternatives
- Give controls accessible names
- Provide summaries or data alternatives for charts
- Hide purely decorative content from assistive tech

## Context and exceptions
Alternative text should communicate purpose, not mechanically describe every visual detail.

## Sources
- W3C - WCAG 2.2 Quick Reference (primary): https://www.w3.org/WAI/WCAG22/quickref/


---

---
id: "06-02-do-not-rely-on-color-alone"
title: "Do Not Rely on Color Alone"
category: "06-accessibility"
applies_to: "all visual interfaces"
tags: ["accessibility", "color", "status"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-standard"
---
## Principle
Color can reinforce meaning, but important state or distinctions should also use text, shape, iconography, pattern, or another cue.

## Why it matters
Users with color-vision differences or low vision may not perceive color distinctions reliably.

## Look for
- Error indicated only by red
- Selected state only by color
- Chart series distinguished only by hue

## Review questions
- If color disappeared, would the meaning remain?
- Are states identifiable with another cue?

## Possible improvements
- Add labels, icons, patterns, or shape differences
- Use text for critical status
- Provide non-color focus and selection indicators

## Context and exceptions
Color remains useful for rapid scanning. The requirement is redundancy, not avoiding color.

## Sources
- W3C - WCAG 2.2 Quick Reference (primary): https://www.w3.org/WAI/WCAG22/quickref/


---

---
id: "06-03-contrast-and-legibility"
title: "Contrast and Legibility"
category: "06-accessibility"
applies_to: "text, controls, data visualization"
tags: ["accessibility", "contrast", "legibility"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-standard"
---
## Principle
Text, interactive controls, focus indicators, and meaningful graphics need enough contrast to remain perceivable.

## Why it matters
Low contrast harms users with low vision and also reduces readability in common viewing conditions.

## Look for
- Light gray body text
- Active controls look disabled
- Focus ring blends into background
- Chart lines are too faint

## Review questions
- Is important text readable at normal size?
- Can interactive boundaries and focus be perceived?

## Possible improvements
- Use WCAG contrast criteria as a baseline
- Test all interaction states
- Increase contrast for critical information

## Context and exceptions
Brand palettes should be adapted to interaction requirements.

## Sources
- W3C - WCAG 2.2 Quick Reference (primary): https://www.w3.org/WAI/WCAG22/quickref/


---

---
id: "06-04-keyboard-access-and-focus"
title: "Keyboard Access and Focus"
category: "06-accessibility"
applies_to: "web apps, complex controls"
tags: ["accessibility", "keyboard", "focus"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-standard"
---
## Principle
All essential functionality should be operable without a pointer, with logical focus order and a visible, unobscured focus indicator.

## Why it matters
Keyboard access is essential for many users and also benefits power users.

## Look for
- Clickable elements unreachable by keyboard
- Focus jumps unpredictably
- Modal opens without focus management
- Sticky UI covers focused controls

## Review questions
- Can the task be completed with keyboard only?
- Does focus follow a logical order?

## Possible improvements
- Use semantic controls
- Preserve logical tab order
- Manage focus for dialogs
- Keep focus visible
- Avoid keyboard traps

## Context and exceptions
Custom widgets should follow established ARIA keyboard patterns.

## Sources
- W3C - WCAG 2.2 Quick Reference (primary): https://www.w3.org/WAI/WCAG22/quickref/
- W3C - ARIA Authoring Practices Guide (primary): https://www.w3.org/WAI/ARIA/apg/patterns/


---

---
id: "06-05-target-size-and-input-alternatives"
title: "Target Size and Input Alternatives"
category: "06-accessibility"
applies_to: "touch and pointer interfaces"
tags: ["accessibility", "target-size", "motor"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-standard"
---
## Principle
Interactive targets should be large and spaced enough for accurate activation, and essential interactions should not depend on a difficult gesture.

## Why it matters
Small or tightly packed targets increase accidental activation and can exclude users with limited dexterity.

## Look for
- Tiny icon targets
- Adjacent destructive and benign controls
- Drag-only interaction with no alternative

## Review questions
- Can the target be activated reliably?
- Is there an alternative to complex gestures?

## Possible improvements
- Increase hit areas
- Add spacing
- Provide buttons or menus as alternatives to dragging
- Follow WCAG and platform guidance

## Context and exceptions
Data-dense desktop interfaces can be compact while preserving reliable hit areas and keyboard access.

## Sources
- W3C - WCAG 2.2 Quick Reference (primary): https://www.w3.org/WAI/WCAG22/quickref/
- Apple HIG - Accessibility (primary): https://developer.apple.com/design/human-interface-guidelines/accessibility


---

---
id: "06-06-responsive-reflow-and-zoom"
title: "Responsive Reflow and Zoom"
category: "06-accessibility"
applies_to: "responsive web, dashboards"
tags: ["accessibility", "reflow", "responsive"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-standard"
---
## Principle
Content should remain usable when the viewport narrows or text is enlarged without losing essential information.

## Why it matters
Users with low vision often zoom content, and small screens create similar constraints.

## Look for
- Critical columns disappear with no alternative
- Text overlaps when enlarged
- Ordinary content requires two-dimensional scrolling

## Review questions
- What happens at high zoom?
- Can users still access essential information?

## Possible improvements
- Reflow layouts
- Prioritize essential data
- Move secondary details into expandable regions
- Test zoom and browser text resizing

## Context and exceptions
Large data tables may need controlled horizontal scrolling. Preserve orientation and alternatives.

## Sources
- W3C - WCAG 2.2 Quick Reference (primary): https://www.w3.org/WAI/WCAG22/quickref/
- SAP Fiori - Table Overview (primary): https://experience.sap.com/fiori-design-web/table-overview/


---

---
id: "06-07-accessible-forms-and-relationships"
title: "Accessible Forms and Relationships"
category: "06-accessibility"
applies_to: "forms"
tags: ["accessibility", "forms", "semantics"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-standard"
---
## Principle
Labels, instructions, groups, and error relationships should be visually clear and programmatically associated with the relevant controls.

## Why it matters
Visual proximity alone may not communicate relationships to assistive technology.

## Look for
- Visual labels are not programmatically associated
- Radio groups have no group label
- Error text is not connected to the input
- Custom controls have missing state

## Review questions
- Can assistive tech identify the control and its label?
- Are group relationships and errors communicated?

## Possible improvements
- Use native semantic controls where possible
- Associate labels and descriptions
- Group related options semantically
- Expose name, role, value, and state

## Context and exceptions
ARIA should supplement semantics, not replace native elements when a native control fits.

## Sources
- W3C - WCAG 2.2 Quick Reference (primary): https://www.w3.org/WAI/WCAG22/quickref/
- W3C - ARIA Authoring Practices Guide (primary): https://www.w3.org/WAI/ARIA/apg/patterns/


---

---
id: "06-08-accessible-status-and-dynamic-updates"
title: "Accessible Status and Dynamic Updates"
category: "06-accessibility"
applies_to: "async interfaces, notifications, AI outputs"
tags: ["accessibility", "status", "dynamic-content"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-standard"
---
## Principle
Important dynamic status changes should be perceivable without forcing users to hunt for them or unexpectedly moving focus.

## Why it matters
Visual-only updates can be missed, while aggressive focus changes can be disruptive.

## Look for
- Toast visible only visually
- Background process completes silently
- Live region announces excessive low-value changes

## Review questions
- Does the user need to know this update happened?
- Can assistive technology perceive it?

## Possible improvements
- Use appropriate status semantics
- Keep focus stable unless relocation is needed
- Keep important status persistent
- Avoid noisy announcements

## Context and exceptions
Not every minor state change needs an announcement. Prioritize task-relevant updates.

## Sources
- W3C - WCAG 2.2 Quick Reference (primary): https://www.w3.org/WAI/WCAG22/quickref/


# 07-mobile-web-conventions


---

---
id: "07-01-prefer-platform-conventional-interaction"
title: "Prefer Platform-Conventional Interaction"
category: "07-mobile-web-conventions"
applies_to: "mobile apps, native and cross-platform apps"
tags: ["mobile", "platform", "conventions"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
Use platform-standard navigation, controls, gestures, and system behaviors for common tasks unless a custom pattern materially improves the experience.

## Why it matters
Users arrive with learned expectations from the operating system and other apps.

## Look for
- Custom back behavior
- Novel gesture replacing a standard control
- Familiar icons used with unusual meanings

## Review questions
- What would users expect on this platform?
- Does the custom interaction solve a real task problem?

## Possible improvements
- Use convention-aligned patterns
- Keep common system gestures intact
- Use custom interaction only when justified

## Context and exceptions
Cross-platform consistency is useful, but should not override important platform expectations.

## Sources
- Apple HIG - Navigation and Search (primary): https://developer.apple.com/design/human-interface-guidelines/navigation-and-search
- Nielsen Norman Group - Consistency and Standards (primary): https://www.nngroup.com/articles/consistency-and-standards/


---

---
id: "07-02-touch-target-size-and-spacing"
title: "Touch Target Size and Spacing"
category: "07-mobile-web-conventions"
applies_to: "mobile and touch interfaces"
tags: ["mobile", "touch", "target-size"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-standard"
---
## Principle
Touch controls should provide comfortable hit areas and enough separation to reduce accidental activation.

## Why it matters
Fingers are less precise than pointers, and users vary widely in dexterity.

## Look for
- Small unlabeled icons
- Controls packed tightly
- Tiny checkboxes with limited hit areas

## Review questions
- Can a user tap this accurately one-handed?
- Is the whole visible control interactive?

## Possible improvements
- Increase hit regions
- Use comfortable spacing
- Make labels or rows part of the target where appropriate
- Separate destructive actions

## Context and exceptions
Exact dimensions depend on platform and context. Treat minimums as a floor, not an ideal.

## Sources
- Apple HIG - Accessibility (primary): https://developer.apple.com/design/human-interface-guidelines/accessibility
- W3C - WCAG 2.2 Quick Reference (primary): https://www.w3.org/WAI/WCAG22/quickref/


---

---
id: "07-03-top-level-mobile-navigation"
title: "Top-Level Mobile Navigation"
category: "07-mobile-web-conventions"
applies_to: "mobile apps"
tags: ["mobile", "tab-bar", "navigation"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
Persistent top-level navigation should represent a small set of stable peer destinations and remain easy to recognize as navigation.

## Why it matters
Users benefit from quick switching among major areas without losing context.

## Look for
- Actions placed in navigation bar slots
- Too many destinations
- Tab bar hidden during normal section navigation

## Review questions
- Are these true peer destinations?
- Will users switch among them often?

## Possible improvements
- Use tab or navigation bars for core peer areas
- Keep active destination visible
- Move secondary destinations elsewhere

## Context and exceptions
Focused single-purpose flows may not need persistent top-level navigation.

## Sources
- Apple HIG - Tab Bars (primary): https://developer.apple.com/design/human-interface-guidelines/tab-bars
- Google Material Design 3 - Navigation Bar (primary): https://m3.material.io/components/navigation-bar/overview


---

---
id: "07-04-responsive-prioritization-not-shrinking"
title: "Responsive Prioritization, Not Shrinking"
category: "07-mobile-web-conventions"
applies_to: "responsive web and apps"
tags: ["responsive", "mobile", "priority"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
On smaller screens, preserve the task and most important information by reorganizing or disclosing secondary content rather than simply shrinking the desktop layout.

## Why it matters
Small screens reduce simultaneous visibility and increase the cost of scanning dense layouts.

## Look for
- Desktop grid compressed until unreadable
- All table columns forced into narrow width
- Important actions pushed below secondary content

## Review questions
- What information is essential to the mobile task?
- Which details can be moved on demand?

## Possible improvements
- Reorder by task priority
- Use responsive table or card transformations where appropriate
- Move secondary details into drill-down

## Context and exceptions
Some professional workflows are genuinely desktop-first. A reduced mobile scope can be more honest than a compromised full-feature layout.

## Sources
- SAP Fiori - Table Overview (primary): https://experience.sap.com/fiori-design-web/table-overview/
- Apple HIG - Accessibility (primary): https://developer.apple.com/design/human-interface-guidelines/accessibility


---

---
id: "07-05-do-not-depend-on-hover"
title: "Do Not Depend on Hover"
category: "07-mobile-web-conventions"
applies_to: "responsive web, touch devices"
tags: ["hover", "touch", "responsive"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-standard"
---
## Principle
Critical information and essential actions should not require hover because many input methods do not provide persistent hover.

## Why it matters
Touch and keyboard users can miss controls that only appear on pointer hover.

## Look for
- Primary action visible only on row hover
- Tooltip is the only label
- Hover menu has no keyboard or touch equivalent

## Review questions
- Can the task be completed on touch?
- Can focus reveal equivalent information?

## Possible improvements
- Keep critical actions visible or accessible through a clear menu
- Pair hover with focus
- Use persistent labels for essential meaning

## Context and exceptions
Hover can still enhance pointer experiences when an equivalent path exists.

## Sources
- W3C - WCAG 2.2 Quick Reference (primary): https://www.w3.org/WAI/WCAG22/quickref/
- Apple HIG - Accessibility (primary): https://developer.apple.com/design/human-interface-guidelines/accessibility


---

---
id: "07-06-avoid-unnecessary-time-pressure-and-auto-dismiss"
title: "Avoid Unnecessary Time Pressure and Auto-Dismiss"
category: "07-mobile-web-conventions"
applies_to: "mobile and web interfaces"
tags: ["timing", "auto-dismiss", "accessibility"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-standard"
---
## Principle
Do not make important information or actions disappear on short timers when users may need more time to perceive or act.

## Why it matters
Processing speed, motor ability, distraction, and assistive technology can all increase the time needed.

## Look for
- Important toast disappears quickly
- Modal auto-closes during a task
- Critical instructions are transient

## Review questions
- Is the time limit intrinsic to the task?
- Can users pause, extend, or dismiss explicitly?

## Possible improvements
- Keep important status persistent
- Allow explicit dismissal
- Offer pause or extension when timing is required

## Context and exceptions
Some real-time tasks genuinely depend on timing. Make the constraint visible and offer accommodation where feasible.

## Sources
- W3C - WCAG 2.2 Quick Reference (primary): https://www.w3.org/WAI/WCAG22/quickref/
- Apple HIG - Accessibility (primary): https://developer.apple.com/design/human-interface-guidelines/accessibility


# 08-ux-antipatterns


---

---
id: "08-01-hidden-primary-actions"
title: "Hidden Primary Actions"
category: "08-ux-antipatterns"
applies_to: "all interactive products"
tags: ["anti-pattern", "hidden-action", "discoverability"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "established-ux-guideline"
---
## Principle
A high-value action should not be hidden behind an unexpected gesture, obscure icon, hover-only state, or deep menu without a strong reason.

## Why it matters
If users cannot discover the action, its existence does not help them complete the task.

## Look for
- Primary action only on hover
- Icon-only action with weak signifier
- Core workflow hidden in overflow

## Review questions
- Would a first-time user find the action?
- Is hiding justified by frequency or risk?

## Possible improvements
- Increase visibility of the primary action
- Label ambiguous icons
- Hide only secondary actions
- Provide visible alternatives to gestures

## Context and exceptions
Expert tools can hide low-frequency actions to protect density. Do not treat every action as primary.

## Sources
- Nielsen Norman Group - Findability and Discoverability (primary): https://www.nngroup.com/articles/navigation-ia-tests/
- Nielsen Norman Group - Preventing User Errors (primary): https://www.nngroup.com/articles/user-mistakes/


---

---
id: "08-02-ambiguous-calls-to-action"
title: "Ambiguous Calls to Action"
category: "08-ux-antipatterns"
applies_to: "all products"
tags: ["anti-pattern", "cta", "labels"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
Action labels should communicate the outcome, especially when the consequence is important.

## Why it matters
Generic labels force users to infer what will happen.

## Look for
- Several buttons labeled Continue when outcomes differ
- Destructive action labeled vaguely
- Repeated Learn more links

## Review questions
- Can the user predict the result?
- Would the label still make sense out of context?

## Possible improvements
- Use specific task-oriented verbs
- Name the object or outcome where useful
- Make destructive consequences explicit

## Context and exceptions
Simple linear flows can legitimately use Continue when the next step is predictable.

## Sources
- Nielsen Norman Group - Better Link Labels (primary): https://www.nngroup.com/articles/better-link-labels/
- GOV.UK Design System - Check Answers (primary): https://design-system.service.gov.uk/patterns/check-answers/


---

---
id: "08-03-unnecessary-modal-interruption"
title: "Unnecessary Modal Interruption"
category: "08-ux-antipatterns"
applies_to: "web and app interfaces"
tags: ["anti-pattern", "modal", "interruption"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
Do not interrupt the user's flow with a modal when the information or choice can be handled inline or after the current task.

## Why it matters
Frequent interruptions fragment attention and create dismissal work.

## Look for
- Newsletter prompt before value is delivered
- Confirmation for harmless reversible actions
- Nested dialogs

## Review questions
- Does the user need to decide this now?
- Could this be deferred or handled inline?

## Possible improvements
- Move nonurgent prompts later
- Use inline disclosure
- Use undo for low-risk reversible actions

## Context and exceptions
Critical safety, privacy, or irreversible decisions can justify interruption.

## Sources
- Google Material Design 3 - Dialogs (primary): https://m3.material.io/components/dialogs/overview
- Nielsen Norman Group - 10 Usability Heuristics (primary): https://www.nngroup.com/articles/ten-usability-heuristics/


---

---
id: "08-04-overloaded-choice-and-equal-prominence"
title: "Overloaded Choice and Equal Prominence"
category: "08-ux-antipatterns"
applies_to: "menus, dashboards, settings"
tags: ["anti-pattern", "choice-overload", "hierarchy"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "established-ux-guideline"
---
## Principle
Presenting many options with equal visual weight makes prioritization and decision-making harder.

## Why it matters
Users need hierarchy to know what deserves attention now.

## Look for
- Many primary buttons
- Dashboard full of equal-sized KPIs
- Flat menu with dozens of items

## Review questions
- Which choices are most common or important?
- Can users identify a primary path?

## Possible improvements
- Create clear action hierarchy
- Group options
- Use progressive disclosure
- Defer low-value choices

## Context and exceptions
High-density expert tools can show many options, but still need grouping and priority.

## Sources
- Laws of UX - Hick's Law (secondary): https://lawsofux.com/hicks-law/
- Nielsen Norman Group - Progressive Disclosure (primary): https://www.nngroup.com/articles/progressive-disclosure/


---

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


---

---
id: "08-06-repeated-or-redundant-user-work"
title: "Repeated or Redundant User Work"
category: "08-ux-antipatterns"
applies_to: "forms, workflows, enterprise systems"
tags: ["anti-pattern", "redundant-entry", "state"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-standard"
---
## Principle
Do not ask users to re-enter, reselect, or manually repeat information the system already knows unless there is a valid reason.

## Why it matters
Redundant work increases time, error risk, and frustration.

## Look for
- Same data entered multiple times
- Filters reset after viewing detail
- Users rebuild the same view every session

## Review questions
- Does the system already know this?
- Can state be safely preserved?

## Possible improvements
- Carry forward data
- Preserve useful state
- Support saved views for recurring work
- Prepopulate safely

## Context and exceptions
Sensitive or rapidly changing data may need reconfirmation. Make the reason visible.

## Sources
- GOV.UK Design System - Question Pages (primary): https://design-system.service.gov.uk/patterns/question-pages/
- W3C - WCAG 2.2 Quick Reference (primary): https://www.w3.org/WAI/WCAG22/quickref/


# 09-human-ai-interaction


---

---
id: "09-01-set-clear-ai-capabilities-and-boundaries"
title: "Set Clear AI Capabilities and Boundaries"
category: "09-human-ai-interaction"
applies_to: "AI assistants, recommendations, generative features"
tags: ["ai", "capabilities", "expectations"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "research-backed"
---
## Principle
Explain what the AI can help with and the scope of supported tasks before users build unrealistic expectations.

## Why it matters
Users cannot calibrate trust or form useful requests if capabilities are vague.

## Look for
- Generic Ask anything when scope is narrow
- No examples of supported tasks
- Important limits hidden until failure

## Review questions
- Can users tell what the AI is designed to do?
- Are unsupported tasks likely to be mistaken as supported?

## Possible improvements
- Provide concise capability framing
- Show representative examples
- Name important boundaries

## Context and exceptions
Do not overwhelm users with a technical specification. Communicate limits that affect decisions.

## Sources
- Microsoft HAX - Human-AI Interaction Guidelines (research): https://www.microsoft.com/en-us/haxtoolkit/ai-guidelines/


---

---
id: "09-02-communicate-expected-quality-and-uncertainty"
title: "Communicate Expected Quality and Uncertainty"
category: "09-human-ai-interaction"
applies_to: "AI outputs, predictions, recommendations"
tags: ["ai", "uncertainty", "confidence"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "research-backed"
---
## Principle
Help users understand that AI quality varies and communicate uncertainty when it materially affects the decision.

## Why it matters
Without calibration, users may overtrust plausible output or abandon useful automation after one failure.

## Look for
- Definitive language for probabilistic output
- Confidence shown without meaning
- Generated suggestion looks like verified fact

## Review questions
- How costly would an incorrect output be?
- Would confidence or evidence change the user's decision?

## Possible improvements
- Use calibrated language
- Show evidence, confidence, or verification status when useful
- Encourage review for high-impact output

## Context and exceptions
Raw numeric confidence can confuse users if it is not calibrated and explained.

## Sources
- Microsoft HAX - Human-AI Interaction Guidelines (research): https://www.microsoft.com/en-us/haxtoolkit/ai-guidelines/


---

---
id: "09-03-time-ai-assistance-to-the-users-context"
title: "Time AI Assistance to the User's Context"
category: "09-human-ai-interaction"
applies_to: "AI assistants, proactive systems"
tags: ["ai", "proactive", "context"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "research-backed"
---
## Principle
Offer AI assistance when it is relevant to the user's current goal and avoid interrupting when the benefit is low.

## Why it matters
Even useful AI becomes annoying when it appears at the wrong moment.

## Look for
- Proactive prompts unrelated to current work
- AI panel covers primary content
- Suggestions repeat after dismissal

## Review questions
- Is the suggestion relevant now?
- Can the user ignore or dismiss it easily?

## Possible improvements
- Trigger help from task context
- Keep proactive suggestions lightweight
- Respect dismissal
- Allow user-initiated access

## Context and exceptions
Safety-critical systems may need proactive interruption. The threshold should reflect consequence.

## Sources
- Microsoft HAX - Human-AI Interaction Guidelines (research): https://www.microsoft.com/en-us/haxtoolkit/ai-guidelines/


---

---
id: "09-04-match-social-norms-and-mitigate-bias"
title: "Match Social Norms and Mitigate Bias"
category: "09-human-ai-interaction"
applies_to: "conversational AI, recommendations, generated content"
tags: ["ai", "social-norms", "bias"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "research-backed"
---
## Principle
AI behavior should fit the social context and avoid reinforcing harmful stereotypes or biased treatment.

## Why it matters
Language and personalization can influence trust, inclusion, and decisions.

## Look for
- Overly human claims about feelings or intent
- Tone inappropriate for high-stakes context
- Outputs stereotype users

## Review questions
- What relationship is the interface implying?
- Could anthropomorphic cues mislead users?
- Have outputs been tested across diverse inputs?

## Possible improvements
- Use context-appropriate tone
- Avoid false claims of human emotion or certainty
- Test for biased outcomes
- Provide reporting or correction paths

## Context and exceptions
Warm conversational tone can be useful. The issue is misleading social framing or unequal treatment.

## Sources
- Microsoft HAX - Human-AI Interaction Guidelines (research): https://www.microsoft.com/en-us/haxtoolkit/ai-guidelines/
- Microsoft Inclusive Design (primary): https://inclusive.microsoft.design/


---

---
id: "09-05-make-ai-easy-to-invoke-and-dismiss"
title: "Make AI Easy to Invoke and Dismiss"
category: "09-human-ai-interaction"
applies_to: "AI assistants, copilots, contextual AI"
tags: ["ai", "invocation", "dismissal", "control"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "research-backed"
---
## Principle
Users should be able to intentionally start, stop, dismiss, or leave AI assistance without losing control of the underlying task.

## Why it matters
AI that is hard to invoke is undiscoverable; AI that is hard to dismiss feels intrusive.

## Look for
- AI activates unexpectedly
- Dismissed assistant reopens
- No obvious way to exit AI mode

## Review questions
- Can users start assistance when needed?
- Can they leave without losing work?

## Possible improvements
- Provide a clear entry point
- Keep exit actions visible
- Preserve underlying task state
- Respect dismissal

## Context and exceptions
Some integrated AI features do not need a separate mode, but generated changes still need clear user control.

## Sources
- Microsoft HAX - Human-AI Interaction Guidelines (research): https://www.microsoft.com/en-us/haxtoolkit/ai-guidelines/


---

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


---

---
id: "09-07-scope-ai-behavior-when-unsure"
title: "Scope AI Behavior When Unsure"
category: "09-human-ai-interaction"
applies_to: "AI automation, assistants"
tags: ["ai", "uncertainty", "clarification"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "research-backed"
---
## Principle
When the system lacks enough confidence or context, reduce the scope of action, ask for clarification, or defer to the user.

## Why it matters
Acting broadly under uncertainty can turn a small prediction error into a large user-impacting error.

## Look for
- AI performs irreversible action from ambiguous input
- Assistant guesses missing critical parameters
- Low-confidence prediction treated as final

## Review questions
- What happens when the system is unsure?
- Can it ask one focused question?

## Possible improvements
- Ask for clarification
- Suggest instead of execute when risk is high
- Limit action scope
- Require confirmation for consequential uncertain actions

## Context and exceptions
Repeated clarification becomes frustrating. Ask only for information that materially changes the outcome.

## Sources
- Microsoft HAX - Human-AI Interaction Guidelines (research): https://www.microsoft.com/en-us/haxtoolkit/ai-guidelines/


---

---
id: "09-08-explain-ai-decisions-when-explanation-helps-action"
title: "Explain AI Decisions When Explanation Helps Action"
category: "09-human-ai-interaction"
applies_to: "recommendations, rankings, high-impact AI"
tags: ["ai", "explainability", "trust"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "research-backed"
---
## Principle
Provide enough explanation for users to understand why a result appeared when that knowledge helps them judge or act.

## Why it matters
Explanations can support trust calibration, correction, and accountability.

## Look for
- Opaque recommendation with high consequence
- Explanation is generic
- Technical model details shown instead of user-relevant factors

## Review questions
- What decision does the user need to make?
- Which factors would help them verify or correct it?

## Possible improvements
- Show user-relevant factors or evidence
- Connect explanation to actionable correction
- Keep technical detail optional

## Context and exceptions
Not every low-risk AI output needs an explanation. Explanations should be useful and proportionate.

## Sources
- Microsoft HAX - Human-AI Interaction Guidelines (research): https://www.microsoft.com/en-us/haxtoolkit/ai-guidelines/


---

---
id: "09-09-memory-personalization-and-adaptation-need-control"
title: "Memory, Personalization, and Adaptation Need Control"
category: "09-human-ai-interaction"
applies_to: "AI assistants, personalized systems"
tags: ["ai", "memory", "personalization"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "research-backed"
---
## Principle
Remember useful context and adapt cautiously, while making persistence and consequences understandable and controllable.

## Why it matters
Personalization can reduce repeated work, but hidden memory can surprise users and make errors persist.

## Look for
- System remembers sensitive context unexpectedly
- Wrong preference keeps influencing results
- No way to reset learned behavior

## Review questions
- What is remembered?
- Can users correct or reset it?
- Is adaptation gradual and visible enough?

## Possible improvements
- Make persistence expectations clear
- Allow correction and reset
- Adapt gradually
- Provide global controls for meaningful personalization

## Context and exceptions
Control should match the persistence, sensitivity, and impact of learned behavior.

## Sources
- Microsoft HAX - Human-AI Interaction Guidelines (research): https://www.microsoft.com/en-us/haxtoolkit/ai-guidelines/


---

---
id: "09-10-collect-granular-feedback-and-communicate-consequences"
title: "Collect Granular Feedback and Communicate Consequences"
category: "09-human-ai-interaction"
applies_to: "AI outputs, learning systems"
tags: ["ai", "feedback", "learning"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "research-backed"
---
## Principle
Let users give specific feedback about an AI result and clarify what that feedback will affect.

## Why it matters
Binary feedback often lacks enough signal for correction, while unclear learning consequences create false expectations.

## Look for
- Thumbs up/down with no way to indicate issue
- Correction has no visible effect
- Feedback implies personalization when none occurs

## Review questions
- What does feedback change?
- Can users identify the problematic part?

## Possible improvements
- Offer targeted correction where useful
- Explain whether feedback affects current or future behavior
- Separate local correction from global preferences

## Context and exceptions
Keep feedback lightweight for low-value interactions. Granularity should reflect how actionable the signal is.

## Sources
- Microsoft HAX - Human-AI Interaction Guidelines (research): https://www.microsoft.com/en-us/haxtoolkit/ai-guidelines/


# 10-complex-enterprise-systems


---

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


---

---
id: "10-02-design-data-density-around-task-frequency"
title: "Design Data Density Around Task Frequency"
category: "10-complex-enterprise-systems"
applies_to: "enterprise apps, professional tools"
tags: ["enterprise", "density", "expert-users"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
Professional interfaces can be dense when the information is relevant and repeatedly used, but density still needs hierarchy, alignment, and access to detail.

## Why it matters
Experts may prefer high information throughput, while clutter from low-value data still slows scanning.

## Look for
- Every field is visible because it exists
- Large empty cards around compact data
- Dense table with no priority or grouping

## Review questions
- Which fields drive decisions?
- What is referenced constantly versus occasionally?

## Possible improvements
- Prioritize high-frequency fields
- Use compact consistent spacing
- Allow column or view customization
- Move low-frequency details into detail views

## Context and exceptions
Do not apply consumer-style spaciousness blindly to high-frequency operational tools.

## Sources
- SAP Fiori - Table Overview (primary): https://experience.sap.com/fiori-design-web/table-overview/
- IBM Carbon - Data Table (primary): https://carbondesignsystem.com/components/data-table/


---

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


---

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


---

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


---

---
id: "10-06-saved-views-variants-and-personalization"
title: "Saved Views, Variants, and Personalization"
category: "10-complex-enterprise-systems"
applies_to: "repeated enterprise workflows"
tags: ["enterprise", "saved-view", "personalization"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
Let frequent users preserve meaningful combinations of filters, columns, sort, or display settings when they repeatedly return to the same task.

## Why it matters
Rebuilding the same workspace wastes time and increases inconsistency.

## Look for
- Same filters reapplied daily
- Column layout resets every session
- Current saved view is unclear

## Review questions
- Which configurations repeat?
- Should a view be personal, team-wide, or default?

## Possible improvements
- Support named saved views
- Indicate active configuration
- Allow reset to default
- Separate personal and shared presets when relevant

## Context and exceptions
Saved views add management overhead. Use them when configuration cost is meaningful.

## Sources
- SAP Fiori - Filter Bar (primary): https://experience.sap.com/fiori-design-web/filter-bar/


---

---
id: "10-07-combine-analysis-and-action-carefully"
title: "Combine Analysis and Action Carefully"
category: "10-complex-enterprise-systems"
applies_to: "analytical enterprise tools"
tags: ["enterprise", "analytics", "transactional"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
When users need to identify an issue in data and act on the underlying object, connect analysis and transactional actions without making the view chaotic.

## Why it matters
Separating analysis and action into unrelated systems adds context switching.

## Look for
- Dashboard reveals issue but offers no path to records
- Actions appear everywhere with no hierarchy
- Chart and table have different filter states

## Review questions
- What decisions should the analysis lead to?
- Can users reach affected records directly?

## Possible improvements
- Link findings to underlying objects
- Keep filter context consistent
- Prioritize a few relevant actions
- Allow drill-down and return without losing state

## Context and exceptions
Some dashboards are for monitoring only. Do not force transactional actions into every analytical view.

## Sources
- SAP Fiori - Analytical List Page (primary): https://experience.sap.com/fiori-design-web/analytical-list-page/
- IBM Carbon - Dashboards (primary): https://carbondesignsystem.com/data-visualization/dashboards/


# 11-dashboards-data-visualization


---

---
id: "11-01-choose-dashboard-type-presentation-or-exploration"
title: "Choose Dashboard Type: Presentation or Exploration"
category: "11-dashboards-data-visualization"
applies_to: "dashboards"
tags: ["dashboard", "presentation", "exploration"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
Decide whether the primary job is to communicate status at a glance or let users explore data, then design interaction depth accordingly.

## Why it matters
Presentation and exploration dashboards have different information and interaction needs.

## Look for
- Static KPI board overloaded with filters
- Exploration tool with no drill-down
- Monitoring dashboard requires many clicks to understand status

## Review questions
- Is the user mainly monitoring or investigating?
- What decisions follow from the dashboard?

## Possible improvements
- Use strong summary hierarchy for presentation dashboards
- Provide filtering and drill-down for exploration
- Separate summary and exploration layers when both are needed

## Context and exceptions
Many products need both modes, but one screen should not try to do both equally.

## Sources
- IBM Carbon - Dashboards (primary): https://carbondesignsystem.com/data-visualization/dashboards/


---

---
id: "11-02-prioritize-kpis-and-visual-hierarchy"
title: "Prioritize KPIs and Visual Hierarchy"
category: "11-dashboards-data-visualization"
applies_to: "dashboards, reporting"
tags: ["dashboard", "kpi", "hierarchy"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
Place the most decision-relevant measures where they are noticed first and give them stronger emphasis than supporting detail.

## Why it matters
A dashboard should direct attention rather than make users scan every tile equally.

## Look for
- All cards have equal weight
- Secondary metrics above primary KPIs
- Critical status buried below the fold

## Review questions
- What should the user notice first?
- Which metrics drive action?

## Possible improvements
- Rank metrics by decision value
- Use size and position intentionally
- Group supporting detail under primary measures
- Reduce competing decoration

## Context and exceptions
Importance can vary by role, so configurable or role-specific hierarchy may be appropriate.

## Sources
- IBM Carbon - Dashboards (primary): https://carbondesignsystem.com/data-visualization/dashboards/
- Microsoft Power BI - Dashboard Design Tips (primary): https://learn.microsoft.com/en-us/power-bi/create-reports/service-dashboards-design-tips


---

---
id: "11-03-limit-metrics-to-what-supports-the-decision"
title: "Limit Metrics to What Supports the Decision"
category: "11-dashboards-data-visualization"
applies_to: "dashboards"
tags: ["dashboard", "metrics", "clutter"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
Do not include a metric simply because it is available. Every measure should support monitoring, diagnosis, or a likely decision.

## Why it matters
Extra metrics increase scanning cost and weaken the prominence of what matters.

## Look for
- Dashboard mirrors database schema
- Multiple versions of the same KPI
- Tiles added because there is empty space

## Review questions
- What decision or question does this metric support?
- Would removing it harm the task?

## Possible improvements
- Remove low-value metrics
- Move secondary detail into drill-down
- Group related measures
- Use task-specific views when audiences differ

## Context and exceptions
Exploration dashboards can expose more measures, but still need a clear starting point.

## Sources
- IBM Carbon - Dashboards (primary): https://carbondesignsystem.com/data-visualization/dashboards/
- Microsoft Power BI - Dashboard Design Tips (primary): https://learn.microsoft.com/en-us/power-bi/create-reports/service-dashboards-design-tips


---

---
id: "11-04-choose-visualizations-by-analytical-task"
title: "Choose Visualizations by Analytical Task"
category: "11-dashboards-data-visualization"
applies_to: "charts, reports, dashboards"
tags: ["data-viz", "chart-choice", "comparison"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
Select chart forms based on the comparison, trend, distribution, relationship, or composition users need to understand, not for visual variety.

## Why it matters
Familiar encodings are often easier to compare accurately than decorative forms.

## Look for
- Pie charts with many categories
- 3D charts
- Different chart types for equivalent comparisons
- Gauge where a simple value would be clearer

## Review questions
- What question should the chart answer?
- What values need precise comparison?
- Would a table communicate the task better?

## Possible improvements
- Use bars for categorical comparison
- Use lines for ordered trends
- Use tables for exact values and row comparison
- Avoid decorative chart variety

## Context and exceptions
Specialized domains may use established expert chart types that should be preserved when they support interpretation.

## Sources
- Microsoft Power BI - Dashboard Design Tips (primary): https://learn.microsoft.com/en-us/power-bi/create-reports/service-dashboards-design-tips
- IBM Carbon - Dashboards (primary): https://carbondesignsystem.com/data-visualization/dashboards/


---

---
id: "11-05-keep-color-assignments-consistent-and-meaningful"
title: "Keep Color Assignments Consistent and Meaningful"
category: "11-dashboards-data-visualization"
applies_to: "dashboards, multi-chart views"
tags: ["data-viz", "color", "consistency"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-standard"
---
## Principle
Use color consistently for the same concept across a dashboard and avoid arbitrary semantic changes between charts.

## Why it matters
Users build a visual mapping between color and meaning. Inconsistency forces repeated interpretation.

## Look for
- Same category changes color across charts
- Red means error in one place and neutral data elsewhere
- Too many saturated colors

## Review questions
- Does a color keep the same meaning across related views?
- Can users distinguish series without color alone?

## Possible improvements
- Create stable series-to-color mapping
- Reserve semantic colors for status
- Use labels or other cues alongside color
- Reduce palette variety

## Context and exceptions
Too many categorical colors may indicate the visualization itself needs restructuring.

## Sources
- IBM Carbon - Dashboards (primary): https://carbondesignsystem.com/data-visualization/dashboards/
- W3C - WCAG 2.2 Quick Reference (primary): https://www.w3.org/WAI/WCAG22/quickref/


---

---
id: "11-06-synchronize-linked-charts-and-filters"
title: "Synchronize Linked Charts and Filters"
category: "11-dashboards-data-visualization"
applies_to: "exploration dashboards"
tags: ["dashboard", "linked-charts", "filters"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
When multiple views represent the same filtered dataset, interactions such as filter, selection, and zoom should have predictable effects across related views.

## Why it matters
Unsynchronized views can lead users to compare data from different states without realizing it.

## Look for
- Chart filtered but table is not
- Global and local filters look identical
- Selection scope is unclear

## Review questions
- Which views share the same data context?
- Is filter scope visible?

## Possible improvements
- Synchronize truly linked views
- Make global versus local filters distinct
- Show active state clearly
- Preserve context during drill-down

## Context and exceptions
Not every chart should be linked. Independent views should clearly communicate their separate scope.

## Sources
- IBM Carbon - Dashboards (primary): https://carbondesignsystem.com/data-visualization/dashboards/
- SAP Fiori - Analytical List Page (primary): https://experience.sap.com/fiori-design-web/analytical-list-page/


---

---
id: "11-07-use-annotations-and-context-to-explain-meaning"
title: "Use Annotations and Context to Explain Meaning"
category: "11-dashboards-data-visualization"
applies_to: "charts, monitoring dashboards"
tags: ["data-viz", "annotation", "context"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
Provide labels, targets, thresholds, annotations, and units when they help users interpret why a value matters, not only what the value is.

## Why it matters
A number without context can be technically correct but useless for decisions.

## Look for
- KPI has no unit or time range
- Spike shown with no event context
- Target not visible

## Review questions
- What baseline or target makes this meaningful?
- Does the user know the time period and unit?

## Possible improvements
- Show units and time range
- Add targets or reference lines
- Annotate significant events sparingly
- Use descriptive titles

## Context and exceptions
Too many annotations obscure the data. Use them only for decision-relevant context.

## Sources
- IBM Carbon - Dashboards (primary): https://carbondesignsystem.com/data-visualization/dashboards/
- Microsoft Power BI - Dashboard Design Tips (primary): https://learn.microsoft.com/en-us/power-bi/create-reports/service-dashboards-design-tips


---

---
id: "11-08-design-data-visualization-for-accessibility"
title: "Design Data Visualization for Accessibility"
category: "11-dashboards-data-visualization"
applies_to: "charts, dashboards"
tags: ["data-viz", "accessibility", "charts"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-standard"
---
## Principle
Ensure important chart information is not available only through color or geometry and provide keyboard, screen-reader, or tabular alternatives where needed.

## Why it matters
Visualization can exclude users when underlying values and relationships are inaccessible.

## Look for
- No textual summary
- Series identified only by color
- Interactive points reachable only by mouse
- Tooltip is the only place exact values appear

## Review questions
- Can users access essential values without relying on vision?
- Are interactions keyboard accessible?

## Possible improvements
- Provide meaningful title and summary
- Offer accessible data table where appropriate
- Use redundant series cues
- Give interactive controls accessible names

## Context and exceptions
An accessible table complements rather than replaces a useful chart.

## Sources
- W3C - WCAG 2.2 Quick Reference (primary): https://www.w3.org/WAI/WCAG22/quickref/
- IBM Carbon - Data Table Accessibility (primary): https://carbondesignsystem.com/components/data-table/accessibility/


---

---
id: "11-09-preserve-detail-on-demand-without-losing-overview"
title: "Preserve Detail-on-Demand Without Losing Overview"
category: "11-dashboards-data-visualization"
applies_to: "analytical dashboards"
tags: ["dashboard", "drill-down", "context"]
chunk_strategy: "standalone_semantic_unit"
evidence_level: "official-guideline"
---
## Principle
Let users drill into a subset or record while preserving broader analytical context and a clear path back.

## Why it matters
Exploration breaks down when every drill-down resets filters, selections, or orientation.

## Look for
- Drill-down loses filters
- No clear back path
- Returning resets analytical state

## Review questions
- Can users investigate an anomaly without rebuilding the view?
- Is parent context recoverable?

## Possible improvements
- Preserve filters and selections
- Use contextual drill-down
- Provide a clear return path
- Keep global state stable unless intentionally changed

## Context and exceptions
Deep analysis may warrant a full-page transition. The requirement is continuity of context.

## Sources
- SAP Fiori - Analytical List Page (primary): https://experience.sap.com/fiori-design-web/analytical-list-page/
- IBM Carbon - Dashboards (primary): https://carbondesignsystem.com/data-visualization/dashboards/

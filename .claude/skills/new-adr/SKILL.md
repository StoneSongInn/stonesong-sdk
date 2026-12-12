---
name: new-adr
description: Record an architecture decision as a numbered ADR in docs/adr/. Use when a change sets or alters a project-wide rule, contract, dependency, or structure.
---

# Record an architecture decision

Write an ADR when a decision constrains future work: a new cross-language
contract, a change to the layer structure, an exception to the zero-dependency
policy, a versioning or release rule. Routine implementation choices do not
need one.

1. `make adr TITLE="Short imperative title"` creates
   `docs/adr/NNNN-short-imperative-title.md` with status "Proposed".
2. Fill in Context, Decision, and Consequences. The Decision section must be
   specific enough that compliance can be checked.
3. Set the status to "Accepted" once the user agrees. To replace an earlier ADR,
   mark the old one "Superseded by ADR-NNNN" rather than editing its decision.
4. If the decision affects contributors or users, update `CLAUDE.md`,
   `CONTRIBUTING.md`, or the relevant `wiki/` page in the same change.

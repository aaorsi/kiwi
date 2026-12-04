---
name: kiwi-codebase
description: Review an existing project's codebase before Kiwi clarifies an extension or plans changes, and save a source-backed handoff.
---

# Understand the existing codebase

Read the original request and the target repository's instructions. Use existing code or available project documentation. If the relevant material is unclear or absent, record a `codebase-review` question asking where to find it and wait. Accept documentation the user supplies and cite its input ID when it is outside the repository. Establish what the project does, how work enters it, and which parts are relevant to the request. Inspect the documented setup, language and dependency manifests, current code entry points, and existing tests. Trace the relevant behavior from its normal entry point to the component that owns it. For a monorepo, focus on the relevant package and any shared interfaces it relies on.

Keep this review read-only. Use repository-relative evidence from code, tests, or documentation. Distinguish what you observed directly, what a command actually verified, and what still needs investigation. Record documented build and test commands with their verification status. Include boundaries or conventions that constrain the extension and existing behavior it should preserve.

Submit a `codebase-review` result with the overview, relevant behavior, entry points, constraints, verification, unknowns, and evidence. Read [the Kiwi command contract](../kiwi/references/contract.md#action-results) for the payload. Kiwi writes the codebase handoff and the first user update. Then continue into clarification, using the handoff to focus questions on decisions the code cannot answer.

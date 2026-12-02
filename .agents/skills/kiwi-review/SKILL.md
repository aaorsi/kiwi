---
name: kiwi-review
description: Review a Kiwi project's current progress, mockup, or runnable prototype and apply user-requested revisions to the project context at any point.
---

# Review and revise Kiwi work

Use this skill when the user wants to inspect progress, give feedback on a mockup or prototype, correct Kiwi's understanding, or revise the plan. Open `.kiwi/context/resume.md` and the relevant handoff, latest one-pager, or artifact. Inspect what actually exists and distinguish demonstrated behavior from plans and assumptions. If the user asks only for an assessment, report your findings and log their message as a `note`.

For a requested change, capture the full message verbatim in a `revision` input. Include the interpreted request in `text`, a stable ID, and the artifact or phase when known. Set `authorized` when the user actually asked to make the change. Read [the command contract](../kiwi/references/contract.md#review-and-revise) for the payloads and [the Kiwi launcher](../../../run_kiwi.py) for running the CLI in the target repository.

1. On a legacy feedback `triage`, use the existing correction, planned work, or scope-change payload. On a revision `triage`, identify what changed, which assumptions or accepted checks it affects, and what can be kept. If the choice is unclear and consequential, ask one specific question, record `needs-input`, and list affected phases when you can isolate them. Preserve independent work. Use `revision-answer` for the subsequent reply.
2. For an authorized revision, write the updated understanding as a complete statement when the goal changes. Record changes to assumptions, Key Decisions, Knowledge Gaps, or delivery phases as needed. Choose the earliest affected stage explicitly when a stage should be rerun. Correct a narrow issue in the relevant phase and reopen dependent checks where the change can invalidate them.
3. Read the regenerated context and tell the user what changed and where work continues. Reuse applicable checkpoints and artifacts. Continue through the orchestrator when the user asked for a modification. Preserve the user's requested review or pause boundaries.

Kiwi writes the current context from its saved state. Submit changes through the CLI so the updated handoff, resume page, and revision log carry the same decision into the next session. Historical inputs, one-pagers, and delivery records remain available.

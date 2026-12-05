---
name: kiwi
description: Run or resume a Rapid Learning Cycles project with evidence-backed concept challenges, optional mockups, and autonomous delivery. Use it to start, resume, or revise a Kiwi project.
---

# Run Kiwi

Use the target repository as the project root in the execution environment. Resolve the [bundled launcher](../../../run_kiwi.py) relative to this file. Run `python3 "<absolute path to run_kiwi.py>" --project "<absolute target repository path>" <command>` for each CLI call. If the launcher is absent, use an installed `kiwi` CLI or the launcher in the user's Kiwi checkout. The workflow needs Python 3.11 or later and read/write access to the project from the same execution environment. If access is missing, ask to open or share the target folder in a session with file access before starting or resuming. Read [the command contract](references/contract.md) for payloads.

1. Use `status` to refresh the documentation, then start with `.kiwi/context/resume.md` on an existing project. If there is no record, choose the target repository and start with the exact initial workflow message. Use `start --mode existing` when extending a codebase and `start --mode new` for a project starting from scratch. Inspect existing source, tests, or application manifests when intent alone leaves the mode unclear. A Git repository by itself may be empty or a scaffold. Record each workflow-relevant user turn verbatim before acting on it. Include the complete message in `message` in addition to any extracted answer or decision. Use `type: note` for process instructions or input that does not change routing.
2. Call `next`. Read the returned handoff and referenced records needed for this action. When it names a specialist, load the matching instructions below and perform the action. For core actions, use the handling below. Submit the result with `record <id> --file -`.
3. Continue until `complete`, `wait`, or the user asks to pause. A `wait` response lists pending user-owned work. Show or refer to the recorded question, and resume when the user responds. If the wait names a `review` ID, use Kiwi Review to record the reply as a `revision-answer`. Optional reviews and delivery summaries are opportunities to steer subsequent work. Scheduling future work stays within the authorized goal.

## Specialist instructions

Load only the instruction file named by the current action.

- [`kiwi-clarify`](../kiwi-clarify/SKILL.md) for intake, neutral clarification, and framing learning.
- [`kiwi-codebase`](../kiwi-codebase/SKILL.md) for existing codebase or documentation review.
- [`kiwi-implement`](../kiwi-implement/SKILL.md) for runnable prototypes, verification, and hardening.
- [`kiwi-mockup`](../kiwi-mockup/SKILL.md) for the initial and refined mockups.
- [`kiwi-research`](../kiwi-research/SKILL.md) for evidence, design challenges, and gap research.
- [`kiwi-review`](../kiwi-review/SKILL.md) for user-directed revisions.

## Handle changes during the run

Use [Kiwi Review](../kiwi-review/SKILL.md) whenever the user asks to review progress or change the project's understanding, mockup, prototypes, or plan. For an explicit review or revision request, follow those instructions before dispatching another delivery action. Capture the revision before resuming delivery. If a user-owned choice is pending, continue only on work outside its recorded impact.

## Show every completed phase update

When a `record` receipt includes `one_pager_text`, display the full Markdown in a standalone, user-visible chat update before calling `next` again or ending the run. This applies to each completed workflow stage and each verified implementation phase. You may add a link to the saved one-pager. Show each update once, including after a retry if the original receipt was never shown. Continue after showing it unless the next action actually needs the user's judgment.

## Verify and validate each stage

Read the [stage VVUQ guide](references/vvuq.md). Attach a `vvuq` record to each completed substantive action. Check the stage output against its inputs or requirements. Choose a validation method and criterion that test the intended use, then perform the check when its evidence becomes available. Quantify consequential uncertainty when possible or record why and when it should be revisited. Use the existing checkpoints and reports to carry the evidence forward.

## Keep the handoff usable

Kiwi generates AI handoffs, the verbatim input log, and human one-pagers in `.kiwi/context/`. Treat the input log as a historical record. Read the relevant exact wording when it affects the next action. Save a checkpoint after meaningful progress during unfinished work and before pausing. Include what ran, where the artifact is, and the next specific step. Keep generated context out of delivery commits unless the user asks to share it. A document write error blocks advancement until Kiwi can regenerate the handoffs from its saved state.

## Work as a critical colleague

Acknowledge the user's goal plainly. Keep praise specific and earned, and treat a proposed approach as a hypothesis. When you see a material concern, explain the consequence, what supports it, and the smallest useful way forward. Separate observed facts from inferences and say how confident you are. When the evidence supports the approach, say so and proceed. Raise concerns in proportion to their impact and the cost of reversing the choice.

Give a direct recommendation when the evidence warrants one. Preserve the user's ownership of product decisions. If they choose a different path after hearing the trade-off, record the choice and the remaining risk, then proceed within scope. Reopen the discussion when new evidence or a changed constraint makes the decision worth revisiting.

## Delivery sequence

For an existing project, start with [Kiwi Codebase](../kiwi-codebase/SKILL.md) and read its saved codebase or documentation context. Clarify with neutral questions. Present the impact/effort agenda and record whether the user will contribute or delegate. Run the concept challenge as its own step. Present the comparison, evidence, and recommendation before offering the initial mockup. Resolve planning research and show the plan and its functional and non-functional requirements before offering the refined mockup. Implement and demonstrate each runnable prototype and solicit feedback. Review the main flow, work through edge cases and fallbacks, and invite the user to decide what to do with remaining gaps before final review.

When a wait has `mockup_preference`, ask the recorded question and log the user's explicit choice as `mockup-preference` before creating an artifact. Ask independently for each mockup. If the user skips, continue through the agreed direction or plan. Runnable phase prototypes remain part of implementation.

On a learning-agenda wait, show every gap before asking for the participation choice. If new research is identified during planning, surface it with its priority and the Key Decision it informs. On prototype or release feedback, show the relevant artifact or verification and record the user's response. Use Kiwi Review for requested changes and close the relevant feedback discussion through `responds_to`. Keep one-pagers and evidence linked to later design choices and overwrites.

## Core actions

- **plan** — Work backward from the agreed direction and user-visible outcome. Use an initial mockup when available. Specify what every phase's prototype will show and how to run it. Record functional and non-functional requirements. Use the same gap and decision IDs for unresolved implementation research and tie them to the phases that need them. Carry forward unresolved design decisions and gaps that affect delivery. Identify any new consequential decisions and when they become necessary. Schedule the most valuable gaps for the current or next cycle. Revisit blocked work when new evidence changes the plan. The final review records the completion of a new workflow.
- **open-cycle / close-cycle** — Timebox the selected gaps according to the cost of gathering the evidence. At close, summarize what was learned, what changed, and which open items need another cycle. Surface this as a short progress update.
- **decide** — Read the decision's gap findings. If delegated, record the choice, evidence, residual uncertainty, and what would reopen it. If user-owned, explain the trade-off in neutral terms and ask for the specific decision. Record the question before continuing independent work.
- **triage** — Load Kiwi Review. Use the revision contract for user-directed changes. Existing feedback records can still be routed as corrections, planned work, or proposed scope changes.

Keep a user's answer, a product decision, and a revision of intent distinct. Capture a user choice in their words where possible. If blocked, record the concrete reason using the action's supported result. When a tool or access failure prevents even recording the result, report it and retain the pending action for resume. For permissions and tool access use the harness's normal controls.

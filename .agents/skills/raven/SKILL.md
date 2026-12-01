---
name: raven
description: Run or resume a Rapid Learning Cycles project with early prototypes, evidence-backed decisions, and autonomous delivery through the Raven Python CLI.
---

# Run Raven

Use the target repository as the project root. Run `raven` if installed, or `python3 -m raven` from the Raven checkout. Use `--project <root>` when necessary. Read [the command contract](references/contract.md) for payloads.

1. Use `status` to recover context. Start a new record with the user's original intent if needed. Record new user input against the question, decision, or artifact it actually addresses.
2. Call `next`. When it names a specialist skill, load that skill from the same installation and perform the action. For core actions, use the handling below. Submit the result with `record <id> --file -`.
3. Continue until `complete`, `wait`, or the user asks to pause. A `wait` response lists pending user-owned work. Show or refer to the recorded question, and resume when the user responds. Optional reviews and delivery summaries are opportunities to steer subsequent work. Scheduling future work stays within the authorized goal.

## Core actions

- **plan** — Work backward from the next user-visible slice. Identify consequential decisions and when they become necessary. Schedule the most valuable gaps for the current or next cycle. Revisit blocked work when new evidence changes the plan. Finish when the agreed delivery is verified.
- **open-cycle / close-cycle** — Timebox the selected gaps according to the cost of gathering the evidence. At close, summarize what was learned, what changed, and which open items need another cycle. Surface this as a short progress update.
- **decide** — Read the decision's gap findings. If delegated, record the choice, evidence, residual uncertainty, and what would reopen it. If user-owned, explain the trade-off in neutral terms and ask for the specific decision. Record the question before continuing independent work.
- **triage** — Compare feedback with the released slice's agreed checks and the existing plan. Record a missed commitment as a correction, link already-planned work to its slice, or record a scope change. Add new work only when the user actually authorized it. Reopen a decision when evidence or intent changes its basis.

Keep a user's answer, a product decision, and a revision of intent distinct. Capture a user choice in their words where possible. If blocked, record the concrete reason using the action's supported result. When a tool or access failure prevents even recording the result, report it and retain the pending action for resume. For permissions and tool access use the harness's normal controls.

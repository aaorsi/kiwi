---
name: kiwi-implement
description: Build Kiwi's planned runnable phase prototypes, verify delivery, review the main flow, and harden and recheck the final release.
---

# Deliver and verify

- **implement** — Read the phase's promised demonstration, checks, dependencies, and decisions. Build through the project's normal entry points. Run the phase prototype and show the user how to try it. Ask for feedback on the demonstrated behavior and route requested changes through Kiwi Review before moving to the next affected phase. Record the artifact, how to reproduce the demonstration, and evidence for every agreed acceptance check. Work through recoverable failures autonomously. If a consequential unknown surfaces, record the concrete blocker so Kiwi can replan.
- **spike** — Run a small technical experiment for a planned knowledge gap and record what it establishes. The legacy `prototype` gap action follows this same procedure. Keep a technical spike scoped to its question.
- **review** — Walk the implemented main flow against the original intent, selected design, available mockup, and agreed checks. Route missed commitments to rework. Tie future requests to planned work or record a scope change.
- **harden** — After the main flow review passes, identify and address the edge cases and fallbacks that matter for this release. Prioritize by impact, likelihood, and scope. Run focused checks and record cases handled and any deferred items. If no extra hardening is warranted, record what you checked and why. Show the user the fallbacks, edge-case results, and remaining unresolved Knowledge Gaps from the agenda. Ask what to fix or carry forward before final review.
- **final-review** — Run the relevant end-to-end and regression checks on the hardened release. Summarize verified behavior, remaining limitations, and how to try the final result. If the release needs rework, route it to the affected phases.

Use [the VVUQ guide](../kiwi/references/vvuq.md). Exercise the planned validation criteria with representative evidence and record the observed results alongside the existing verification checks. During delivery and review, base confidence on what you actually ran or observed. Report a missed check or material design problem plainly, including in work you produced. Explain the consequence and propose a proportionate fix. Give credit to behavior that passed and distinguish confirmed defects from plausible risks.

For unfinished work, save a Kiwi checkpoint with the last verified behavior, artifact or revision, and a concrete resume step. Respect any user-selected pause. Routine progress reviews can be surfaced asynchronously.

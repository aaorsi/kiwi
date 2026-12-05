# Kiwi CLI contract

Commands accept `--project <directory>` before the verb. Files use UTF-8. A filename of `-` reads standard input. Shell heredocs should use a quoted delimiter.

- `kiwi start --mode new --intent-file -` stores the original user message and starts clarification. Use `--mode existing` to start with the codebase review. Leaving out the mode keeps the default `new` behavior.
- `kiwi status` prints a compact handoff. Add `--json` to inspect evidence and IDs.
- `kiwi next` returns an action, its target, and the skill that handles it. `complete` and `wait` have no action ID.
- `kiwi record <id> --file -` accepts a JSON object. Retrying the same result is safe.
- `kiwi record input --file -` records a new user message. It supersedes the pending action so routing can respond to the new information. Consult the workspace and reuse completed work when reissuing an action. Use `type: note` to log user input without changing the pending action.

## Session documents and checkpoints

`status` and `next` regenerate missing context files from SQLite. `next` returns `context.resume` and the relevant handoff path when available. Stage-completion receipts return the historical `one_pager` and the AI `handoff`, both relative to the target repository. The receipt also returns `one_pager_text`, ready to render in chat. Show its full contents before requesting the next action, including after each verified implementation phase. When a stage is awaiting user input, its handoff can exist before its one-pager.

Use `kiwi record checkpoint --file -` to retain unfinished work without closing its action:

```json
{"action":"ID from next","summary":"The sample chart renders.","artifact":"src/chart.html","verified":"Opened the sample chart.","next":"Run the narrow viewport check."}
```

`artifact`, `verified`, and `blocker` are optional. The checkpoint stays attached to the pending action and appears in `resume.md`.

## Verification, validation, and uncertainty

Include `vvuq` in the result for codebase review, completed intake, framing learning, concept challenge, each requested mockup, planning research, the delivery plan, research and experiments, phase implementation, main-flow review, hardening, and final review.

```json
{
  "vvuq": {
    "verification": ["Ran the parser contract tests against the delivery build."],
    "validation": {
      "status": "met",
      "method": "Replay independently labelled input files in the intended operating range",
      "criterion": "Every supported file imports and malformed files report a line number",
      "evidence": ["12 of 12 supported files imported. All 3 malformed files reported the correct line."]
    },
    "uncertainty": {
      "status": "quantified",
      "basis": "Measured runtime across 20 repeated imports with those files on the target machine.",
      "estimate": "The observed device runtime ranged from 1.1 to 1.4 seconds."
    }
  }
}
```

Verification evidence is a nonempty list of observations. Validation status is `planned`, `met`, or `missed`. A result with `met` or `missed` needs evidence. Successful implementation, main-flow review, hardening, and final review require `met`. Uncertainty must have a basis with one of `quantified` (include an `estimate`), `deferred` (include a concrete `followup`), or `not-needed`.

Question-only intake and codebase review, deferrals, blocked delivery, and rework can be recorded while the evidence is incomplete. The engine requires VVUQ on completed results for new projects. Existing projects can submit the same evidence as they resume. Read [the stage guide](vvuq.md) for approaches and use the handoff or `.kiwi/context/assurance.md` to recover earlier criteria and evidence.

## Action results

| Action | Result object |
|---|---|
| codebase-review | `{"summary":"What runs today","related_flow":"Where the requested change meets the code","entry_points":["Relevant entry point"],"constraints":["Behavior to preserve"],"verification":["Test command and whether it was run"],"unknowns":[],"evidence":[{"path":"src/app.py","observation":"Application entry point"}]}`. Evidence can use `input_id` for documentation supplied by the user. If material is missing, send `{"question":"Where is the relevant repository or documentation?"}` and collect a `stage-answer` for `codebase-review`. |
| intake | Send several neutral questions as `{"questions":["Who uses this?","What would they do with it?"]}`. A follow-up can use `question`. After replies to several distinct questions, return `{"hypothesis":"Revisable interpretation of the user's intent"}` with optional `assumptions`. |
| frame-learning | `{"key_decisions":{"view":{"question":"Which viewpoint helps?","needed_by":"mockup","why":"Shapes the journey."}},"knowledge_gaps":{"precedent":{"question":"Which layouts work?","decision":"view","method":"research","impact":"high","effort":"low"}}}`. Each decision has a research gap. Timing is `mockup` (during the concept challenge, even if the user skips the mockup), `plan`, or `implementation`. Method is `research` or `experiment`. |
| challenge | Supply `direction`, `comparison`, `recommendation`, and `evidence`, alongside the research result described below. Add `question` when the user owns the choice or is collaborating. |
| mockup | `{"artifact":"Initial nonfunctional mockup","journey":"Representative end-to-end journey shown"}`, plus `question` if user input is needed. |
| plan-research | Supply the research result below for the routed, ranked gap IDs. Give the user the evidence and decision rationale before moving to planning. |
| plan | Use the plan object below. Include `requirements` with `functional` and `nonfunctional` lists. Schedule eligible implementation gaps under the same IDs and tie their decisions to delivery phases. Show the plan in chat and link its handoff before asking whether to create the refined mockup. |
| refined-mockup | `{"artifact":"Separate refined mockup path","journey":"End-to-end experience","changes":["What changed"],"functional":["Behavior demonstrated"],"nonfunctional":["Quality expectation reflected"],"design_basis":"Which decisions and remaining gaps shape the design"}` |
| open-cycle | `{"minutes":30}`. The engine supplies the gaps. |
| close-cycle | `{"summary":"What we learned, what remains open, and what changes next"}` |
| ask | `{"question":"The exact question shown to the user"}`, or `{"defer":"Reason"}` |
| spike | `{"finding":"Observed finding","evidence":["Observation or link"],"artifact":"Runnable path or URL"}`, or `{"defer":"Reason"}`. The result may also add plan items. |
| research | `{"finding":"Recommendation and uncertainty","evidence":["Primary source or experiment"],"options":{"Baseline":"Trade-offs","Option B":"Trade-offs"},"criteria":["Criterion"]}`. With one viable option include `why_only_one`. Use `{"defer":"Reason"}` to leave the gap open for later reconsideration. The result may also add plan items. |
| decide | User-owned: `{"question":"Decision and trade-offs shown to the user"}`. Agent-owned: `{"choice":"Selected approach","rationale":"Why","evidence":["Gap ID or evidence link"],"revisit_if":"Condition"}`. |
| implement | `{"status":"verified","artifact":"Path or URL","verification":{"Exact acceptance check":"Evidence"},"prototype_evidence":"How to run and what was observed"}`, or `{"status":"blocked","blocker":"Concrete reason"}` |
| review / final-review | `{"status":"pass","summary":"What was verified and what remains open","evidence":["Actual check and result"]}`. Use `"status":"rework"` and specify `reopen_slices` when delivery needs work. |
| harden | The same review fields plus `cases`, a list of the edge-case or fallback outcomes. Use an empty list when no extra hardening was warranted and explain why in the summary and evidence. |
| triage | `{"status":"correction","reason":"Why","slice":"slice-id"}`. For a mockup correction before planning, record feedback against the current mockup artifact and omit the slice. Other statuses are `planned` and `scope-change`. An approved addition may include `plan`. Include `reopen` with decision IDs only when their basis changed. |

## Mockup preferences

When `next` returns `wait` with `mockup_preference`, ask its question. Submit the user's explicit choice and exact reply through `record input`:

```json
{"type":"mockup-preference","target":"mockup","choice":"skip","message":"Let's go straight to planning."}
```

Use `show` or `skip`. The target matches the returned `mockup_preference` (`mockup` before planning or `refined-mockup` after the plan). Each has its own choice. If the initial mockup was skipped, a requested refined mockup can omit `changes` or supply an empty list. Use the agreed direction and delivery plan for its design basis.

## Research and participation

After `frame-learning`, show the full `learning-agenda.md` impact/effort matrix. Collect the user's preference and optional low-impact, high-effort selections:

```json
{"type":"research-participation","mode":"delegate","include_gaps":[],"message":"Please handle the research and decisions."}
```

Use `collaborate` when the person wants to contribute. Only include a low-impact, high-effort ID when the user explicitly selects it. The engine passes scheduled gaps in priority order within each deadline. Investigate the IDs in order. Record the result of each investigation and the choices it informs:

```json
{
  "findings": {
    "precedent": {"status":"resolved","finding":"Side-by-side comparisons kept the reference visible.","evidence":["Source or experiment"]}
  },
  "key_decision_outcomes": {
    "view": {"choice":"Use two views","rationale":"Both graphs stay visible.","gaps":["precedent"]}
  }
}
```

Use `inconclusive` when evidence does not settle the question. An eligible mixed-priority item can be `deferred` with a reason in `finding`. An unresolved supporting gap marks its decision provisional. A collaborator can provide feedback or choose a different option in `stage-answer`. Use `decision_choices` with a decision ID mapped to the user's choice or a `{"choice":"...","rationale":"..."}` object. Kiwi retains the prior choice and the verbatim reply.

Earlier workflow records keep their original `gap_findings` and intake contract. In the new flow, user clarification lives in intake or a user-owned decision, and delivery Knowledge Gaps use `research` or `spike`.

## Plan object

IDs use lowercase letters, digits, and hyphens and start with a letter. Records can reference other records in the same submission. Put earlier slices first.

```json
{
  "slices": {
    "forecast": {
      "outcome":"View a one-week forecast",
      "checks":["A forecast renders"],
      "prototype":"Open the sample forecast and see one week of demand."
    },
    "backtest": {
      "outcome":"Review the forecast error",
      "checks":["A backtest renders"],
      "depends_on":["forecast"],
      "prototype":"Run the backtest against sample data and display its error."
    }
  },
  "decisions": {
    "model": {"question":"Which model fits the available data?", "owner":"agent", "before":["backtest"], "deadline":"Before building the backtest pipeline"}
  },
  "gaps": {
    "baseline": {"question":"How does a baseline perform on the available series?", "decision":"model", "method":"research", "impact":"high", "effort":"low"}
  },
  "cycle": {"gaps":["baseline"], "minutes":30},
  "assumptions": ["Sample data will stand in for production data initially."],
  "requirements": {"functional":["Show forecast error"],"nonfunctional":["Load the sample forecast within two seconds"]}
}
```

Delivery planning starts after the concept challenge and the initial mockup choice. If requested, show the initial mockup before planning. `cycle` is optional. The engine asks to timebox due gaps when no cycle is active. Use `retry_slices` or `retry_gaps` for blocked slices or deferred gaps when conditions change. On a deferral you can retain an existing `artifact` and `evidence`, and add plan items if another gap would resolve the same question. One active cycle per project keeps the handoff simple. The timebox is evaluated between actions. Unresolved open gaps at cycle close are deferred and retain their history. Gaps awaiting user input retain that state.

Pre-existing project records follow their original action contract. Legacy intake may contain a plan, legacy slices have no `prototype` field, and a legacy `plan` can return `{"finish":"Verified delivery summary"}`. The legacy `prototype` gap action uses the same payload as `spike`.

## User input

Send the full user message in `message` exactly as it arrived, including whitespace and formatting. Store extracted `text`, `choice`, and `rationale` separately when needed for routing. If `message` is omitted, Kiwi uses `text`; use that shortcut only when `text` is the complete user message. When a stable `message_id` is available, include it to make retries safe. A broad assent applies to the proposal discussed in that exchange.

```json
{"type":"stage-answer","target":"intake","text":"I reorder during the Monday shift change."}
{"type":"stage-answer","target":"challenge","text":"Use an item action list, as in the example."}
{"type":"stage-answer","target":"mockup","text":"Show quantities before the action list.","redo_mockup":true,"authorized":true}
{"type":"answer","target":"forecast-horizon","text":"I reorder every Monday."}
{"type":"decision","target":"model","message":"Let’s use the baseline. It is easier to explain.","choice":"Use the baseline","rationale":"Easier to explain","evidence":[],"revisit_if":"Backtest error exceeds the agreed threshold"}
{"type":"decision","target":"model","delegate":true,"text":"You can decide which model to use."}
{"type":"revise-intent","text":"The tool also needs to expose stockout risk.","reopen":["model"]}
{"type":"feedback","id":"first-demo","artifact":"demo URL or commit","slice":"forecast","text":"Show uncertainty too.","authorized":true}
```

Use `{"type":"note","message":"Pause after this check."}` for process instructions. Each line above is a separate submission. After a runnable phase, answer `prototype-feedback`; after the edge-case and fallback report, answer `release-feedback`. For an explicit change, use a `revision` input with `responds_to` set to the planned feedback stage, then route the changes through Kiwi Review. Use `redo_mockup` only when the user requests or authorizes a revision to a mockup already shown. Set `authorized` only when the user approved the new work. For an answer that declines to decide yet, add `"defer":true` and record the user's wording.

## Review and revise

Use Kiwi Review from any active or completed workflow. In a harness with one installed Kiwi skill, ask Kiwi to review progress or revise the specified artifact. An inspection can be logged as a `note` without altering the pending action. For a requested edit, send a `revision` input:

```json
{"type":"revision","id":"show-edge-evidence","message":"Show the measurements behind each arrow. Please update the plan.","text":"Make the source measurements inspectable.","slice":"graph","authorized":true}
```

The `slice` and `artifact` are optional. The original request is retained verbatim and linked from `revisions.md`. Kiwi routes the request as a `triage` action.

| Review outcome | Result |
|---|---|
| Apply | `{"status":"apply","reason":"Why the change follows from the request","phase_edits":{"graph":{"checks":["A graph renders","Click an edge to show measurements"]}}}`. Apply only to authorized work. |
| Record or defer | `{"status":"noted","reason":"What was observed"}` or `{"status":"deferred","reason":"When to reconsider"}`. Delivery can continue. |
| Ask | `{"status":"needs-input","reason":"Why the choice matters","question":"What should an arrow show on click?","hold":["graph"]}`. Other ready phases can proceed. Omitting `hold` pauses delivery until the answer arrives. |

An applied review can update the full `hypothesis` or `assumptions`, set `revisit` to `challenge`, `mockup`, `plan`, `refined-mockup`, `review`, `harden`, or `final-review`, and include `reopen` (decision IDs), `refresh_gaps` (knowledge-gaps IDs), `recheck_slices` (phase IDs), or `plan` (new records). When the user explicitly selects deferred research, use `include_gaps` along with the appropriate research or planning revision. `phase_edits` can change an existing phase's `outcome`, `checks`, `prototype`, or `depends_on`. Affected phases and phases depending on them return to planned status. A reopened plan may submit edits or a `summary` establishing why the current phases still apply.

Answer a pending review with its ID and the verbatim message:

```json
{"type":"revision-answer","target":"show-edge-evidence","message":"Show the raw measurements first. Go ahead.","text":"Show the raw measurements first.","authorized":true}
```

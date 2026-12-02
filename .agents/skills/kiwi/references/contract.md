# Kiwi CLI contract

Commands accept `--project <directory>` before the verb. Files use UTF-8. A filename of `-` reads standard input. Shell heredocs should use a quoted delimiter.

- `kiwi start --intent-file -` stores the original user message.
- `kiwi status` prints a compact handoff. Add `--json` to inspect evidence and IDs.
- `kiwi next` returns an action, its target, and the skill that handles it. `complete` and `wait` have no action ID.
- `kiwi record <id> --file -` accepts a JSON object. Retrying the same result is safe.
- `kiwi record input --file -` records a new user message. It supersedes the pending action so routing can respond to the new information. Consult the workspace and reuse completed work when reissuing an action.

## Action results

| Action | Result object |
|---|---|
| intake | `{"hypothesis":"Revisable interpretation of the user's intent"}`, with optional `assumptions`. To ask a consequential early question, return `{"question":"Exact question shown to the user"}` and resume intake after the reply. |
| challenge | `{"direction":"proceed","comparison":"How the proposed direction compares with precedent","recommendation":"What to do and why","evidence":["Source link or concrete search result"]}`. Use `"direction":"ask"` with `question` when a material concept choice belongs to the user. |
| mockup | `{"artifact":"Nonfunctional mockup path or URL","journey":"Representative end-to-end journey illustrated"}`, plus `question` when the mockup depends on a user decision. |
| plan | A plan object, described below. Every new planned phase needs a runnable `prototype` description. |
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
    "baseline": {"question":"How does a baseline perform on the available series?", "decision":"model", "method":"research"}
  },
  "cycle": {"gaps":["baseline"], "minutes":30},
  "assumptions": ["Sample data will stand in for production data initially."]
}
```

Delivery planning starts after the recorded mockup. `cycle` is optional. The engine asks to timebox due gaps when no cycle is active. Use `retry_slices` or `retry_gaps` for blocked slices or deferred gaps when conditions change. On a deferral you can retain an existing `artifact` and `evidence`, and add plan items if another gap would resolve the same question. One active cycle per project keeps the handoff simple. The timebox is evaluated between actions. Unresolved open gaps at cycle close are deferred and retain their history. Gaps awaiting user input retain that state.

Pre-existing project records follow their original action contract. Legacy intake may contain a plan, legacy slices have no `prototype` field, and a legacy `plan` can return `{"finish":"Verified delivery summary"}`. The legacy `prototype` gap action uses the same payload as `spike`.

## User input

Use actual user messages as the source. A broad assent does not itself revise intent or delegate a specific choice.

```json
{"type":"stage-answer","target":"intake","text":"I reorder during the Monday shift change."}
{"type":"stage-answer","target":"challenge","text":"Use an item action list, as in the example."}
{"type":"stage-answer","target":"mockup","text":"Show quantities before the action list.","redo_mockup":true}
{"type":"answer","target":"forecast-horizon","text":"I reorder every Monday."}
{"type":"decision","target":"model","choice":"Use the baseline","rationale":"Easier to explain","evidence":[],"revisit_if":"Backtest error exceeds the agreed threshold"}
{"type":"decision","target":"model","delegate":true,"text":"You can decide which model to use."}
{"type":"revise-intent","text":"The tool also needs to expose stockout risk.","reopen":["model"]}
{"type":"feedback","id":"first-demo","artifact":"demo URL or commit","slice":"forecast","text":"Show uncertainty too.","authorized":true}
```

Each line above is a separate submission. Set `authorized` only when the user approved the new work. For an answer that declines to decide yet, add `"defer":true` and record the user's wording.

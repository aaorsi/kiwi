# Raven CLI contract

Commands accept `--project <directory>` before the verb. Files use UTF-8. A filename of `-` reads standard input. Shell heredocs should use a quoted delimiter.

- `raven start --intent-file -` stores the original user message.
- `raven status` prints a compact handoff. Add `--json` to inspect evidence and IDs.
- `raven next` returns an action, its target, and the skill that handles it. `complete` and `wait` have no action ID.
- `raven record <id> --file -` accepts a JSON object. Retrying the same result is safe.
- `raven record input --file -` records a new user message. It supersedes the pending action so routing can respond to the new information. Consult the workspace and reuse completed work when reissuing an action.

## Action results

| Action | Result object |
|---|---|
| intake / plan | A plan object, described below. Intake additionally requires `hypothesis`. After all slices are verified and the current cycle has closed, plan can return `{"finish":"Summary of the agreed delivery"}`. |
| open-cycle | `{"minutes":30}`. The engine supplies the gaps. |
| close-cycle | `{"summary":"What we learned, what remains open, and what changes next"}` |
| ask | `{"question":"The exact question shown to the user"}`, or `{"defer":"Reason"}` |
| prototype | `{"finding":"Observed finding","evidence":["Observation or link"],"artifact":"Runnable path or URL"}`, or `{"defer":"Reason"}`. The result may also add plan items. |
| research | `{"finding":"Recommendation and uncertainty","evidence":["Primary source or experiment"],"options":{"Baseline":"Trade-offs","Option B":"Trade-offs"},"criteria":["Criterion"]}`. With one viable option include `why_only_one`. Use `{"defer":"Reason"}` to leave the gap open for later reconsideration. The result may also add plan items. |
| decide | User-owned: `{"question":"Decision and trade-offs shown to the user"}`. Agent-owned: `{"choice":"Selected approach","rationale":"Why","evidence":["Gap ID or evidence link"],"revisit_if":"Condition"}`. |
| implement | `{"status":"verified","artifact":"Path or URL","verification":{"Exact acceptance check":"Evidence"}}`, or `{"status":"blocked","blocker":"Concrete reason"}` |
| triage | `{"status":"correction","reason":"Why","slice":"slice-id"}`. Other statuses are `planned` and `scope-change`. An approved addition may include `plan`. Include `reopen` with decision IDs only when their basis changed. |

## Plan object

IDs use lowercase letters, digits, and hyphens and start with a letter. Records can reference other records in the same submission. Put earlier slices first.

```json
{
  "hypothesis": "A planner can use Monday demand to decide what to reorder.",
  "slices": {
    "forecast": {"outcome":"View a one-week forecast", "checks":["A forecast renders"]},
    "backtest": {"outcome":"Review the forecast error", "checks":["A backtest renders"], "depends_on":["forecast"]}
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

Only intake sets `hypothesis`. `cycle` is optional. The engine asks to timebox due gaps when no cycle is active. Use `retry_slices` or `retry_gaps` for blocked slices or deferred gaps when conditions change. On a deferral you can retain an existing `artifact` and `evidence`, and add plan items if another gap would resolve the same question. One active cycle per project keeps the handoff simple. The timebox is evaluated between actions. Unresolved open gaps at cycle close are deferred and retain their history. Gaps awaiting user input retain that state.

## User input

Use actual user messages as the source. A broad assent does not itself revise intent or delegate a specific choice.

```json
{"type":"answer","target":"forecast-horizon","text":"I reorder every Monday."}
{"type":"decision","target":"model","choice":"Use the baseline","rationale":"Easier to explain","evidence":[],"revisit_if":"Backtest error exceeds the agreed threshold"}
{"type":"decision","target":"model","delegate":true,"text":"You can decide which model to use."}
{"type":"revise-intent","text":"The tool also needs to expose stockout risk.","reopen":["model"]}
{"type":"feedback","id":"first-demo","artifact":"demo URL or commit","slice":"forecast","text":"Show uncertainty too.","authorized":true}
```

Each line above is a separate submission. Set `authorized` only when the user approved the new work. For an answer that declines to decide yet, add `"defer":true` and record the user's wording.

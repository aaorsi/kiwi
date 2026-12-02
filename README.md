# Kiwi

**Keep Intent, Work Iteratively**

Kiwi is a local Rapid Learning Cycles workflow for Codex. It keeps the original intent visible, challenges the proposed design with evidence, and takes it from mockup through verified delivery.

## Install in Codex

Kiwi requires local Python 3.11 or later. The plugin bundles all seven skills and the Python engine.

### From GitHub

```sh
codex plugin marketplace add aaorsi/kiwi
codex plugin add kiwi@kiwi-tools
```

### From a local build

From a Kiwi source checkout, build and unpack the marketplace archive:

```sh
python3 scripts/build_codex_plugin.py
unzip dist/kiwi-codex-0.5.0.zip -d dist
codex plugin marketplace add ./dist/kiwi-codex-0.5.0
codex plugin add kiwi@kiwi-tools
```

Keep the unpacked marketplace directory available to Codex. The archive contains only the plugin manifest, skills, engine, and documentation.

In a new Codex chat in your target repository, choose **Kiwi** from the skill picker or type `$kiwi:kiwi` with a feature idea. Use the same skill to resume. When working directly in the Kiwi source checkout, its project-local entry point is `$kiwi`.

### Use the CLI separately

Install Kiwi with `python3 -m pip install .` in a Python environment, or run `python3 -m kiwi` from the source checkout. The CLI has no runtime dependencies.

## How Kiwi works with you

Kiwi acts as a critical colleague throughout the workflow. It keeps your goal visible, tests assumptions, and raises evidence-backed concerns in proportion to their consequences. It gives a clear recommendation when it has enough evidence and identifies a useful test when it needs more. If you choose a different direction after discussing the trade-off, Kiwi records your decision and continues.

## Workflow

For a new workflow, tell Kiwi whether you’re starting a new project or extending the current codebase:

- **New project** — “`$kiwi:kiwi` Start a new React app that pairs artworks.”
- **Existing project** — “`$kiwi:kiwi` Extend this app with a CSV export.” Kiwi starts with a read-only review and writes `00-codebase-context.md` before clarification.

From the CLI, choose `kiwi start --mode new` or `kiwi start --mode existing` with `--intent-file`. If the repository already has a Kiwi workflow, resume it or use Kiwi Review to change its scope.

1. Ask several open context questions and capture the intent in the user's terms. Identify Key Decisions and map them to Knowledge Gaps before proposing a direction.
2. Challenge the direction with relevant precedent. Surface what has worked before, how it fits, and any consequential choice the user needs to make.
3. Show the first nonfunctional mockup once the design challenge is complete. Use one representative end-to-end journey.
4. Plan the implementation phases from the mockup. Give each phase a runnable prototype and acceptance checks.
5. Implement and demonstrate each phase. Timebox implementation research and technical experiments around consequential choices.
6. Review the main flow, address relevant edge cases and fallbacks, then run the final review.

Routine reviews can be shared asynchronously. If a change to the design needs the user's choice, Kiwi records the question and continues any independent work that is ready. Older projects retain their original sequence when resumed.

## Review and revise at any point

Invoke `$kiwi:kiwi-review` (or `$kiwi-review` in the source checkout) to review the current state or ask for a change. For example, “Looking at the prototype, show how each graph edge was inferred. Update the plan and the existing phase checks.” Kiwi records your request verbatim, updates the generated context, and reopens affected work. Completed results and prior decisions remain available in the history.

## Handoffs and one-page updates

Kiwi writes generated Markdown under `.kiwi/context/` in each target repository:

- `resume.md` points a fresh chat to the current action, pending questions, and relevant handoff. During unfinished work it includes the last saved checkpoint.
- `inputs.md` retains the original intent and the complete human messages supplied to Kiwi. `learning.md` tracks Key Decisions, Knowledge Gaps, and evidence. `revisions.md` links each review and its disposition to the original comment.
- For extensions, `00-codebase-context.md` records relevant entry points, current behavior, constraints, verification, and evidence from the repository. Stage handoffs retain the machine-readable detail needed to continue, with a separate handoff for each implementation phase.
- `updates/` stores a one-pager for each completed stage and each verified implementation phase. Kiwi displays the full one-pager in chat before continuing. `status.md` shows the latest published one-pager.

SQLite is the source for these files. Run `kiwi status` or `kiwi next` to regenerate the Markdown after an interruption. Existing project records keep their available history; Kiwi starts capturing verbatim messages when they are supplied through the updated workflow. Keep `.kiwi/` local unless you intend to share project input and history.

## Inspect a project

```sh
python3 -m kiwi status
python3 -m kiwi status --json
python3 -m kiwi next
```

The CLI takes `--project <directory>` before the command if the target differs from the current directory. `status` shows the handoff and `status --json` includes the underlying evidence. The [CLI contract](.agents/skills/kiwi/references/contract.md) documents the action and user-input payloads.

Kiwi stores one workflow per target repository in `.kiwi/project.sqlite3`. Add `.kiwi/` to the target's Git ignore list if its intent and feedback should stay local. Optional reviews are offered in chat. The engine waits when a pending user answer blocks the remaining ready work. Codex performs the work using its regular permissions and tools.

## Test

```sh
python3 -m unittest discover -s tests -v
```

See the [Rapid Learning Cycles glossary](https://knowledge.rapidlearningcycles.com/2019/04/15/the-terms-anyone-using-the-rapid-learning-cycles-framework-should-know-a-glossary-of-key-concepts-and-useful-terms/) for the framework's original terms.

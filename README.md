# Kiwi

**Keep Intent, Work Iteratively**

Kiwi is a local Rapid Learning Cycles workflow for Codex. It keeps the original intent visible, challenges the proposed design with evidence, and takes it from mockup through verified delivery.

## Start in Codex

This checkout includes five discoverable project skills. Open it in Codex and invoke `$kiwi` with a feature idea. The skill can call `python3 -m kiwi` from this checkout. Python 3.11 or later is required. The CLI has no runtime dependencies.

To use Kiwi in another repository, install the CLI into an environment on Codex's PATH and copy the five skill directories into that repository's `.agents/skills/`. For example, from this checkout, with an activated virtual environment and an existing target repo:

```sh
python -m pip install .
target_repo=/absolute/path/to/your/repo
mkdir -p "$target_repo/.agents/skills"
cp -R .agents/skills/kiwi .agents/skills/kiwi-* "$target_repo/.agents/skills/"
```

Then open the target repo in Codex and invoke `$kiwi`. In a later chat, invoke `$kiwi` again to resume. Keep the CLI environment available to that chat, or tell Codex where the Kiwi checkout is so it can use `python3 -m kiwi --project <target>`.

## How Kiwi works with you

Kiwi acts as a critical colleague throughout the workflow. It keeps your goal visible, tests assumptions, and raises evidence-backed concerns in proportion to their consequences. It gives a clear recommendation when it has enough evidence and identifies a useful test when it needs more. If you choose a different direction after discussing the trade-off, Kiwi records your decision and continues.

## Workflow

1. Capture the intent and design context in the user's terms. Ask about the goal or the main journey where it changes the design.
2. Challenge the direction with relevant precedent. Surface what has worked before, how it fits, and any consequential choice the user needs to make.
3. Show a nonfunctional mockup of a representative end-to-end journey.
4. Plan the implementation phases from the mockup. Give each phase a runnable prototype and acceptance checks.
5. Implement and demonstrate each phase. Timebox implementation research and technical experiments around consequential choices.
6. Review the main flow, address relevant edge cases and fallbacks, then run the final review.

Routine reviews can be shared asynchronously. If a change to the design needs the user's choice, Kiwi records the question and continues any independent work that is ready. Older projects retain their original sequence when resumed.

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

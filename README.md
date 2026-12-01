# RAVEN

**Rapid Agent-led Validation, Evidence, and Navigation**

RAVEN is a local Rapid Learning Cycles workflow for Codex. It keeps the original intent visible, timeboxes learning around decisions, gets an early artifact in front of the user, and carries findings and feedback into verified delivery.

## Start in Codex

This checkout includes five discoverable project skills. Open it in Codex and invoke `$raven` with a feature idea. The skill can call `python3 -m raven` from this checkout. Python 3.11 or later is required. The CLI has no runtime dependencies.

To use RAVEN in another repository, install the CLI into an environment on Codex's PATH and copy the five skill directories into that repository's `.agents/skills/`. For example, from this checkout, with an activated virtual environment and an existing target repo:

```sh
python -m pip install .
target_repo=/absolute/path/to/your/repo
mkdir -p "$target_repo/.agents/skills"
cp -R .agents/skills/raven .agents/skills/raven-* "$target_repo/.agents/skills/"
```

Then open the target repo in Codex and invoke `$raven`. In a later chat, invoke `$raven` again to resume. Keep the CLI environment available to that chat, or tell Codex where the RAVEN checkout is so it can use `python3 -m raven --project <target>`.

## Inspect a project

```sh
python3 -m raven status
python3 -m raven status --json
python3 -m raven next
```

The CLI takes `--project <directory>` before the command if the target differs from the current directory. `status` shows the handoff and `status --json` includes the underlying evidence. The [CLI contract](.agents/skills/raven/references/contract.md) documents the action and user-input payloads.

RAVEN stores one workflow per target repository in `.raven/project.sqlite3`. Add `.raven/` to the target's Git ignore list if its intent and feedback should stay local. Optional reviews are offered in chat. The engine waits when a pending user answer blocks the remaining ready work. Codex performs the work using its regular permissions and tools.

## Test

```sh
python3 -m unittest discover -s tests -v
```

See the [Rapid Learning Cycles glossary](https://knowledge.rapidlearningcycles.com/2019/04/15/the-terms-anyone-using-the-rapid-learning-cycles-framework-should-know-a-glossary-of-key-concepts-and-useful-terms/) for the framework's original terms.

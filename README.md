# Kiwi

<img src="docs/images/kiwi-pixel.png" alt="A pixel-art kiwi bird" width="112">

**Keep Intent, Work Iteratively**

Kiwi helps you build a software project with an AI coding assistant. Describe an idea or a change you want to make. Kiwi asks questions to understand your goal, researches the choices that matter, and challenges the concept with evidence. You can ask to see a mockup while changes are still easy. Then it builds working pieces you can try and gives you a short update after each completed phase.

Kiwi is designed for solo projects where one person works with an AI assistant. You set the direction and can change it at any point. Kiwi can carry out research and implementation between conversations, then pick up where it left off using the notes it saved with your project.

Kiwi sits alongside your software development lifecycle (SDLC), the broader process for designing, building, delivering, and maintaining software. It borrows from that lifecycle and from Rapid Learning Cycles and Agile. In practice, Kiwi investigates important unknowns before committing to a design, builds in small steps, and uses feedback to revise the work. [Rapid Learning Cycles](https://knowledge.rapidlearningcycles.com/2019/04/15/the-terms-anyone-using-the-rapid-learning-cycles-framework-should-know-a-glossary-of-key-concepts-and-useful-terms/) · [Agile principles](https://agilemanifesto.org/principles.html)

For established delivery teams embedding AI in their work, we recommend evaluating broader frameworks such as [AWS AI-DLC](https://github.com/awslabs/aidlc-workflows) and [Open GSD](https://www.opengsd.net/).

**Kiwi is under active development.** Feedback is very welcome, whether it’s a confusing step, a problem you ran into, or an idea for improving the workflow. [Share feedback on GitHub](https://github.com/aaorsi/kiwi/issues)

## How Kiwi works

Start with a new idea such as “Build an app that pairs artworks,” or an extension such as “Add CSV export to this app.” For an extension, Kiwi first reads the existing code and documentation to understand how the project works today.

```mermaid
flowchart TD
    A["You + Kiwi · Gather context"]
    B["Kiwi · Rank Knowledge Gaps and link them to Key Decisions"]
    C["You · Choose whether to help research or delegate"]
    D["Kiwi · Challenge the concept with evidence"]
    E["You · Choose an initial mockup or skip"]
    F["Kiwi · Research remaining priorities and plan"]
    G["You · Choose a refined mockup or skip"]
    H["Kiwi · Build, test, and show runnable prototypes"]
    I["You + Kiwi · Review feedback and verify the result"]
    A --> B --> C --> D --> E --> F --> G --> H --> I
    classDef human fill:#fff1cf,stroke:#855b16,color:#352500
    classDef ai fill:#e1efdb,stroke:#3b7248,color:#193726
    classDef shared fill:#e6ecf6,stroke:#435c85,color:#172b4d
    class A,I shared
    class B,D,F,H ai
    class C,E,G human
```

1. **Clarify.** Kiwi asks neutral questions about your goal and how you’ll know the result works.
2. **Frame the learning.** Kiwi lists what needs research (Knowledge Gaps), ranks it by impact and effort, and links it to decisions the project depends on (Key Decisions). You can help investigate or delegate the research and decisions.
3. **Challenge the concept.** Kiwi checks what has worked before, explains what the evidence supports, and asks for your judgment if the result changes the direction.
4. **Choose an initial mockup.** Kiwi asks whether you want a nonfunctional preview before planning. Either answer keeps the workflow moving.
5. **Research and plan.** Kiwi investigates the priority gaps, explains viable options, and records decisions and requirements in the plan.
6. **Choose a refined mockup.** After planning, Kiwi asks separately if you want to see how the research and plan shaped the design. You can request this even if you skipped the initial mockup.
7. **Build and show.** Kiwi demos a runnable prototype for each phase and invites feedback.
8. **Harden and verify.** Kiwi reviews the main experience, tests unusual cases and what happens when something fails, and asks for your input on any open questions before the final review.

## Install Kiwi

Kiwi needs Python 3.11 or later, a tool that can run Python, and read/write access to the project directory from that tool. The packages bundle the engine with the skills and need no Python dependencies or API key of their own. All installations can resume the same workflow when they use the same target directory and its `.kiwi/` state.

### Codex

#### From GitHub

```sh
codex plugin marketplace add aaorsi/kiwi
codex plugin add kiwi@kiwi-tools
```

#### From a local build

From a Kiwi source checkout, build and unpack the marketplace archive:

```sh
python3 scripts/build_codex_plugin.py
unzip dist/kiwi-codex-0.6.1.zip -d dist
codex plugin marketplace add ./dist/kiwi-codex-0.6.1
codex plugin add kiwi@kiwi-tools
```

Keep the unpacked marketplace directory available to Codex. The archive contains only the plugin manifest, skills, engine, and documentation.

In a new Codex chat in your target repository, choose **Kiwi** from the skill picker or type `$kiwi:kiwi` with a feature idea. Use the same skill to resume. When working directly in the Kiwi source checkout, its project-local entry point is `$kiwi`.

### Claude Code

From GitHub:

```sh
claude plugin marketplace add aaorsi/kiwi
claude plugin install kiwi@kiwi-tools --scope user
```

To install from the local source before publishing it, run `claude plugin marketplace add "/absolute/path/to/kiwi"` and then the same install command. To try a local Kiwi checkout without installing it, run `claude --plugin-dir "/absolute/path/to/kiwi"` from your target repository. In your session, run `/kiwi:kiwi` to start or resume and `/kiwi:kiwi-review` to review or revise. See the [Claude Code plugin guide](https://code.claude.com/docs/en/plugins).

### Claude Desktop

Build the uploadable plugin with `python3 scripts/build_skill_packages.py claude` from the Kiwi checkout. Upload `dist/kiwi-claude-0.6.1.zip` from **Customize → Plugins**. You can also use the user-scoped Claude Code installation from the **Code** tab. Start a **Local** session for the project directory, then choose Kiwi or type `/kiwi:kiwi`. Select the existing working directory if you want to resume its Kiwi state. A separate worktree has its own files. [Claude Code on desktop](https://code.claude.com/docs/en/desktop) · [Claude plugin upload](https://support.claude.com/en/articles/13837440-use-plugins-in-claude)

For **Cowork**, connect the target folder and use the same plugin. The session must be able to run the bundled Python launcher against the connected path. A chat that only receives uploaded files has no access to your local workflow state. [Cowork local file access](https://support.claude.com/en/articles/15520349-use-claude-cowork-on-web-desktop-and-mobile)

### Other Agent Skills harnesses

From the Kiwi checkout, run `python3 scripts/build_skill_packages.py skill`. Unpack `dist/kiwi-skill-0.6.1.zip` and place the entire `kiwi/` folder in the harness's skills directory, or upload the ZIP if the harness accepts Agent Skills archives. The folder contains one discoverable [Agent Skill](https://agentskills.io/specification), with the specialist instructions and engine included.

Select the **kiwi** skill using your harness's skill picker or invocation syntax. Ask Kiwi to start or resume in the target directory, or say “Review Kiwi progress” to use the review workflow. The harness needs access to the whole skill folder and permission to execute its scripts against a persistent project directory.

### Use the CLI separately

Install Kiwi with `python3 -m pip install .` in a Python environment, or run `python3 -m kiwi` from the source checkout. The CLI has no runtime dependencies.

## Review and revise at any point

Use Kiwi Review to review the current state or ask for a change. Invoke `$kiwi:kiwi-review` in Codex, `/kiwi:kiwi-review` in Claude Code, or ask the portable Kiwi skill to review progress. For example, “Looking at the prototype, show how each graph edge was inferred. Update the plan and the existing phase checks.” Kiwi records your request verbatim, updates the generated context, and reopens affected work. Completed results and prior decisions remain available in the history.

## Handoffs and one-page updates

Kiwi writes generated Markdown under `.kiwi/context/` in each target repository:

- `resume.md` points a fresh chat to the current action, pending questions, and relevant handoff. During unfinished work it includes the last saved checkpoint.
- `inputs.md` retains the original intent and the complete human messages supplied to Kiwi. `learning.md` tracks Key Decisions, Knowledge Gaps, and evidence. `learning-agenda.md` presents the impact/effort matrix and remaining research. `revisions.md` links each review and its disposition to the original comment.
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

Kiwi stores one workflow per target repository in `.kiwi/project.sqlite3`. Add `.kiwi/` to the target's Git ignore list if its intent and feedback should stay local. Optional reviews are offered in chat. The engine waits when a pending user answer blocks the remaining ready work. The active harness performs the work using its regular permissions and tools.

## Build and test

Run `python3 scripts/build_skill_packages.py` to build all three archives in `dist/`. Codex and Claude Code discover skills from the same source files. The Claude upload archive and portable skill are assembled from those files at build time.

```sh
python3 -m unittest discover -s tests -v
```

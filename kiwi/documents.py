"""Render restartable AI handoffs and readable project snapshots from saved state."""

import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile

from .assurance import evidence_key
from .workflow import WorkflowError, gap_priority, statement

DIRECTORY = ".kiwi/context"
STAGES = {
    "codebase": ("00-codebase-context.md", "Existing codebase"),
    "design": ("01-intent-and-design.md", "Context and learning agenda"),
    "challenge": ("01a-concept-challenge.md", "Concept challenge"),
    "mockup": ("02-mockup.md", "Mockup"),
    "plan": ("03-delivery-plan.md", "Plan"),
    "refined-mockup": ("04-refined-mockup.md", "Refined mockup"),
    "implement": ("implementation", "Implementation"),
    "review": ("05-main-flow-review.md", "Main-flow review"),
    "harden": ("06-hardening.md", "Edge cases and fallbacks"),
    "final-review": ("07-final-review.md", "Final review"),
}
ACTION_STAGES = {
    "codebase-review": "codebase",
    "frame-learning": "design",
    "plan-research": "plan",
    "refined-mockup": "refined-mockup",
    "prototype-feedback": "implement",
    "release-feedback": "harden",
    "codebase": ("00-codebase-context.md", "Existing codebase"),
    "intake": "design", "challenge": "challenge", "mockup": "mockup", "plan": "plan",
    "implement": "implement", "review": "review", "harden": "harden", "final-review": "final-review",
}
LEARNING_ACTIONS = {"open-cycle", "close-cycle", "ask", "decide", "research", "spike", "prototype"}


def documentation(state):
    return state.setdefault("documentation", {
        "inputs": [{"id": "input-001", "stage": "design", "type": "intent", "message": state["intent"]}],
        "checkpoints": {},
        "updates": [],
    })


def capture_input(state, payload, upcoming, now):
    entries = documentation(state)["inputs"]
    kind = payload.get("type")
    message = statement(payload.get("message", payload.get("text")), "verbatim user message")
    stage = ACTION_STAGES.get(upcoming["kind"], "learning")
    if kind == "research-participation":
        stage = "design"
    elif kind in ("stage-answer", "mockup-preference"):
        stage = ACTION_STAGES[payload["target"]]
    elif kind == "revision":
        feedback = state["feedback"][payload["id"]]
        stage = "revision"
    elif kind == "revision-answer":
        stage = "revision"
    elif kind == "feedback":
        feedback = state["feedback"][payload["id"]]
        mockup = (state.get("lifecycle") or {}).get("mockup")
        if feedback["slice"]:
            stage = "implement"
        elif mockup and mockup["artifact"] == feedback["artifact"]:
            stage = "mockup"
    entry = {
        "id": f"input-{len(entries) + 1:03d}",
        "type": kind,
        "stage": stage,
        "message": message,
        "at": now.isoformat(),
    }
    if key := payload.get("message_id"):
        entry["message_id"] = statement(key, "message ID")
    entries.append(entry)
    if kind == "research-participation":
        state["lifecycle"]["participation"]["input_id"] = entry["id"]
    elif kind == "mockup-preference":
        state["lifecycle"]["mockup_preferences"][payload["target"]]["input_id"] = entry["id"]
    elif kind in ("feedback", "revision"):
        feedback["input_id"] = entry["id"]
        if payload.get("responds_to"):
            state["lifecycle"]["discussion"][-1]["input_id"] = entry["id"]
    elif kind == "revision-answer":
        state["feedback"][payload["target"]]["answers"][-1]["input_id"] = entry["id"]
    elif kind == "stage-answer":
        state["lifecycle"]["discussion"][-1]["input_id"] = entry["id"]
        if payload["target"] in ("challenge", "plan-research"):
            research = state["lifecycle"][payload["target"].replace("-", "_")]
            for key in payload.get("decision_choices", {}):
                research["outcomes"][key]["input_id"] = entry["id"]
    elif kind == "revise-intent":
        state["hypotheses"][-1]["input_id"] = entry["id"]
    elif kind == "answer":
        state["gaps"][payload["target"]]["attempts"][-1]["input_id"] = entry["id"]
    elif kind == "decision":
        decision = state["decisions"][payload["target"]]
        location = "history" if payload.get("delegate") is True else "outcomes"
        decision[location][-1]["input_id"] = entry["id"]
    return entry


def handoff_for(action):
    stage = ACTION_STAGES.get(action["kind"])
    if action["kind"] == "wait":
        blocked = action.get("blocked_by", [])
        if "learning-agenda" in blocked or "release-feedback" in blocked:
            return "learning-agenda.md"
        if mockup := action.get("mockup_preference"):
            return STAGES[mockup][0]
        if "challenge" in blocked:
            return STAGES["challenge"][0]
        if "prototype-feedback" in blocked and action.get("phase"):
            return f"implementation/{action['phase']}.md"
    if action["kind"] == "triage":
        return "revisions.md"
    if stage == "implement":
        return f"implementation/{action['target']}.md"
    return STAGES[stage][0] if stage else "learning.md"


def brief(value, limit=235):
    line = " ".join(value.split())
    return line if len(line) <= limit else line[:limit - 1].rstrip() + "…"


def research_status(state):
    lifecycle = state.get("lifecycle") or {}
    frame = lifecycle.get("learning_frame") or {}
    participation = lifecycle.get("participation") or {}
    status = {}
    for key, gap in frame.get("knowledge_gaps", {}).items():
        status[key] = "deferred pending explicit selection" if (
            gap_priority(gap) == 3 and key not in participation.get("include_gaps", [])
        ) else "open"
    for round_ in (lifecycle.get("challenge"), lifecycle.get("plan_research")):
        for key, item in (round_ or {}).get("findings", {}).items():
            status[key] = item["status"]
    status.update((key, item["status"]) for key, item in state["gaps"].items())
    return status


def add_update(state, action, payload, upcoming, now, trigger):
    """Capture a historical one-pager when the stage actually completes."""
    kind = action["kind"]
    stage = ACTION_STAGES.get(kind)
    lifecycle = state.get("lifecycle")
    if not stage or kind in ("frame-learning", "plan-research"):
        return None

    design = lifecycle or {}
    pending = design.get("discussion", [])
    if pending and pending[-1]["stage"] == kind and pending[-1]["answer"] is None:
        return None

    if kind == "intake" and (lifecycle or not state["hypotheses"]):
        return None
    if kind == "plan" and not any(payload.get(key) for key in ("slices", "phase_edits", "summary", "finish")):
        return None
    if kind == "implement" and payload.get("status") != "verified":
        return None
    if kind in ("review", "harden", "final-review") and payload.get("status") != "pass":
        return None

    changes = {
        "codebase-review": lambda: state["codebase"]["summary"],
        "intake": lambda: state["hypotheses"][-1]["text"],
        "challenge": lambda: design["challenge"]["comparison"],
        "mockup": lambda: design["mockup"]["journey"],
        "refined-mockup": lambda: design["refined_mockup"]["journey"],
        "plan": lambda: payload.get("finish") or payload.get("summary") or (
            f"Planned {len(payload['slices'])} delivery phase(s)." if payload.get("slices")
            else f"Updated {len(payload['phase_edits'])} delivery phase(s)."
        ),
        "implement": lambda: state["slices"][action["target"]]["outcome"],
        "review": lambda: payload["summary"],
        "harden": lambda: payload["summary"],
        "final-review": lambda: payload["summary"],
    }[kind]()

    decisions = []
    if challenge := design.get("challenge"):
        decisions.append(f"Design recommendation: {brief(challenge['recommendation'], 175)}")
    directions = [
        entry["answer"] for entry in pending
        if entry["stage"] == "challenge" and entry["answer"] and not entry.get("superseded")
    ]
    if directions:
        decisions.append(f"User's design direction: {brief(directions[-1], 175)}")
    for round_ in (design.get("challenge"), design.get("plan_research")):
        for outcome in (round_ or {}).get("outcomes", {}).values():
            prefix = "Provisional: " if outcome.get("provisional") else ""
            decisions.append(f"{prefix}{brief(outcome['choice'], 100)} — {brief(outcome['rationale'], 140)}")
    for decision in state["decisions"].values():
        if decision["outcomes"]:
            outcome = decision["outcomes"][-1]
            decisions.append(f"{brief(outcome['choice'], 100)} — {brief(outcome['rationale'], 140)}")

    slices = state["slices"]
    updates = documentation(state)["updates"]
    target = action.get("target")
    entry = {
        "file": f"updates/{len(updates) + 1:03d}-{stage}{f'-{target}' if target else ''}.md",
        "stage": STAGES[stage][1] + (f" · {target}" if target else ""),
        "at": now.isoformat(),
        "trigger": trigger,
        "handoff": handoff_for(action),
        "goal": brief(state["hypotheses"][-1]["text"] if state["hypotheses"] else state["intent"]),
        "change": brief(changes),
        "decisions": decisions[-3:],
        "progress": f"{sum(item['status'] == 'verified' for item in slices.values())} of {len(slices)} planned phases verified."
        if slices else "Implementation planning is ahead.",
        "next": describe_next(state, upcoming),
        "attention": brief(upcoming.get("question") or upcoming["reason"]) if upcoming["kind"] == "wait" else None,
    }
    if kind == "plan" and payload.get("slices"):
        entry["phase_outcomes"] = [brief(phase["outcome"], 130)
                                   for phase in list(payload["slices"].values())[:3]]
    if kind in ("mockup", "refined-mockup"):
        entry["artifact"] = design[kind.replace("-", "_")]["artifact"]
    elif kind == "implement":
        entry["artifact"] = state["slices"][target]["deliveries"][-1]["artifact"]
    if kind in ("harden", "final-review") and design.get("flow") == 2:
        entry["remaining_gaps"] = {
            key: status for key, status in research_status(state).items()
            if status not in ("resolved", "learned")
        }
    if assurance := state.get("vvuq", {}).get(evidence_key(action)):
        entry["vvuq"] = assurance
    updates.append(entry)
    return entry


def describe_next(state, upcoming):
    kind, target = upcoming["kind"], upcoming.get("target")
    if kind == "implement" and target in state["slices"]:
        return f"Implement the next phase — {brief(state['slices'][target]['outcome'])}"
    if kind in ("ask", "research", "spike", "prototype") and target in state["gaps"]:
        return f"{kind.capitalize()}: {brief(state['gaps'][target]['question'])}"
    if kind == "decide" and target in state["decisions"]:
        return f"Decide: {brief(state['decisions'][target]['question'])}"
    return brief(upcoming["reason"])


def capture_checkpoint(state, pending, payload, now):
    if pending is None or payload.get("action") != pending["id"]:
        raise WorkflowError("Checkpoint must identify the pending action")
    saved = {
        "action": pending["id"], "kind": pending["kind"], "target": pending.get("target"),
        "at": now.isoformat(),
        "summary": statement(payload.get("summary"), "checkpoint summary"),
        "next": statement(payload.get("next"), "checkpoint next step"),
    }
    for name in ("artifact", "verified", "blocker"):
        if name in payload:
            saved[name] = statement(payload[name], name)
    documentation(state)["checkpoints"][pending["id"]] = saved


def as_json(value):
    return f"~~~json\n{json.dumps(value, indent=2, ensure_ascii=False)}\n~~~"


def input_log(entries):
    chunks = ["# Human input log", "Messages are preserved as supplied to Kiwi. Selection and interpretation live in the handoffs."]
    for item in entries:
        message = item["message"]
        longest = max((len(match) for match in re.findall(r"~+", message)), default=0)
        fence = "~" * max(3, longest + 1)
        separator = "" if message.endswith("\n") else "\n"
        heading = f"## {item['id']} · {item['stage']} · {item['type']}"
        chunks.append(f'{heading}\n\n<a id="{item["id"]}"></a>\n\n{fence}text\n{message}{separator}{fence}')
    return "\n\n".join(chunks) + "\n"


def one_pager(update, *, handoff_prefix=None):
    lines = [
        f"# Project update · {update['stage']}", f"As of {update['at']}",
        "## Where we are", update["goal"], update["progress"],
        "## What changed", update["change"],
    ]
    lines.extend(f"- Planned outcome: {item}" for item in update.get("phase_outcomes", []))
    if update.get("artifact"):
        lines.append(f"Artifact: {brief(update['artifact'])}")
    lines.extend(["## Main decisions"])
    lines.extend(f"- {item}" for item in update["decisions"])
    if not update["decisions"]:
        lines.append("No major decision recorded at this checkpoint.")
    if assurance := update.get("vvuq"):
        validation = assurance["validation"]
        uncertainty = assurance["uncertainty"]
        lines.extend([
            "## Verification, validation, and uncertainty",
            f"- **Verified** · {brief(assurance['verification'][0])}",
            f"- **Validation ({validation['status']})** · {brief(validation['method'])}. Criterion: {brief(validation['criterion'])}",
            f"- **Uncertainty ({uncertainty['status']})** · {brief(uncertainty.get('estimate') or uncertainty.get('followup') or uncertainty['basis'])}",
        ])
        if validation["evidence"]:
            lines.append(f"- **Validation evidence** · {brief(validation['evidence'][0])}")
    if "remaining_gaps" in update:
        lines.append("## Remaining knowledge gaps")
        remaining = update["remaining_gaps"]
        lines.extend(f"- **{key}** · {status}" for key, status in remaining.items())
        if not remaining:
            lines.append("All recorded research gaps are resolved.")
    lines.extend(["## What happens next", update["next"]])
    if update["attention"]:
        lines.extend(["## Needs your input", update["attention"]])
    if handoff_prefix is not None:
        lines.append(f"[Stage handoff]({handoff_prefix}{update['handoff']})")
    return "\n\n".join(lines) + "\n"


def handoff(state, stage, target, records, checkpoints):
    lifecycle = state.get("lifecycle") or {}
    preferences = lifecycle.get("mockup_preferences", {})
    sections = {
        "codebase": lambda: {"inventory": state.get("codebase")},
        "design": lambda: {
            "hypotheses": state["hypotheses"], "assumptions": state.get("assumptions", []),
            "learning_frame": lifecycle.get("learning_frame"), "challenge": lifecycle.get("challenge"),
            "questions": [question for item in lifecycle.get("discussion", [])
                          if item["stage"] in ("intake", "challenge")
                          for question in item.get("questions", [item["question"]])],
        },
        "challenge": lambda: {
            "current": lifecycle.get("challenge"), "versions": lifecycle.get("challenges", []),
            "discussion": [item for item in lifecycle.get("discussion", []) if item["stage"] == "challenge"],
        },
        "mockup": lambda: {
            "current": lifecycle.get("mockup"), "versions": lifecycle.get("mockups", []),
            "preference": preferences.get("mockup"),
        },
        "refined-mockup": lambda: {
            "current": lifecycle.get("refined_mockup"), "preference": preferences.get("refined-mockup"),
        },
        "plan": lambda: {
            "research": lifecycle.get("plan_research"), "requirements": lifecycle.get("requirements"),
            "phases": {key: {name: value for name, value in phase.items()
                             if name not in ("status", "deliveries")}
                       for key, phase in state["slices"].items()},
            "decision_ids": list(state["decisions"]),
        },
        "implement": lambda: {
            "phase": state["slices"][target],
            "decision_ids": [key for key, item in state["decisions"].items() if target in item["before"]],
            "feedback": {key: {name: value for name, value in item.items() if name != "text"}
                         for key, item in state["feedback"].items() if item["slice"] == target},
        },
        "review": lambda: {"current": lifecycle.get("review")},
        "harden": lambda: {"current": lifecycle.get("harden")},
        "final-review": lambda: {"current": lifecycle.get("final-review"), "completion": state["completion"]},
    }
    prefix = "../" if stage == "implement" else ""
    title = STAGES[stage][1] + (f" · {target}" if target else "")
    lines = [
        f"# AI handoff · {title}", "Generated from committed workflow state and accepted actions.",
        "## Context and dependencies",
        f"[Verbatim input log]({prefix}inputs.md) · [Decisions and knowledge gaps]({prefix}learning.md)"
        f" · [Review and revision log]({prefix}revisions.md)",
    ]
    if lifecycle.get("flow") == 2 and lifecycle.get("learning_frame"):
        lines.append(f"[Impact and effort research agenda]({prefix}learning-agenda.md)")
    if state.get("vvuq"):
        lines.append(f"[Verification, validation, and uncertainty evidence]({prefix}assurance.md)")
    if state.get("codebase") and stage != "codebase":
        lines.append(f"[Existing codebase context]({prefix}{STAGES['codebase'][0]})")
    inputs = [
        entry for entry in documentation(state)["inputs"]
        if entry["stage"] == stage or (stage == "codebase" and entry["type"] == "intent")
    ]
    if inputs:
        lines.append("Stage input: " + ", ".join(
            f"[{entry['id']}]({prefix}inputs.md#{entry['id']})" for entry in inputs
        ))
    lines.extend(["## Current state", as_json(sections[stage]())])
    if records:
        lines.extend(["## Accepted actions", as_json(records)])
    if checkpoints:
        lines.extend(["## Work checkpoints", as_json(checkpoints)])
    return "\n\n".join(lines) + "\n"


def revision_log(state):
    lines = ["# Review and revision log"]
    for key, item in state["feedback"].items():
        if item.get("kind") != "revision":
            continue
        source = item["input_id"]
        lines.extend([
            f"## {key} · {item['status']}", f"[Original request](inputs.md#{source})",
            as_json({field: value for field, value in item.items() if field != "text"}),
        ])
        for answer in item.get("answers", []):
            lines.append(f"[User's answer](inputs.md#{answer['input_id']})")
    return "\n\n".join(lines) + "\n"


def agenda_page(state):
    lifecycle = state["lifecycle"]
    frame = lifecycle["learning_frame"]
    participation = lifecycle.get("participation") or {}
    status = research_status(state)
    lines = ["# Research agenda", f"Research participation: {participation.get('mode', 'awaiting user choice')}"]
    for impact, effort in (("high", "low"), ("high", "high"), ("low", "low"), ("low", "high")):
        lines.append(f"## {impact.capitalize()} impact · {effort} effort")
        for key, gap in frame["knowledge_gaps"].items():
            if (gap["impact"], gap["effort"]) != (impact, effort):
                continue
            decision = frame["key_decisions"][gap["decision"]]
            lines.append(f"- **{key}** · {status[key]} · {gap['question']} "
                         f"Decision {gap['decision']} ({decision['question']}) due by {decision['needed_by']}; "
                         f"method: {gap['method']}.")
    extra = state["gaps"].keys() - frame["knowledge_gaps"].keys()
    if extra:
        lines.append("## Additional delivery research")
        for key in sorted(extra):
            item = state["gaps"][key]
            lines.append(f"- **{key}** · {item['status']} · {item['impact']} impact / {item['effort']} effort · "
                         f"{item['question']} (decision {item['decision']}).")
    for name in ("challenge", "plan_research"):
        for key, item in (lifecycle.get(name) or {}).get("outcomes", {}).items():
            label = "provisional, " if item.get("provisional") else ""
            lines.append(f"- Decision **{key}** ({label}{item['source']}): {item['choice']} — {item['rationale']}")
    return "\n\n".join(lines) + "\n"


def render(state, upcoming, receipts):
    saved = documentation(state)
    stage_records = {}
    learning_records = []
    for receipt in receipts:
        stage = ACTION_STAGES.get(receipt["kind"])
        if stage:
            target = receipt["target"] if stage == "implement" else None
            stage_records.setdefault((stage, target), []).append(receipt)
        elif receipt["kind"] in LEARNING_ACTIONS or receipt["kind"] == "triage":
            learning_records.append(receipt)

    paths = {
        "inputs.md": input_log(saved["inputs"]),
        "revisions.md": revision_log(state),
        "learning.md": "# Decisions and knowledge gaps\n\n" + as_json({
            "design_learning": (state.get("lifecycle") or {}).get("learning_frame"),
            "decisions": state["decisions"], "gaps": state["gaps"], "cycles": state["cycles"],
            "actions": learning_records,
        }) + "\n",
    }
    if state.get("vvuq"):
        paths["assurance.md"] = "# Verification, validation, and uncertainty evidence\n\n" + (
            "Latest recorded evidence for each action and target. Review whether its scope and assumptions still apply after revisions.\n\n"
            + as_json(state["vvuq"]) + "\n"
        )
    lifecycle = state.get("lifecycle") or {}
    if lifecycle.get("flow") == 2 and lifecycle.get("learning_frame"):
        paths["learning-agenda.md"] = agenda_page(state)
    stage = upcoming.get("mockup_preference") or ACTION_STAGES.get(upcoming["kind"])
    for mockup in lifecycle.get("mockup_preferences", {}):
        stage_records.setdefault((mockup, None), [])
    if stage:
        target = upcoming["target"] if stage == "implement" else None
        stage_records.setdefault((stage, target), [])
    if state["hypotheses"]:
        stage_records.setdefault(("design", None), [])
    if state["slices"]:
        stage_records.setdefault(("plan", None), [])
        for key, item in state["slices"].items():
            if item["deliveries"]:
                stage_records.setdefault(("implement", key), [])

    for (stage, target), records in stage_records.items():
        relative_path = f"implementation/{target}.md" if stage == "implement" else STAGES[stage][0]
        checkpoints = [
            item for item in saved["checkpoints"].values()
            if ACTION_STAGES.get(item["kind"]) == stage and (stage != "implement" or item["target"] == target)
        ]
        paths[relative_path] = handoff(state, stage, target, records, checkpoints)

    updates = saved["updates"]
    for update in updates:
        paths[update["file"]] = one_pager(update, handoff_prefix="../")
    if updates:
        paths["status.md"] = one_pager(updates[-1], handoff_prefix="")

    paths["resume.md"] = resume(state, upcoming, paths, saved)
    return paths


def resume(state, upcoming, files, saved):
    target = upcoming.get("target")
    status = f"**Next action:** `{upcoming['kind']}`" + (f" · `{target}`" if target else "")
    lines = ["# Resume Kiwi", status, describe_next(state, upcoming)]
    if "id" in upcoming:
        lines.append(f"Pending action receipt: `{upcoming['id']}`")
    checkpoint = saved["checkpoints"].get(upcoming.get("id"))
    if checkpoint is None and upcoming["kind"] == "implement":
        matching = [item for item in saved["checkpoints"].values()
                    if item["kind"] == "implement" and item["target"] == target]
        if matching:
            lines.append(f"Earlier phase checkpoint: {matching[-1]['summary']} (check against current scope).")
    if checkpoint:
        lines.extend([
            f"Latest checkpoint: {checkpoint['summary']}", f"Resume with: {checkpoint['next']}",
        ])
        for field in ("artifact", "verified", "blocker"):
            if field in checkpoint:
                lines.append(f"{field.capitalize()}: {checkpoint[field]}")
    paths = [handoff_for(upcoming)]
    if upcoming["kind"] == "wait":
        blocked = upcoming.get("blocked_by", [])
        lines.append("Waiting on: " + ", ".join(blocked))
        if upcoming.get("questions"):
            lines.extend(f"- {question}" for question in upcoming["questions"])
        elif upcoming.get("question"):
            lines.append(upcoming["question"])
        for key in blocked:
            if key in state["gaps"]:
                attempts = state["gaps"][key]["attempts"]
                if attempts and attempts[-1].get("question"):
                    lines.append(attempts[-1]["question"])
            if key in state["decisions"] and state["decisions"][key]["requested"]:
                lines.append(state["decisions"][key]["requested"])
            stage = ACTION_STAGES.get(key)
            if upcoming.get("question") and stage in ("design", "challenge", "mockup", "refined-mockup"):
                paths.append(STAGES[stage][0])
    if saved["updates"]:
        latest = saved["updates"][-1]
        lines.append(f"Latest completed stage: {latest['stage']}")
        paths.extend([latest["handoff"], "status.md"])
    if upcoming["kind"] == "implement":
        paths.append(STAGES["plan"][0])
    if state.get("codebase"):
        paths.append(STAGES["codebase"][0])
    paths.extend(["learning-agenda.md", "learning.md", "assurance.md", "revisions.md", "inputs.md"])
    links = [f"- [{path}]({path})" for path in dict.fromkeys(paths) if path in files]
    lines.extend(["## Read for this action", *links])
    return "\n\n".join(lines) + "\n"


def publish(directory, files):
    """Replace complete files under the project lock; write the resume entry point last."""
    for relative, text in files.items():
        destination = directory / relative
        content = text.encode("utf-8")
        if destination.is_file() and destination.read_bytes() == content:
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        temp_path = None
        try:
            with NamedTemporaryFile(dir=destination.parent, delete=False) as temporary:
                temp_path = Path(temporary.name)
                temporary.write(content)
            temp_path.replace(destination)
        finally:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)

"""State validation and routing for a single project."""

import re


class WorkflowError(ValueError):
    """A submission could not be applied to the project."""


def new_project(intent, mode="new"):
    return {
        "intent": statement(intent, "intent"),
        "mode": choice(mode, ("new", "existing"), "project mode"),
        "vvuq_required": True,
        "codebase": None,
        "hypotheses": [],
        "slices": {},
        "decisions": {},
        "gaps": {},
        "feedback": {},
        "cycles": [],
        "completion": None,
        "lifecycle": {
            "flow": 2,
            "context": False,
            "learning_frame": None,
            "challenge": None,
            "mockup": None,
            "planned": False,
            "review": None,
            "harden": None,
            "final-review": None,
            "discussion": [],
        },
    }


def statement(value, name):
    if not isinstance(value, str) or not value.strip():
        raise WorkflowError(f"{name} must be nonempty text")
    return value


def object_value(value, name):
    if not isinstance(value, dict):
        raise WorkflowError(f"{name} must be an object")
    return value


def text_list(value, name, *, empty=True):
    if not isinstance(value, list) or (not empty and not value):
        raise WorkflowError(f"{name} must be a list of text values")
    for item in value:
        statement(item, name)
    if len(set(value)) != len(value):
        raise WorkflowError(f"{name} contains duplicates")
    return value


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,63}", value):
        raise WorkflowError(f"Invalid record ID: {value!r}")
    return value


def choice(value, options, name):
    if value not in options:
        raise WorkflowError(f"{name} must be one of {', '.join(options)}")
    return value


def lookup(state, collection, key):
    identifier(key)
    if key not in state[collection]:
        raise WorkflowError(f"Unknown {collection} record: {key}")
    return state[collection][key]


ACTION_SKILLS = {
    "codebase-review": "kiwi-codebase",
    "intake": "kiwi-clarify",
    "frame-learning": "kiwi-clarify",
    "ask": "kiwi-clarify",
    "challenge": "kiwi-research",
    "plan-research": "kiwi-research",
    "refined-mockup": "kiwi-mockup",
    "mockup": "kiwi-mockup",
    "research": "kiwi-research",
    "prototype": "kiwi-implement",
    "spike": "kiwi-implement",
    "implement": "kiwi-implement",
    "review": "kiwi-implement",
    "harden": "kiwi-implement",
    "final-review": "kiwi-implement",
    "triage": "kiwi-review",
}


def action(kind, reason, target=None, **details):
    return {
        "kind": kind, "reason": reason, "target": target,
        "skill": ACTION_SKILLS.get(kind, "kiwi"), **details,
    }


def ready_slices(state):
    slices = state["slices"]
    return [
        key for key, item in slices.items()
        if item["status"] in ("planned", "blocked")
        and all(slices[parent]["status"] == "verified" for parent in item["depends_on"])
    ]


def due_decisions(state, slice_ids):
    return {
        key for key, decision in state["decisions"].items()
        if not decision["outcomes"] and set(slice_ids).intersection(decision["before"])
    }


def outstanding(state, decision_id):
    return [
        (key, gap) for key, gap in state["gaps"].items()
        if gap["decision"] == decision_id and gap["status"] in ("open", "waiting")
    ]


def gap_priority(gap):
    return {("high", "low"): 0, ("high", "high"): 1,
            ("low", "low"): 2, ("low", "high"): 3}.get(
        (gap.get("impact"), gap.get("effort")), 1,
    )


def agenda_gaps(lifecycle, timing):
    frame = lifecycle["learning_frame"]
    selected = set(lifecycle["participation"]["include_gaps"])
    return sorted(
        (key for key, gap in frame["knowledge_gaps"].items()
         if frame["key_decisions"][gap["decision"]]["needed_by"] == timing
         and (gap_priority(gap) != 3 or key in selected)),
        key=lambda key: gap_priority(frame["knowledge_gaps"][key]),
    )


MOCKUP_QUESTIONS = {
    "mockup": "Would you like to see an initial mockup before planning?",
    "refined-mockup": "Would you like to see a mockup based on the delivery plan before implementation?",
}


def next_mockup(lifecycle, kind, reason):
    if lifecycle.get(kind.replace("-", "_")) is not None:
        return None
    if lifecycle.get("flow") == 2:
        preference = lifecycle.get("mockup_preferences", {}).get(kind)
        if preference is None:
            return action("wait", "Choose whether to see an optional mockup.",
                          blocked_by=[f"{kind}-preference"], mockup_preference=kind,
                          question=MOCKUP_QUESTIONS[kind])
        if preference["choice"] == "skip":
            return None
    return action(kind, reason)


def before_delivery(lifecycle):
    if lifecycle["discussion"] and lifecycle["discussion"][-1]["answer"] is None:
        pending = lifecycle["discussion"][-1]
        return action(
            "wait", "A product direction or preference needs your input.",
            blocked_by=[pending["stage"]], question=pending["question"],
            **({"questions": pending["questions"]} if "questions" in pending else {}),
            **({"phase": pending["phase"]} if "phase" in pending else {}),
        )
    if not lifecycle["context"]:
        return action("intake", "Capture the user's context before proposing solutions.")
    if "learning_frame" in lifecycle and lifecycle["learning_frame"] is None:
        return action("frame-learning", "Identify Key Decisions and Knowledge Gaps before challenging the idea.")
    revised = lifecycle.get("flow") == 2
    if revised and not lifecycle.get("participation"):
        return action("wait", "Choose your level of involvement in the research.",
                      blocked_by=["learning-agenda"],
                      question="Would you like to contribute to research and decisions, or delegate them to Kiwi?")
    if lifecycle["challenge"] is None:
        details = {"gaps": agenda_gaps(lifecycle, "mockup")} if revised else {}
        return action("challenge", "Research precedent and challenge the proposed direction.", **details)
    initial = next_mockup(lifecycle, "mockup", "Show the intended experience through a nonfunctional vertical slice.")
    if initial:
        return initial
    if revised and lifecycle.get("plan_research") is None:
        gaps = agenda_gaps(lifecycle, "plan")
        if gaps:
            return action("plan-research", "Investigate the ranked gaps that inform delivery planning.", gaps=gaps)
    if not lifecycle["planned"]:
        return action("plan", "Turn the agreed direction into phases, each with a runnable demonstration.")
    if revised:
        return next_mockup(lifecycle, "refined-mockup", "Show the design with the plan and research decisions applied.")
    return None


def after_delivery(lifecycle):
    checkpoints = (
        ("review", "Review the implemented main flow against the intent and available design artifacts."),
        ("harden", "Address the edge cases and fallbacks that matter for this release."),
        ("final-review", "Verify the hardened release and prepare the final handoff."),
    )
    for kind, reason in checkpoints:
        if lifecycle[kind] is None:
            return action(kind, reason)
    return None


def dependent_slices(state, roots):
    affected = set(roots)
    while True:
        more = {
            key for key, phase in state["slices"].items()
            if key not in affected and affected.intersection(phase["depends_on"])
        }
        if not more:
            return affected
        affected.update(more)


def next_action(state, now):
    for key, feedback in state["feedback"].items():
        if feedback["status"] == "open":
            return action("triage", "Place incoming feedback in the delivery plan.", key)

    waiting = [
        (key, item) for key, item in state["feedback"].items()
        if item["status"] == "waiting"
    ]
    review_wait = None
    if waiting:
        key, item = waiting[0]
        review_wait = action(
            "wait", "A review needs your judgment before the affected work can continue.",
            blocked_by=[key], question=item["question"], review=key,
        )
        if any(not pending["hold"] for _, pending in waiting):
            return review_wait
    if state["completion"]:
        return review_wait or action("complete", state["completion"])
    if state.get("mode") == "existing" and state.get("codebase") is None:
        discussion = state["lifecycle"]["discussion"]
        if discussion and discussion[-1]["stage"] == "codebase-review" and discussion[-1]["answer"] is None:
            return before_delivery(state["lifecycle"])
        return action("codebase-review", "Understand the current codebase before clarifying the extension.")
    lifecycle = state.get("lifecycle")
    if lifecycle:
        upcoming = before_delivery(lifecycle)
        if upcoming:
            return upcoming
    elif not state["hypotheses"]:
        return action("intake", "Capture the project intent and first learning priorities.")

    cycle = state["cycles"][-1] if state["cycles"] else None
    if cycle and cycle["closed_at"] is None:
        learning_done = all(
            state["gaps"][key]["status"] in ("learned", "deferred") for key in cycle["gaps"]
        )
        if learning_done or cycle["ends_at"] <= now.isoformat():
            return action("close-cycle", "Capture the cycle's findings and update the plan.")

    held = dependent_slices(state, (phase for _, item in waiting for phase in item["hold"]))
    ready = [key for key in ready_slices(state) if key not in held]
    due = due_decisions(state, ready)
    blockers = []
    asked = any(
        gap["status"] == "waiting" and gap["decision"] in due
        for gap in state["gaps"].values()
    ) or any(state["decisions"][key]["requested"] for key in due)
    cycle_active = cycle and cycle["closed_at"] is None
    in_cycle = cycle["gaps"] if cycle_active else []
    if not cycle_active:
        upcoming = [
            key for key, gap in state["gaps"].items()
            if gap["decision"] in due and gap["status"] == "open"
            and (gap["method"] != "ask" or not asked)
        ]
        if upcoming:
            return action("open-cycle", "Timebox learning for the next decisions.", gaps=upcoming)
    gap_order = sorted(
        state["gaps"], key=lambda key: (
            state["gaps"][key]["decision"] not in due,
            state["gaps"][key]["method"] == "ask",
            gap_priority(state["gaps"][key]),
        ),
    )
    for key in gap_order:
        gap = state["gaps"][key]
        if (key not in in_cycle and gap["decision"] not in due) or gap["status"] != "open":
            continue
        if held and set(state["decisions"][gap["decision"]]["before"]).issubset(held):
            continue
        if gap["method"] == "ask" and (asked or gap["decision"] not in due):
            continue
        return action(gap["method"], "Resolve a knowledge gap before committing.", key)

    for key, decision in state["decisions"].items():
        if key not in due:
            continue
        unanswered = outstanding(state, key)
        if any(gap["status"] == "waiting" or gap["method"] == "ask" for _, gap in unanswered):
            blockers.extend(gap_id for gap_id, _ in unanswered)
            continue
        if decision["owner"] == "user" and asked:
            blockers.append(key)
            continue
        return action(
            "decide", "A dependent slice is ready and needs this decision.", key,
            owner=decision["owner"],
        )

    for key in ready:
        if state["slices"][key]["status"] == "planned" and not due_decisions(state, [key]):
            return action("implement", "The slice's prerequisites and decisions are ready.", key)

    if review_wait:
        return review_wait
    if blockers:
        return action("wait", "User input blocks the remaining ready work.", blocked_by=blockers)
    if lifecycle and state["slices"] and all(
        item["status"] == "verified" for item in state["slices"].values()
    ):
        if cycle_active:
            return action("close-cycle", "Record remaining learning before reviewing delivery.")
        upcoming = after_delivery(lifecycle)
        if upcoming:
            return upcoming
    return action("plan", "Plan the next learning cycle or slice, or finish delivery.")

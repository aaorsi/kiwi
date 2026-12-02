"""Validate and apply skill results and user input."""

from datetime import timedelta

from .workflow import (
    WorkflowError, choice, identifier, lookup, object_value, statement, text_list,
)


def add_records(state, payload):
    for key, data in object_value(payload.get("slices", {}), "slices").items():
        identifier(key)
        data = object_value(data, "slice")
        item = {
            "outcome": statement(data.get("outcome"), "slice outcome"),
            "checks": text_list(data.get("checks"), "slice checks", empty=False),
            "depends_on": text_list(data.get("depends_on", []), "slice dependencies"),
            "status": "planned",
            "deliveries": [],
        }
        if key in state["slices"]:
            raise WorkflowError(f"Slice {key} already exists")
        if "lifecycle" in state:
            item["prototype"] = statement(data.get("prototype"), "planned phase demonstration")
        state["slices"][key] = item

    for key in text_list(payload.get("retry_slices", []), "retry slices"):
        item = lookup(state, "slices", key)
        if item["status"] != "blocked":
            raise WorkflowError(f"Slice {key} is not blocked")
        item["status"] = "planned"

    validate_dependencies(state)
    for key, data in object_value(payload.get("decisions", {}), "decisions").items():
        identifier(key)
        data = object_value(data, "decision")
        before = text_list(data.get("before"), "dependent slices", empty=False)
        for slice_id in before:
            lookup(state, "slices", slice_id)
        if key in state["decisions"]:
            raise WorkflowError(f"Decision {key} already exists")
        state["decisions"][key] = {
            "question": statement(data.get("question"), "decision question"),
            "owner": choice(data.get("owner"), ("agent", "user"), "owner"),
            "before": before,
            "deadline": statement(data.get("deadline"), "last responsible moment"),
            "requested": None,
            "outcomes": [],
            "history": [],
        }

    for key, data in object_value(payload.get("gaps", {}), "gaps").items():
        identifier(key)
        data = object_value(data, "gap")
        lookup(state, "decisions", data.get("decision"))
        if key in state["gaps"]:
            raise WorkflowError(f"Gap {key} already exists")
        state["gaps"][key] = {
            "decision": data["decision"],
            "question": statement(data.get("question"), "gap question"),
            "method": choice(data.get("method"), ("ask", "prototype", "spike", "research"), "method"),
            "status": "open",
            "attempts": [],
        }

    for key in text_list(payload.get("retry_gaps", []), "retry gaps"):
        gap = lookup(state, "gaps", key)
        if gap["status"] != "deferred":
            raise WorkflowError(f"Gap {key} is not deferred")
        gap["status"] = "open"

    for note in text_list(payload.get("assumptions", []), "assumptions"):
        state.setdefault("assumptions", []).append(note)


def validate_dependencies(state):
    remaining = {key: set(item["depends_on"]) for key, item in state["slices"].items()}
    while remaining:
        available = {key for key, parents in remaining.items() if not parents}
        if not available:
            raise WorkflowError("Slice dependencies contain a cycle or unknown slice")
        remaining = {
            key: parents - available for key, parents in remaining.items()
            if key not in available
        }


def open_cycle(state, data, now):
    data = object_value(data, "cycle")
    if state["cycles"] and state["cycles"][-1]["closed_at"] is None:
        raise WorkflowError("Close the running cycle before opening another")
    gaps = text_list(data.get("gaps"), "cycle gaps", empty=False)
    for key in gaps:
        if lookup(state, "gaps", key)["status"] != "open":
            raise WorkflowError(f"Cycle gap {key} must be open")
    minutes = data.get("minutes")
    if type(minutes) is not int or not 1 <= minutes <= 10080:
        raise WorkflowError("Cycle minutes must be an integer between 1 and 10080")
    state["cycles"].append({
        "gaps": gaps,
        "started_at": now.isoformat(),
        "ends_at": (now + timedelta(minutes=minutes)).isoformat(),
        "closed_at": None,
    })


def plan(state, payload, now, *, intake=False):
    if intake:
        state["hypotheses"].append({
            "text": statement(payload.get("hypothesis"), "core hypothesis"),
            "source": "agent interpretation of original intent",
        })
    elif "hypothesis" in payload:
        raise WorkflowError("Use user input to revise the core hypothesis")
    add_records(state, payload)
    if "cycle" in payload:
        open_cycle(state, payload["cycle"], now)
    if "finish" in payload:
        if intake or not state["slices"] or any(
            item["status"] != "verified" for item in state["slices"].values()
        ):
            raise WorkflowError("Finish requires verified delivery of every planned slice")
        if state["cycles"] and state["cycles"][-1]["closed_at"] is None:
            raise WorkflowError("Close the current learning cycle before finishing")
        if "lifecycle" in state:
            raise WorkflowError("Complete this project through final-review")
        state["completion"] = statement(payload["finish"], "completion summary")
    elif not any(payload.get(key) for key in (
        "slices", "decisions", "gaps", "retry_slices", "retry_gaps", "cycle",
    )):
        raise WorkflowError("A plan must add work, retry work, start a cycle, or finish")


def request_direction(lifecycle, stage, question):
    lifecycle["discussion"].append({
        "stage": stage,
        "question": statement(question, "question sent to user"),
        "answer": None,
    })


def early_stage(state, kind, payload):
    lifecycle = state["lifecycle"]
    if {"slices", "decisions", "gaps", "cycle", "finish"}.intersection(payload):
        raise WorkflowError("Delivery planning starts after the mockup")
    if kind == "intake":
        if "question" in payload:
            request_direction(lifecycle, kind, payload["question"])
            return
        state["hypotheses"].append({
            "text": statement(payload.get("hypothesis"), "core hypothesis"),
            "source": "agent interpretation of original intent",
        })
        lifecycle["context"] = True
    elif kind == "challenge":
        disposition = choice(payload.get("direction"), ("proceed", "ask"), "design direction")
        lifecycle["challenge"] = {
            "comparison": statement(payload.get("comparison"), "comparison with precedent"),
            "recommendation": statement(payload.get("recommendation"), "design recommendation"),
            "evidence": text_list(payload.get("evidence"), "research evidence", empty=False),
        }
        lifecycle.setdefault("challenges", []).append(lifecycle["challenge"])
        if disposition == "ask":
            request_direction(lifecycle, kind, payload.get("question"))
    else:
        lifecycle["mockup"] = {
            "artifact": statement(payload.get("artifact"), "nonfunctional mockup artifact"),
            "journey": statement(payload.get("journey"), "end-to-end journey shown"),
        }
        lifecycle.setdefault("mockups", []).append(lifecycle["mockup"])
        if "question" in payload:
            request_direction(lifecycle, kind, payload["question"])
    for note in text_list(payload.get("assumptions", []), "assumptions"):
        state.setdefault("assumptions", []).append(note)


def invalidate_reviews(state):
    lifecycle = state.get("lifecycle")
    if lifecycle:
        for kind in ("review", "harden", "final-review"):
            lifecycle[kind] = None
    state["completion"] = None


def checkpoint(state, kind, payload):
    summary = statement(payload.get("summary"), "review summary")
    status = choice(payload.get("status"), ("pass", "rework"), "review status")
    evidence = text_list(payload.get("evidence"), "review evidence", empty=False)
    lifecycle = state["lifecycle"]
    record = {"stage": kind, "summary": summary, "evidence": evidence, "status": status}
    if kind == "harden":
        record["cases"] = text_list(payload.get("cases"), "edge cases and fallback outcomes")
    if status == "rework":
        for key in text_list(payload.get("reopen_slices"), "slices to rework", empty=False):
            lookup(state, "slices", key)["status"] = "planned"
        invalidate_reviews(state)
    else:
        lifecycle[kind] = record
        if kind == "final-review":
            state["completion"] = summary
    lifecycle.setdefault("reviews", []).append(record)


def apply_result(state, action, payload, now):
    kind, target = action["kind"], action["target"]
    lifecycle = state.get("lifecycle")
    if lifecycle and kind in ("intake", "challenge", "mockup"):
        early_stage(state, kind, payload)
    elif lifecycle and kind in ("review", "harden", "final-review"):
        checkpoint(state, kind, payload)
    elif kind in ("intake", "plan"):
        plan(state, payload, now, intake=kind == "intake")
        if lifecycle:
            if not state["slices"]:
                raise WorkflowError("Plan at least one phase with a runnable prototype")
            lifecycle["planned"] = True
    elif kind in ("ask", "prototype", "spike", "research"):
        learn(state, kind, target, payload, now)
    elif kind == "decide":
        decision = lookup(state, "decisions", target)
        if decision["owner"] == "user":
            decision["requested"] = statement(payload.get("question"), "decision request")
        else:
            decide(decision, payload, "agent")
    elif kind == "open-cycle":
        open_cycle(state, {"gaps": action["gaps"], "minutes": payload.get("minutes")}, now)
    elif kind == "close-cycle":
        cycle = state["cycles"][-1]
        cycle["summary"] = statement(payload.get("summary"), "cycle summary")
        cycle["closed_at"] = now.isoformat()
        for key in cycle["gaps"]:
            gap = state["gaps"][key]
            if gap["status"] == "open":
                gap["status"] = "deferred"
                gap["attempts"].append({"reason": "Cycle timebox ended before resolution"})
    elif kind == "implement":
        deliver(lookup(state, "slices", target), payload)
    elif kind == "triage":
        triage(state, target, payload)
    else:
        raise WorkflowError(f"Unsupported action {kind}")


def learn(state, kind, target, payload, now):
    gap = lookup(state, "gaps", target)
    if "defer" in payload:
        gap["status"] = "deferred"
        attempt = {"reason": statement(payload["defer"], "deferral reason")}
        if "artifact" in payload:
            attempt["artifact"] = statement(payload["artifact"], "artifact")
        if "evidence" in payload:
            attempt["evidence"] = text_list(payload["evidence"], "evidence")
    elif kind == "ask":
        gap["status"] = "waiting"
        attempt = {"question": statement(payload.get("question"), "question sent to user")}
    else:
        gap["status"] = "learned"
        attempt = {
            "finding": statement(payload.get("finding"), "finding"),
            "evidence": text_list(payload.get("evidence"), "evidence", empty=False),
        }
        if kind in ("prototype", "spike"):
            attempt["artifact"] = statement(payload.get("artifact"), "prototype artifact")
        if kind == "research":
            options = object_value(payload.get("options"), "research options")
            if not options:
                raise WorkflowError("Research needs at least one viable approach")
            if len(options) == 1:
                attempt["why_only_one"] = statement(payload.get("why_only_one"), "alternatives considered")
            attempt["criteria"] = text_list(payload.get("criteria"), "criteria", empty=False)
            attempt["options"] = {
                statement(name, "option"): statement(detail, "trade-offs")
                for name, detail in options.items()
            }
    gap["attempts"].append({**attempt, "at": now.isoformat()})
    add_records(state, payload)


def decide(decision, payload, source):
    if decision["outcomes"]:
        raise WorkflowError("Reopen the decision before recording a new outcome")
    decision["outcomes"].append({
        "choice": statement(payload.get("choice"), "choice"),
        "rationale": statement(payload.get("rationale"), "decision rationale"),
        "evidence": text_list(payload.get("evidence", []), "decision evidence"),
        "revisit_if": statement(payload.get("revisit_if"), "reopen condition"),
        "source": source,
    })
    decision["requested"] = None


def deliver(item, payload):
    status = choice(payload.get("status"), ("verified", "blocked"), "delivery status")
    if status == "verified":
        evidence = object_value(payload.get("verification"), "verification")
        if set(evidence) != set(item["checks"]):
            raise WorkflowError("Verification must cover every agreed acceptance check")
        for value in evidence.values():
            statement(value, "verification evidence")
        result = {"artifact": statement(payload.get("artifact"), "artifact"), "verification": evidence}
        if "prototype" in item:
            result["prototype_evidence"] = statement(
                payload.get("prototype_evidence"), "how to run and observe the planned prototype",
            )
    else:
        result = {"blocker": statement(payload.get("blocker"), "blocker")}
    item["deliveries"].append(result)
    item["status"] = status


def reopen(state, key, reason):
    decision = lookup(state, "decisions", key)
    decision["history"].append({"reason": reason, "outcomes": decision["outcomes"]})
    decision["outcomes"] = []
    decision["requested"] = None
    for slice_id in decision["before"]:
        item = lookup(state, "slices", slice_id)
        if item["status"] == "verified":
            item["status"] = "planned"


def triage(state, target, payload):
    feedback = lookup(state, "feedback", target)
    status = choice(payload.get("status"), ("correction", "planned", "scope-change"), "disposition")
    reason = statement(payload.get("reason"), "disposition reason")
    lifecycle = state.get("lifecycle")
    if "plan" in payload:
        if lifecycle and not lifecycle["planned"]:
            raise WorkflowError("Record design feedback before adding implementation work")
        if not feedback["authorized"]:
            raise WorkflowError("This feedback does not authorize new work")
        add_records(state, object_value(payload["plan"], "feedback plan"))
        invalidate_reviews(state)
    slice_id = payload.get("slice", feedback["slice"])
    mockup = lifecycle["mockup"] if lifecycle and not lifecycle["planned"] else None
    if status == "correction" and slice_id is None and mockup and feedback["artifact"] == mockup["artifact"]:
        lifecycle["mockup"] = None
    elif status != "scope-change":
        item = lookup(state, "slices", slice_id)
        if status == "correction":
            item["status"] = "planned"
            invalidate_reviews(state)
        elif item["status"] == "verified":
            raise WorkflowError("Planned feedback must point to an upcoming slice")
    elif slice_id is not None:
        lookup(state, "slices", slice_id)
    feedback.update(status=status, reason=reason, slice=slice_id)
    for key in text_list(payload.get("reopen", []), "reopened decisions"):
        reopen(state, key, reason)
        invalidate_reviews(state)


def user_input(state, payload, now):
    kind = choice(
        payload.get("type"), ("stage-answer", "answer", "decision", "feedback", "revise-intent"),
        "input type",
    )
    if kind == "stage-answer":
        lifecycle = state.get("lifecycle")
        discussion = lifecycle["discussion"] if lifecycle else []
        stage = payload.get("target")
        if not discussion or discussion[-1]["answer"] is not None or discussion[-1]["stage"] != stage:
            raise WorkflowError("No discussion question is waiting for this stage")
        discussion[-1]["answer"] = statement(payload.get("text"), "user answer")
        if payload.get("redo_mockup") is True:
            if stage != "mockup":
                raise WorkflowError("Only mockup feedback can request a revised mockup")
            lifecycle["mockup"] = None
    elif kind == "answer":
        gap = lookup(state, "gaps", payload.get("target"))
        if gap["status"] != "waiting":
            raise WorkflowError("The gap is not waiting for an answer")
        if payload.get("defer") is True:
            gap["status"] = "deferred"
        else:
            gap["status"] = "learned"
        gap["attempts"].append({
            "answer": statement(payload.get("text"), "user answer"),
            "source": "user", "at": now.isoformat(),
        })
    elif kind == "decision":
        decision = lookup(state, "decisions", payload.get("target"))
        if not decision["requested"]:
            raise WorkflowError("No explicit decision is waiting for the user")
        if payload.get("delegate") is True:
            decision["history"].append({
                "delegation": statement(payload.get("text"), "explicit user delegation"),
            })
            decision["owner"] = "agent"
            decision["requested"] = None
        else:
            decide(decision, payload, "user")
    elif kind == "feedback":
        key = identifier(payload.get("id"))
        if key in state["feedback"]:
            raise WorkflowError(f"Feedback {key} already exists")
        slice_id = payload.get("slice")
        if slice_id is not None:
            lookup(state, "slices", slice_id)
        state["feedback"][key] = {
            "text": statement(payload.get("text"), "feedback"),
            "artifact": statement(payload.get("artifact"), "artifact"),
            "slice": slice_id, "status": "open",
            "authorized": payload.get("authorized") is True,
        }
    else:
        revision = statement(payload.get("text"), "user's revised intent")
        state["hypotheses"].append({"text": revision, "source": "user"})
        lifecycle = state.get("lifecycle")
        if lifecycle and not lifecycle["planned"]:
            if lifecycle["discussion"] and lifecycle["discussion"][-1]["answer"] is None:
                lifecycle["discussion"][-1]["answer"] = revision
            lifecycle.update(context=True, challenge=None, mockup=None)
        invalidate_reviews(state)
        for key in text_list(payload.get("reopen", []), "reopened decisions"):
            reopen(state, key, payload["text"])

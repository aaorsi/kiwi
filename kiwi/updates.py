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
            "method": choice(data.get("method"), ("ask", "prototype", "research"), "method"),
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
        state["completion"] = statement(payload["finish"], "completion summary")
    elif not any(payload.get(key) for key in (
        "slices", "decisions", "gaps", "retry_slices", "retry_gaps", "cycle",
    )):
        raise WorkflowError("A plan must add work, retry work, start a cycle, or finish")


def apply_result(state, action, payload, now):
    kind, target = action["kind"], action["target"]
    if kind in ("intake", "plan"):
        plan(state, payload, now, intake=kind == "intake")
    elif kind in ("ask", "prototype", "research"):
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
        if kind == "prototype":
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
    if "plan" in payload:
        if not feedback["authorized"]:
            raise WorkflowError("This feedback does not authorize new work")
        add_records(state, object_value(payload["plan"], "feedback plan"))
        state["completion"] = None
    slice_id = payload.get("slice", feedback["slice"])
    if status != "scope-change":
        item = lookup(state, "slices", slice_id)
        if status == "correction":
            item["status"] = "planned"
            state["completion"] = None
        elif item["status"] == "verified":
            raise WorkflowError("Planned feedback must point to an upcoming slice")
    elif slice_id is not None:
        lookup(state, "slices", slice_id)
    feedback.update(status=status, reason=reason, slice=slice_id)
    for key in text_list(payload.get("reopen", []), "reopened decisions"):
        reopen(state, key, reason)
        state["completion"] = None


def user_input(state, payload, now):
    kind = choice(
        payload.get("type"), ("answer", "decision", "feedback", "revise-intent"),
        "input type",
    )
    if kind == "answer":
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
        state["hypotheses"].append({
            "text": statement(payload.get("text"), "user's revised intent"),
            "source": "user",
        })
        state["completion"] = None
        for key in text_list(payload.get("reopen", []), "reopened decisions"):
            reopen(state, key, payload["text"])

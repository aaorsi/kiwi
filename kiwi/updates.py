"""Validate and apply skill results and user input."""

from datetime import timedelta

from .workflow import (
    WorkflowError, choice, dependent_slices, gap_priority, identifier, lookup, object_value, statement, text_list,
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
        revised = (state.get("lifecycle") or {}).get("flow") == 2
        methods = ("spike", "research") if revised else ("ask", "prototype", "spike", "research")
        state["gaps"][key] = {
            "decision": data["decision"],
            "question": statement(data.get("question"), "gap question"),
            "method": choice(data.get("method"), methods, "research method"),
            "status": "open",
            "attempts": [],
        }
        if revised:
            gap = state["gaps"][key]
            gap.update(rating(data))
            included = (state["lifecycle"].get("participation") or {}).get("include_gaps", [])
            if gap_priority(gap) == 3 and key not in included:
                gap["status"] = "deferred"
                gap["attempts"].append({"reason": "Low impact and high effort; user selection required."})

    for key in text_list(payload.get("retry_gaps", []), "retry gaps"):
        gap = lookup(state, "gaps", key)
        included = ((state.get("lifecycle") or {}).get("participation") or {}).get("include_gaps", [])
        if "impact" in gap and gap_priority(gap) == 3 and key not in included:
            raise WorkflowError("Low-impact, high-effort research needs explicit user selection")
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
    if "phase_edits" in payload:
        edited = apply_phase_edits(state, payload["phase_edits"])
        if edited:
            invalidate_phases(state, edited)
            invalidate_reviews(state)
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
        "slices", "decisions", "gaps", "retry_slices", "retry_gaps", "cycle", "phase_edits",
    )):
        lifecycle = state.get("lifecycle")
        if not (lifecycle and lifecycle.get("replan") and "summary" in payload):
            raise WorkflowError("A plan must add work, retry work, start a cycle, or finish")
        statement(payload["summary"], "revised plan summary")


def request_direction(lifecycle, stage, question):
    lifecycle["discussion"].append({
        "stage": stage,
        "question": statement(question, "question sent to user"),
        "answer": None,
    })


def rating(item):
    return {key: choice(item.get(key), ("low", "high"), key) for key in ("impact", "effort")}


def capture_learning_frame(payload, *, revised):
    decisions = {}
    for key, item in object_value(payload.get("key_decisions"), "Key Decisions").items():
        identifier(key)
        item = object_value(item, "Key Decision")
        decisions[key] = {
            "question": statement(item.get("question"), "decision question"),
            "needed_by": choice(item.get("needed_by"), ("mockup", "plan", "implementation"), "decision timing"),
            "why": statement(item.get("why"), "what the decision changes"),
        }
    gaps = {}
    for key, item in object_value(payload.get("knowledge_gaps"), "Knowledge Gaps").items():
        identifier(key)
        item = object_value(item, "Knowledge Gap")
        decision = identifier(item.get("decision"))
        if decision not in decisions:
            raise WorkflowError(f"Knowledge Gap {key} must link to a Key Decision")
        methods = ("research", "experiment") if revised else ("research", "user", "mockup", "experiment")
        gaps[key] = {
            "question": statement(item.get("question"), "gap question"),
            "decision": decision,
            "method": choice(item.get("method"), methods, "learning method"),
        }
        if revised:
            gaps[key].update(rating(item))
    if not decisions or set(decisions) != {item["decision"] for item in gaps.values()}:
        raise WorkflowError("Identify at least one Key Decision and a Knowledge Gap for each decision")
    return {"key_decisions": decisions, "knowledge_gaps": gaps}


def discovery_questions(lifecycle, payload):
    if "questions" not in payload:
        if "question" in payload:
            request_direction(lifecycle, "intake", payload["question"])
            return True
        return False
    questions = text_list(payload["questions"], "context questions", empty=False)
    request_direction(lifecycle, "intake", questions[0])
    lifecycle["discussion"][-1]["questions"] = questions
    return True


def covered_questions(lifecycle):
    return {
        " ".join(question.split()).casefold()
        for item in lifecycle["discussion"] if item["stage"] == "intake" and item["answer"]
        and not item.get("superseded")
        for question in item.get("questions", [item["question"]])
    }


def challenge_findings(lifecycle, payload):
    frame = lifecycle.get("learning_frame")
    if frame is None:
        return {}
    gaps = frame["knowledge_gaps"]
    findings = object_value(payload.get("gap_findings", {}), "challenge gap findings")
    if findings.keys() - gaps.keys():
        raise WorkflowError("Challenge findings must reference known Knowledge Gap IDs")
    required = {
        key for key, item in gaps.items()
        if item["method"] == "research"
        and frame["key_decisions"][item["decision"]]["needed_by"] == "mockup"
    }
    if required - findings.keys():
        raise WorkflowError("Address each research gap due before the mockup, including inconclusive findings")
    return {key: statement(value, "gap finding") for key, value in findings.items()}


def record_research(lifecycle, action, payload):
    kind = action["kind"]
    frame = lifecycle["learning_frame"]
    gaps = frame["knowledge_gaps"]
    scheduled = action["gaps"]
    findings = object_value(payload.get("findings", {}), "research findings")
    if set(findings) != set(scheduled):
        raise WorkflowError("Supply a finding for every scheduled gap in this research round")
    recorded = {}
    for key in scheduled:
        item = object_value(findings[key], "research finding")
        status = choice(item.get("status"), ("resolved", "inconclusive", "deferred"), "finding status")
        if status == "deferred" and gap_priority(gaps[key]) == 0:
            raise WorkflowError("Attempt high-impact, low-effort research before the decision")
        evidence = text_list(item.get("evidence"), "supporting evidence", empty=status == "deferred")
        recorded[key] = {
            "status": status,
            "finding": statement(item.get("finding"), "research finding"),
            "evidence": evidence,
        }
    decisions = object_value(payload.get("key_decision_outcomes", {}), "Key Decision outcomes")
    due = {gaps[key]["decision"] for key in scheduled}
    if set(decisions) != due:
        raise WorkflowError("Record an outcome for each decision informed by this round")
    outcomes = {}
    for key, item in decisions.items():
        item = object_value(item, "Key Decision outcome")
        sources = text_list(item.get("gaps"), "supporting gap IDs", empty=False)
        if any(source not in recorded or gaps[source]["decision"] != key for source in sources):
            raise WorkflowError("Decision evidence must refer to linked findings from this round")
        outcomes[key] = {
            "choice": statement(item.get("choice"), "decision or provisional choice"),
            "rationale": statement(item.get("rationale"), "decision rationale"),
            "gaps": sources,
            "source": "kiwi",
            "provisional": any(value["status"] != "resolved" for gap, value in recorded.items()
                               if gaps[gap]["decision"] == key),
        }
    contribution = lifecycle["participation"]["mode"] == "collaborate" and bool(due)
    if contribution or payload.get("direction") == "ask":
        request_direction(lifecycle, kind, payload.get("question"))
    return {"findings": recorded, "outcomes": outcomes}


def early_stage(state, action, payload):
    kind = action["kind"]
    lifecycle = state["lifecycle"]
    if {"slices", "decisions", "gaps", "cycle", "finish"}.intersection(payload):
        raise WorkflowError("Delivery planning starts after the concept challenge and any requested initial mockup")
    if kind == "intake":
        if discovery_questions(lifecycle, payload):
            return
        if "learning_frame" in lifecycle and len(covered_questions(lifecycle)) < 2:
            raise WorkflowError("Capture replies to several context questions before closing intake")
        state["hypotheses"].append({
            "text": statement(payload.get("hypothesis"), "core hypothesis"),
            "source": "agent interpretation of original intent",
        })
        lifecycle["context"] = True
    elif kind == "frame-learning":
        lifecycle["learning_frame"] = capture_learning_frame(payload, revised=lifecycle.get("flow") == 2)
    elif kind == "plan-research":
        lifecycle["plan_research"] = record_research(lifecycle, action, payload)
    elif kind == "refined-mockup":
        artifact = statement(payload.get("artifact"), "refined mockup artifact")
        initial = lifecycle["mockup"]
        if initial and artifact == initial["artifact"]:
            raise WorkflowError("Save the second mockup separately from the initial mockup")
        lifecycle["refined_mockup"] = {
            "artifact": artifact, "journey": statement(payload.get("journey"), "refined journey"),
            "changes": text_list(payload.get("changes", []), "design changes", empty=initial is None),
            "functional": text_list(payload.get("functional"), "functional requirements", empty=False),
            "nonfunctional": text_list(payload.get("nonfunctional"), "non-functional requirements", empty=False),
            "design_basis": statement(payload.get("design_basis"), "decisions and unresolved gaps informing the mockup"),
        }
        if "question" in payload:
            request_direction(lifecycle, kind, payload["question"])
    elif kind == "challenge":
        disposition = choice(payload.get("direction"), ("proceed", "ask"), "design direction")
        lifecycle["challenge"] = {
            "comparison": statement(payload.get("comparison"), "comparison with precedent"),
            "recommendation": statement(payload.get("recommendation"), "design recommendation"),
            "evidence": text_list(payload.get("evidence"), "research evidence", empty=False),
            **(record_research(lifecycle, action, payload) if lifecycle.get("flow") == 2
               else {"gap_findings": challenge_findings(lifecycle, payload)}),
        }
        lifecycle.setdefault("challenges", []).append(lifecycle["challenge"])
        if disposition == "ask" and lifecycle.get("flow") != 2:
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
        if kind == "harden" and lifecycle.get("flow") == 2:
            request_direction(lifecycle, "release-feedback", "What edge cases, fallbacks, or unresolved gaps should we revisit before release?")
        if kind == "final-review":
            state["completion"] = summary
    lifecycle.setdefault("reviews", []).append(record)


def codebase_context(payload):
    evidence = payload.get("evidence")
    if not isinstance(evidence, list) or not evidence:
        raise WorkflowError("Codebase review requires evidence from a repository file or documentation supplied by the user")
    sources = []
    for entry in evidence:
        entry = object_value(entry, "codebase evidence")
        source = "input_id" if "input_id" in entry else "path"
        sources.append({
            source: statement(entry.get(source), "documentation source"),
            "observation": statement(entry.get("observation"), "observation from source"),
        })
    return {
        "summary": statement(payload.get("summary"), "codebase summary"),
        "related_flow": statement(payload.get("related_flow"), "existing behavior relevant to the extension"),
        "entry_points": text_list(payload.get("entry_points"), "entry points"),
        "constraints": text_list(payload.get("constraints"), "constraints"),
        "verification": text_list(payload.get("verification"), "verification commands or results"),
        "unknowns": text_list(payload.get("unknowns"), "remaining unknowns"),
        "evidence": sources,
    }


def validate_learning_schedule(state):
    lifecycle = state["lifecycle"]
    frame = lifecycle["learning_frame"]
    selected = lifecycle["participation"]["include_gaps"]
    for key, gap in frame["knowledge_gaps"].items():
        decision = gap["decision"]
        if frame["key_decisions"][decision]["needed_by"] != "implementation":
            continue
        if gap_priority(gap) == 3 and key not in selected:
            continue
        scheduled = state["gaps"].get(key)
        if not scheduled or scheduled["decision"] != decision:
            raise WorkflowError(f"Schedule {key} against its Key Decision {decision} and affected implementation phases")


def apply_result(state, action, payload, now):
    kind, target = action["kind"], action["target"]
    lifecycle = state.get("lifecycle")
    if kind == "codebase-review":
        if "question" in payload:
            request_direction(lifecycle, kind, payload["question"])
        else:
            state["codebase"] = codebase_context(payload)
    elif lifecycle and kind in ("intake", "frame-learning", "challenge", "mockup", "plan-research", "refined-mockup"):
        early_stage(state, action, payload)
    elif lifecycle and kind in ("review", "harden", "final-review"):
        checkpoint(state, kind, payload)
    elif kind in ("intake", "plan"):
        plan(state, payload, now, intake=kind == "intake")
        if lifecycle:
            if not state["slices"]:
                raise WorkflowError("Plan at least one phase with a runnable prototype")
            if lifecycle.get("flow") == 2:
                validate_learning_schedule(state)
                if "requirements" in payload or "requirements" not in lifecycle:
                    requirements = object_value(payload.get("requirements"), "delivery requirements")
                    lifecycle["requirements"] = {
                        key: text_list(requirements.get(key), key, empty=False)
                        for key in ("functional", "nonfunctional")
                    }
                lifecycle["refined_mockup"] = None
            lifecycle["planned"] = True
            lifecycle.pop("replan", None)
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
        if lifecycle and lifecycle.get("flow") == 2 and payload.get("status") == "verified":
            request_direction(lifecycle, "prototype-feedback", "What worked in this runnable prototype, and what should change?")
            lifecycle["discussion"][-1]["phase"] = target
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
    if feedback.get("kind") == "revision":
        apply_revision(state, feedback, payload)
        return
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


def apply_phase_edits(state, edits):
    edited = []
    for key, fields in object_value(edits, "phase edits").items():
        phase = lookup(state, "slices", key)
        fields = object_value(fields, "phase edit")
        if not fields or fields.keys() - {"outcome", "checks", "prototype", "depends_on"}:
            raise WorkflowError("Phase edits must change the outcome, checks, prototype, or dependencies")
        previous = {}
        for name, value in fields.items():
            if name in ("outcome", "prototype"):
                value = statement(value, name)
            else:
                value = text_list(value, name, empty=name == "depends_on")
            if phase.get(name) != value:
                previous[name] = phase.get(name)
                phase[name] = value
        if previous:
            phase.setdefault("revisions", []).append(previous)
            edited.append(key)
    validate_dependencies(state)
    return edited


def invalidate_phases(state, selected):
    affected = dependent_slices(state, selected)
    for key in affected:
        lookup(state, "slices", key)["status"] = "planned"
    return affected


def apply_revision(state, feedback, payload):
    outcome = choice(payload.get("status"), ("apply", "noted", "deferred", "needs-input"), "review outcome")
    reason = statement(payload.get("reason"), "review reasoning")
    changes = {
        "hypothesis", "assumptions", "revisit", "reopen", "refresh_gaps", "phase_edits", "recheck_slices", "plan",
        "include_gaps",
    }
    if outcome != "apply" and changes.intersection(payload):
        raise WorkflowError("Only an applied review can change project context")
    if outcome == "needs-input":
        question = statement(payload.get("question"), "review question")
        hold = text_list(payload.get("hold", []), "affected phases")
        for key in hold:
            lookup(state, "slices", key)
        feedback.update(status="waiting", reason=reason, question=question, hold=hold)
        feedback.setdefault("questions", []).append({"question": question})
        return
    if outcome != "apply":
        feedback.update(status=outcome, reason=reason)
        return
    if not feedback["authorized"]:
        raise WorkflowError("The user must authorize the requested revision")
    if not changes.intersection(payload):
        raise WorkflowError("An applied review needs an explicit change to project context")

    lifecycle = state.get("lifecycle")
    if "include_gaps" in payload:
        if not lifecycle or not lifecycle.get("participation"):
            raise WorkflowError("Select the research participation mode before adding optional research")
        included = text_list(payload["include_gaps"], "user-selected gap IDs")
        known = lifecycle["learning_frame"]["knowledge_gaps"].keys() | state["gaps"].keys()
        if set(included) - known:
            raise WorkflowError("Review must select known Knowledge Gap IDs")
        lifecycle["participation"]["include_gaps"] = list(dict.fromkeys(
            lifecycle["participation"]["include_gaps"] + included
        ))
        frame = lifecycle["learning_frame"]
        for key in included:
            if key in state["gaps"] or key not in frame["knowledge_gaps"]:
                continue
            gap = frame["knowledge_gaps"][key]
            timing = frame["key_decisions"][gap["decision"]]["needed_by"]
            if timing == "mockup":
                lifecycle["challenge"] = None
            elif timing == "plan":
                lifecycle["plan_research"] = None
            elif lifecycle["planned"]:
                lifecycle.update(planned=False, replan=True, refined_mockup=None)
    if "hypothesis" in payload:
        state["hypotheses"].append({
            "text": statement(payload["hypothesis"], "revised understanding"),
            "source": "interpreted from the user's revision",
            "input_id": feedback["answers"][-1]["input_id"] if feedback.get("answers") else feedback["input_id"],
        })
        if lifecycle:
            lifecycle["context"] = True

    if "assumptions" in payload:
        feedback["previous_assumptions"] = state.get("assumptions", [])
        state["assumptions"] = text_list(payload["assumptions"], "updated assumptions")

    reconsider = payload.get("revisit")
    if reconsider is None and lifecycle and "hypothesis" in payload:
        reconsider = "challenge"
    if reconsider is not None:
        choice(reconsider, ("challenge", "mockup", "plan", "refined-mockup", "review", "harden", "final-review"), "revisited stage")
        if not lifecycle:
            raise WorkflowError("This project predates the staged workflow")
        if reconsider in ("mockup", "refined-mockup") and lifecycle.get("flow") == 2:
            lifecycle.setdefault("mockup_preferences", {})[reconsider] = {
                "choice": "show", "input_id": feedback["input_id"],
            }
        if reconsider == "refined-mockup":
            if lifecycle.get("flow") != 2 or not lifecycle["planned"]:
                raise WorkflowError("Refined mockup revisions require an existing delivery plan")
            lifecycle["refined_mockup"] = None
        if reconsider in ("challenge", "mockup", "plan"):
            if lifecycle["planned"]:
                lifecycle["replan"] = True
            lifecycle["planned"] = False
            if lifecycle.get("flow") == 2:
                lifecycle["refined_mockup"] = None
                if reconsider in ("challenge", "mockup"):
                    lifecycle["plan_research"] = None
                if reconsider == "challenge":
                    lifecycle["participation"] = None
            if reconsider in ("challenge", "mockup"):
                lifecycle["mockup"] = None
            if reconsider == "challenge":
                lifecycle["challenge"] = None
                if "learning_frame" in lifecycle:
                    lifecycle["learning_frame"] = None
            for entry in lifecycle["discussion"]:
                if entry["stage"] == reconsider or (
                    reconsider == "challenge" and entry["stage"] == "mockup"
                ):
                    entry["superseded"] = True
                if entry["answer"] is None:
                    entry.update(answer="Superseded by an authorized project revision.",
                                 input_id=feedback["input_id"], superseded=True)

    if "plan" in payload:
        if not state["slices"]:
            raise WorkflowError("Add delivery phases through planning")
        add_records(state, object_value(payload["plan"], "review plan"))

    selected = text_list(payload.get("recheck_slices", []), "phases to recheck")
    edited = apply_phase_edits(state, payload.get("phase_edits", {}))
    decisions = text_list(payload.get("reopen", []), "reopened decisions")
    for key in decisions:
        selected.extend(lookup(state, "decisions", key)["before"])
        reopen(state, key, reason)
    refresh = text_list(payload.get("refresh_gaps", []), "knowledge gaps to revisit")
    refresh.extend(key for key in payload.get("include_gaps", []) if key in state["gaps"] and key not in refresh)
    for key in refresh:
        gap = lookup(state, "gaps", key)
        included = ((lifecycle or {}).get("participation") or {}).get("include_gaps", [])
        if "impact" in gap and gap_priority(gap) == 3 and key not in included:
            raise WorkflowError("Low-impact, high-effort research needs explicit user selection")
        gap["status"] = "open"
        gap["attempts"].append({"reason": f"Reopened by review. {reason}", "input_id": feedback["input_id"]})
        if gap["decision"] not in decisions:
            selected.extend(lookup(state, "decisions", gap["decision"])["before"])
            reopen(state, gap["decision"], reason)
            decisions.append(gap["decision"])

    affected = invalidate_phases(state, selected + edited)

    if reconsider in ("harden", "final-review") and not affected and not {"hypothesis", "plan"}.intersection(payload):
        lifecycle["final-review"] = None
        if reconsider == "harden":
            lifecycle["harden"] = None
        state["completion"] = None
    else:
        invalidate_reviews(state)
    applied = {key: payload[key] for key in sorted(changes & payload.keys())}
    if reconsider:
        applied["revisit"] = reconsider
    feedback.update(
        status="applied", reason=reason, changes=applied,
        affected_phases=[key for key in state["slices"] if key in affected],
    )


def answer_stage(state, stage, payload):
    lifecycle = state.get("lifecycle")
    discussion = lifecycle["discussion"] if lifecycle else []
    if not discussion or discussion[-1]["answer"] is not None or discussion[-1]["stage"] != stage:
        raise WorkflowError("No discussion question is waiting for this stage")
    discussion[-1]["answer"] = statement(payload.get("text"), "user answer")
    if lifecycle.get("flow") == 2 and stage in ("challenge", "plan-research"):
        record = lifecycle[stage.replace("-", "_")]
        outcomes = record["outcomes"]
        for key, decision in object_value(payload.get("decision_choices", {}), "user decisions").items():
            if key not in outcomes:
                raise WorkflowError("User decision must match a decision discussed in this round")
            outcome = outcomes[key]
            outcome["prior"] = {field: outcome[field] for field in ("choice", "rationale", "source")}
            if isinstance(decision, dict):
                outcome["choice"] = statement(decision.get("choice"), "user decision")
                outcome["rationale"] = statement(decision.get("rationale"), "user decision rationale")
            else:
                outcome["choice"] = statement(decision, "user decision")
                outcome["rationale"] = discussion[-1]["answer"]
            outcome["source"] = "user"
    if payload.get("redo_mockup") is True:
        if stage not in ("mockup", "refined-mockup") or payload.get("authorized") is not True:
            raise WorkflowError("Revising a mockup requires an explicit user-authorized change")
        lifecycle[stage.replace("-", "_")] = None


def user_input(state, payload, now, upcoming):
    kind = choice(
        payload.get("type"), ("stage-answer", "answer", "decision", "feedback", "revise-intent", "revision", "revision-answer",
                              "research-participation", "mockup-preference"),
        "input type",
    )
    if kind == "mockup-preference":
        target = payload.get("target")
        if not upcoming.get("mockup_preference") or upcoming["mockup_preference"] != target:
            raise WorkflowError("No preference is pending for that mockup")
        state["lifecycle"].setdefault("mockup_preferences", {})[target] = {
            "choice": choice(payload.get("choice"), ("show", "skip"), "mockup preference"),
        }
    elif kind == "research-participation":
        lifecycle = state.get("lifecycle")
        if not lifecycle or lifecycle.get("flow") != 2 or not lifecycle.get("learning_frame") or lifecycle.get("participation"):
            raise WorkflowError("No research participation choice is pending")
        included = text_list(payload.get("include_gaps", []), "user-selected gap IDs")
        if set(included) - lifecycle["learning_frame"]["knowledge_gaps"].keys():
            raise WorkflowError("Select only Knowledge Gaps listed in the agenda")
        lifecycle["participation"] = {
            "mode": choice(payload.get("mode"), ("collaborate", "delegate"), "research participation"),
            "include_gaps": included,
        }
    elif kind == "revision":
        key = identifier(payload.get("id"))
        if key in state["feedback"]:
            raise WorkflowError(f"Feedback {key} already exists")
        phase = payload.get("slice")
        if phase is not None:
            lookup(state, "slices", phase)
        artifact = payload.get("artifact")
        if artifact is not None:
            statement(artifact, "review artifact")
        state["feedback"][key] = {
            "kind": "revision", "status": "open", "text": statement(payload.get("text"), "review request"),
            "slice": phase, "artifact": artifact, "authorized": payload.get("authorized") is True,
        }
        if stage := payload.get("responds_to"):
            choice(stage, ("prototype-feedback", "release-feedback", "refined-mockup"), "feedback stage")
            answer_stage(state, stage, payload)
    elif kind == "revision-answer":
        revision = lookup(state, "feedback", payload.get("target"))
        if revision.get("kind") != "revision" or revision["status"] != "waiting":
            raise WorkflowError("No review question is waiting for this answer")
        revision["answers"] = revision.get("answers", [])
        revision["answers"].append({"text": statement(payload.get("text"), "review answer"),
                                    "question": revision["question"]})
        revision["status"] = "open"
        if payload.get("authorized") is True:
            revision["authorized"] = True
    elif kind == "stage-answer":
        answer_stage(state, payload.get("target"), payload)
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
            if "learning_frame" in lifecycle:
                lifecycle["learning_frame"] = None
            if lifecycle.get("flow") == 2:
                lifecycle.update(participation=None, plan_research=None, refined_mockup=None)
        invalidate_reviews(state)
        for key in text_list(payload.get("reopen", []), "reopened decisions"):
            reopen(state, key, payload["text"])

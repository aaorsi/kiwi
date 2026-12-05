"""Stage verification, validation, and uncertainty evidence."""

from .workflow import WorkflowError, choice, object_value, statement, text_list

CHECKED_ACTIONS = frozenset({
    "codebase-review", "intake", "frame-learning", "challenge", "mockup", "plan-research",
    "plan", "refined-mockup", "research", "spike", "prototype", "implement",
    "review", "harden", "final-review",
})
DELIVERY_CHECKS = frozenset({"implement", "review", "harden", "final-review"})


def evidence_key(action):
    return " · ".join(part for part in (action["kind"], action.get("target")) if part)


def record_assurance(state, action, payload):
    kind = action["kind"]
    ongoing = (
        (kind == "implement" and payload.get("status") == "blocked")
        or (kind in DELIVERY_CHECKS - {"implement"} and payload.get("status") == "rework")
        or (kind == "codebase-review" and "question" in payload)
        or (kind == "intake" and state.get("lifecycle") and ("question" in payload or "questions" in payload))
        or (kind in ("research", "spike", "prototype") and "defer" in payload)
    )
    if "vvuq" not in payload:
        if state.get("vvuq_required") and kind in CHECKED_ACTIONS and not ongoing:
            raise WorkflowError(f"{kind} requires a vvuq record before it can advance")
        return

    supplied = object_value(payload["vvuq"], "vvuq")
    verification = text_list(supplied.get("verification"), "verification evidence", empty=False)

    validation = object_value(supplied.get("validation"), "validation")
    status = choice(validation.get("status"), ("planned", "met", "missed"), "validation status")
    if not ongoing and (status == "missed" or (kind in DELIVERY_CHECKS and status != "met")):
        raise WorkflowError(f"{kind} requires a met validation criterion before it can advance")
    validation = {
        "status": status,
        "method": statement(validation.get("method"), "validation method"),
        "criterion": statement(validation.get("criterion"), "validation criterion"),
        "evidence": text_list(validation.get("evidence", []), "validation evidence", empty=status == "planned"),
    }

    uncertainty = object_value(supplied.get("uncertainty"), "uncertainty")
    disposition = choice(uncertainty.get("status"), ("quantified", "deferred", "not-needed"), "uncertainty status")
    uncertainty_record = {
        "status": disposition,
        "basis": statement(uncertainty.get("basis"), "uncertainty basis"),
    }
    if disposition == "quantified":
        uncertainty_record["estimate"] = statement(uncertainty.get("estimate"), "uncertainty estimate")
    if disposition == "deferred":
        uncertainty_record["followup"] = statement(uncertainty.get("followup"), "uncertainty follow-up")

    state.setdefault("vvuq", {})[evidence_key(action)] = {
        "verification": verification, "validation": validation, "uncertainty": uncertainty_record,
    }

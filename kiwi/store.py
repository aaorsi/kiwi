"""Transactional local persistence and action receipts."""

from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

from .assurance import record_assurance
from .documents import (
    DIRECTORY, add_update, capture_checkpoint, capture_input, documentation, handoff_for,
    one_pager, publish, render,
)
from .updates import apply_result, user_input
from .workflow import ACTION_SKILLS, WorkflowError, new_project, next_action, object_value

SCHEMA = """
CREATE TABLE IF NOT EXISTS project (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    state TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS actions (
    id TEXT PRIMARY KEY,
    action TEXT NOT NULL,
    status TEXT NOT NULL,
    result TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS one_pending_action
ON actions (status) WHERE status = 'pending';
"""


class Project:
    def __init__(self, root, clock=None):
        self.database = Path(root) / ".kiwi" / "project.sqlite3"
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    @contextmanager
    def transaction(self, *, create=False):
        if create:
            self.database.parent.mkdir(parents=True, exist_ok=True)
        if not create and not self.database.is_file():
            raise WorkflowError("No project here. Run kiwi start first.")
        database = sqlite3.connect(self.database)
        try:
            if create:
                database.executescript(SCHEMA)
            database.execute("BEGIN IMMEDIATE")
            with database:
                yield database
        finally:
            database.close()

    def start(self, intent, *, mode="new"):
        state = new_project(intent, mode)
        documentation(state)
        with self.transaction(create=True) as database:
            if database.execute("SELECT 1 FROM project").fetchone():
                raise WorkflowError("Project already exists")
            database.execute("INSERT INTO project VALUES (1, ?)", (json.dumps(state),))
        return self.status()

    @staticmethod
    def load(database):
        row = database.execute("SELECT state FROM project").fetchone()
        if row is None:
            raise WorkflowError("No project here. Run kiwi start first.")
        state = json.loads(row[0])
        lifecycle = state.get("lifecycle")
        if lifecycle and not lifecycle["context"]:
            lifecycle.setdefault("learning_frame", None)
        documentation(state)
        return state

    @staticmethod
    def pending(database):
        row = database.execute(
            "SELECT id, action FROM actions WHERE status = 'pending'"
        ).fetchone()
        if row is None:
            return None
        action = json.loads(row[1])
        action["skill"] = ACTION_SKILLS.get(action["kind"], "kiwi")
        return {"id": row[0], **action}

    def sync_documents(self, database, state, upcoming):
        rows = database.execute(
            "SELECT action, result FROM actions WHERE status = 'recorded' ORDER BY rowid"
        )
        receipts = [{**json.loads(action), "result": json.loads(result)} for action, result in rows]
        files = render(state, upcoming, receipts)
        publish(self.database.parent / "context", files)
        return files

    def status(self):
        with self.transaction() as database:
            state = self.load(database)
            upcoming = self.pending(database) or next_action(state, self.clock())
            self.sync_documents(database, state, upcoming)
            return state

    def next(self):
        with self.transaction() as database:
            state = self.load(database)
            upcoming = self.pending(database)
            if upcoming is None:
                proposed = next_action(state, self.clock())
                upcoming = proposed
                if proposed["kind"] not in ("wait", "complete"):
                    action_id = uuid4().hex
                    database.execute(
                        "INSERT INTO actions VALUES (?, ?, 'pending', NULL)",
                        (action_id, json.dumps(proposed)),
                    )
                    upcoming = {"id": action_id, **proposed}
            files = self.sync_documents(database, state, upcoming)
            paths = {"resume": f"{DIRECTORY}/resume.md"}
            if (handoff := handoff_for(upcoming)) in files:
                paths["handoff"] = f"{DIRECTORY}/{handoff}"
            return {**upcoming, "context": paths}

    @staticmethod
    def receipt(state, trigger, **metadata):
        reply = {"recorded": True, **metadata}
        for item in reversed(documentation(state)["updates"]):
            if item["trigger"] == trigger:
                reply["one_pager"] = f"{DIRECTORY}/{item['file']}"
                reply["one_pager_text"] = one_pager(item)
                reply["handoff"] = f"{DIRECTORY}/{item['handoff']}"
                break
        return reply

    def record(self, action_id, payload):
        payload = object_value(payload, "result")
        with self.transaction() as database:
            state = self.load(database)
            reply = self.record_result(database, state, action_id, payload, self.clock())
        self.status()
        return reply

    def record_result(self, database, state, action_id, payload, now):
        if action_id == "checkpoint":
            capture_checkpoint(state, self.pending(database), payload, now)
            self.save(database, state)
            return {"recorded": True, "resume": f"{DIRECTORY}/resume.md"}
        if action_id == "input":
            return self.record_input(database, state, payload, now)
        result = json.dumps(payload, sort_keys=True)
        row = database.execute(
            "SELECT action, status, result FROM actions WHERE id = ?", (action_id,)
        ).fetchone()
        if row is None:
            raise WorkflowError("Unknown action ID")
        if row[1] == "recorded":
            if row[2] != result:
                raise WorkflowError("Action already recorded with a different result")
            return self.receipt(state, action_id, duplicate=True)
        if row[1] != "pending":
            raise WorkflowError("Action was superseded. Run kiwi next to resume.")
        action = json.loads(row[0])
        apply_result(state, action, payload, now)
        if action["kind"] == "codebase-review" and state.get("codebase"):
            self.validate_codebase_evidence(state)
        record_assurance(state, action, payload)
        add_update(state, action, payload, next_action(state, now), now, action_id)
        self.save(database, state)
        database.execute(
            "UPDATE actions SET status = 'recorded', result = ? WHERE id = ?",
            (result, action_id),
        )
        return self.receipt(state, action_id)

    def validate_codebase_evidence(self, state):
        root = self.database.parent.parent.resolve()
        inputs = {entry["id"] for entry in documentation(state)["inputs"]}
        for item in state["codebase"]["evidence"]:
            if "input_id" in item:
                if item["input_id"] not in inputs:
                    raise WorkflowError(f"Unknown supplied documentation input: {item['input_id']}")
                continue
            path = Path(item["path"])
            target = (root / path).resolve()
            if path.is_absolute() or not target.is_relative_to(root) or not target.is_file():
                raise WorkflowError(f"Codebase evidence must point to a file in this project: {path}")

    def record_input(self, database, state, payload, now):
        entries = documentation(state)["inputs"]
        message_id = payload.get("message_id")
        fingerprint = sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
        if message_id:
            for item in entries:
                if item.get("message_id") == message_id:
                    if item["receipt"] != fingerprint:
                        raise WorkflowError("Message ID already recorded with different input")
                    return self.receipt(state, item["id"], input_id=item["id"], duplicate=True)
        upcoming = self.pending(database) or next_action(state, now)
        if payload.get("type") != "note":
            user_input(state, payload, now, upcoming)
            database.execute("UPDATE actions SET status = 'superseded' WHERE status = 'pending'")
        entry = capture_input(state, payload, upcoming, now)
        if message_id:
            entry["receipt"] = fingerprint
        if payload.get("type") == "stage-answer":
            kind = payload["target"]
            field = kind.replace("-", "_") if kind == "refined-mockup" else kind
            if kind in ("challenge", "mockup", "refined-mockup") and state["lifecycle"].get(field):
                action = {"kind": kind, "target": None}
                add_update(state, action, {}, next_action(state, now), now, entry["id"])
        self.save(database, state)
        return self.receipt(state, entry["id"], input_id=entry["id"])

    @staticmethod
    def save(database, state):
        database.execute("UPDATE project SET state = ? WHERE id = 1", (json.dumps(state),))

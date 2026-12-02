"""Transactional local persistence and action receipts."""

from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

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

    def start(self, intent):
        state = new_project(intent)
        with self.transaction(create=True) as database:
            if database.execute("SELECT 1 FROM project").fetchone():
                raise WorkflowError("Project already exists")
            database.execute("INSERT INTO project VALUES (1, ?)", (json.dumps(state),))
        return state

    @staticmethod
    def load(database):
        row = database.execute("SELECT state FROM project").fetchone()
        if row is None:
            raise WorkflowError("No project here. Run kiwi start first.")
        return json.loads(row[0])

    def status(self):
        with self.transaction() as database:
            return self.load(database)

    def next(self):
        with self.transaction() as database:
            state = self.load(database)
            pending = database.execute(
                "SELECT id, action FROM actions WHERE status = 'pending'"
            ).fetchone()
            if pending:
                action = json.loads(pending[1])
                action["skill"] = ACTION_SKILLS.get(action["kind"], "kiwi")
                return {"id": pending[0], **action}
            proposed = next_action(state, self.clock())
            if proposed["kind"] in ("wait", "complete"):
                return proposed
            action_id = uuid4().hex
            database.execute(
                "INSERT INTO actions VALUES (?, ?, 'pending', NULL)",
                (action_id, json.dumps(proposed)),
            )
            return {"id": action_id, **proposed}

    def record(self, action_id, payload):
        payload = object_value(payload, "result")
        result = json.dumps(payload, sort_keys=True)
        with self.transaction() as database:
            state = self.load(database)
            if action_id == "input":
                user_input(state, payload, self.clock())
                self.save(database, state)
                database.execute("UPDATE actions SET status = 'superseded' WHERE status = 'pending'")
                return {"recorded": True}
            row = database.execute(
                "SELECT action, status, result FROM actions WHERE id = ?", (action_id,)
            ).fetchone()
            if row is None:
                raise WorkflowError("Unknown action ID")
            if row[1] == "recorded":
                if row[2] != result:
                    raise WorkflowError("Action already recorded with a different result")
                return {"recorded": True, "duplicate": True}
            if row[1] != "pending":
                raise WorkflowError("Action was superseded. Run kiwi next to resume.")
            apply_result(state, json.loads(row[0]), payload, self.clock())
            self.save(database, state)
            database.execute(
                "UPDATE actions SET status = 'recorded', result = ? WHERE id = ?",
                (result, action_id),
            )
            return {"recorded": True}

    @staticmethod
    def save(database, state):
        database.execute("UPDATE project SET state = ? WHERE id = 1", (json.dumps(state),))

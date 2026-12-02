"""Command line entry point for Codex and other local agents."""

import argparse
import json
from pathlib import Path
import sqlite3
import sys

from .store import Project
from .workflow import WorkflowError


def summary(state):
    hypothesis = state["hypotheses"][-1] if state["hypotheses"] else None
    lines = [
        "# Kiwi project",
        f"Original intent: {state['intent']}",
    ]
    if "mode" in state:
        lines.append(f"Project mode: {state['mode']}")
    if codebase := state.get("codebase"):
        lines.append(f"Codebase: {codebase['summary']}")
    if hypothesis:
        lines.append(f"Core hypothesis ({hypothesis['source']}): {hypothesis['text']}")
    lifecycle = state.get("lifecycle")
    if lifecycle:
        if mockup := lifecycle["mockup"]:
            lines.append(f"Mockup: {mockup['artifact']}")
        for kind in ("review", "harden", "final-review"):
            if lifecycle[kind]:
                lines.append(f"{kind}: {lifecycle[kind]['summary']}")
        if lifecycle["discussion"] and lifecycle["discussion"][-1]["answer"] is None:
            lines.append(f"Waiting: {lifecycle['discussion'][-1]['question']}")
    if state["cycles"]:
        cycle = state["cycles"][-1]
        if cycle["closed_at"]:
            lines.append(f"Last cycle: {cycle['summary']}")
        else:
            lines.append(f"Current cycle ends {cycle['ends_at']}, gaps: {', '.join(cycle['gaps'])}")
    for key, item in state["slices"].items():
        lines.append(f"- Slice {key} [{item['status']}]: {item['outcome']}")
    for key, item in state["decisions"].items():
        if item["outcomes"]:
            lines.append(f"- Decision {key}: {item['outcomes'][-1]['choice']}")
        else:
            lines.append(f"- Decision {key} [{item['owner']}]: {item['question']} ({item['deadline']})")
    for key, item in state["gaps"].items():
        if item["status"] in ("open", "waiting"):
            lines.append(f"- Gap {key} [{item['status']}]: {item['question']}")
    for key, item in state["feedback"].items():
        suffix = f" → {item['slice']}" if item["slice"] else ""
        lines.append(f"- Feedback {key} [{item['status']}]{suffix}")
    if state["completion"]:
        lines.append(f"Delivered: {state['completion']}")
    return "\n".join(lines)


def read_file(filename):
    content = sys.stdin.buffer.read() if filename == "-" else Path(filename).read_bytes()
    return content.decode("utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="kiwi", description=__doc__)
    parser.add_argument("--project", type=Path, default=Path.cwd(), help="project root")
    commands = parser.add_subparsers(dest="command", required=True)
    start = commands.add_parser("start", help="start from the user's original intent")
    start.add_argument("--intent-file", required=True, help="UTF-8 text file, or - for stdin")
    start.add_argument("--mode", choices=("new", "existing"), default="new",
                       help="use existing to review a codebase before design")
    status = commands.add_parser("status", help="display the current project state")
    status.add_argument("--json", action="store_true", help="include full evidence and history")
    commands.add_parser("next", help="get or resume the next workflow action")
    record = commands.add_parser("record", help="submit an action result or new user input")
    record.add_argument("action", help="ID from next, input for a user message, or checkpoint for unfinished work")
    record.add_argument("--file", required=True, help="JSON file, or - for stdin")
    args = parser.parse_args(argv)
    project = Project(args.project)
    try:
        if args.command == "start":
            result = project.start(read_file(args.intent_file), mode=args.mode)
        elif args.command == "status":
            result = project.status()
            if not args.json:
                print(summary(result))
                return 0
        elif args.command == "next":
            result = project.next()
        else:
            result = project.record(args.action, json.loads(read_file(args.file)))
        print(json.dumps(result, indent=2, ensure_ascii=False))
    except (WorkflowError, OSError, UnicodeError, json.JSONDecodeError, sqlite3.Error) as error:
        print(f"kiwi: {error}", file=sys.stderr)
        return 2
    return 0

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from raven.store import Project
from raven.workflow import WorkflowError


def slice_plan(outcome, check, depends_on=()):
    return {"outcome": outcome, "checks": [check], "depends_on": list(depends_on)}


class ProjectTest(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = scratch.name
        self.now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.project = Project(self.root, lambda: self.now)
        self.project.start("I need to know what to reorder on Monday.\n")

    def action(self, kind, target=None):
        action = self.project.next()
        self.assertEqual((action["kind"], action["target"]), (kind, target))
        return action

    def submit(self, kind, payload, target=None):
        action = self.action(kind, target)
        return self.project.record(action["id"], payload)

    def intake(self, **extras):
        self.submit("intake", {
            "hypothesis": "A planner can use a forecast when deciding what to reorder.",
            "slices": {"demo": slice_plan("See a projection", "Chart renders")},
            **extras,
        })

    def verify_demo(self, artifact="demo.html"):
        self.submit("implement", {
            "status": "verified", "artifact": artifact,
            "verification": {"Chart renders": "Opened a sample projection."},
        }, "demo")

    def test_prototype_research_delivery_then_feedback(self):
        self.intake(
            slices={
                "demo": slice_plan("See a projection", "Chart renders"),
                "release": slice_plan("See model error", "Error displays", ("demo",)),
            },
            decisions={
                "display": {"question": "Which display helps?", "owner": "agent",
                            "before": ["demo"], "deadline": "Before implementing the demo"},
                "model": {"question": "Which model to use?", "owner": "agent",
                          "before": ["release"], "deadline": "Before building the pipeline"},
            },
            gaps={
                "quick-mock": {"decision": "display", "question": "Can we show a week?",
                               "method": "prototype"},
                "backtest": {"decision": "model", "question": "What is the backtest error?",
                             "method": "research"},
            },
            cycle={"gaps": ["quick-mock"], "minutes": 30},
        )
        self.submit("prototype", {
            "finding": "A week fits on screen.", "artifact": "mock.html", "evidence": ["Preview"],
        }, "quick-mock")
        self.submit("close-cycle", {"summary": "One week fits."})
        self.submit("decide", {
            "choice": "One week", "rationale": "The mock fits.", "evidence": ["quick-mock"],
            "revisit_if": "The user needs a longer horizon.",
        }, "display")
        self.verify_demo()
        self.project.record("input", {
            "type": "feedback", "id": "model-error", "slice": "demo",
            "artifact": "demo.html", "text": "Where can I see how accurate it is?",
        })
        self.submit("triage", {
            "status": "planned", "slice": "release", "reason": "Already planned in release.",
        }, "model-error")
        self.submit("open-cycle", {"minutes": 30})
        self.submit("research", {
            "finding": "Use the simpler model.", "evidence": ["backtest.json"],
            "criteria": ["MAE"], "options": {"Baseline": "Lower MAE", "ARIMA": "Higher MAE"},
        }, "backtest")
        self.submit("close-cycle", {"summary": "Baseline won on MAE."})
        self.submit("decide", {
            "choice": "Baseline", "rationale": "Lower MAE", "evidence": ["backtest"],
            "revisit_if": "Out-of-sample error increases.",
        }, "model")
        self.submit("implement", {
            "status": "verified", "artifact": "release.html",
            "verification": {"Error displays": "Opened release with sample data."},
        }, "release")
        self.submit("plan", {"finish": "Demo and release verified."})
        self.action("complete")
        state = self.project.status()
        self.assertEqual(state["intent"], "I need to know what to reorder on Monday.\n")
        self.assertEqual(state["feedback"]["model-error"]["slice"], "release")
        self.assertEqual(state["gaps"]["backtest"]["attempts"][0]["options"]["ARIMA"], "Higher MAE")

    def test_waiting_only_blocks_dependent_work(self):
        self.intake(
            slices={
                "demo": slice_plan("See a projection", "Chart renders"),
                "data": slice_plan("Import a CSV", "CSV opens"),
            },
            decisions={
                "horizon": {"question": "Which horizon?", "owner": "user", "before": ["demo"],
                            "deadline": "Before building the display"},
            },
            gaps={
                "schedule": {"decision": "horizon", "question": "When do you reorder?",
                             "method": "ask"},
            },
        )
        self.submit("open-cycle", {"minutes": 60})
        self.submit("ask", {"question": "When do you reorder?"}, "schedule")
        self.submit("implement", {
            "status": "verified", "artifact": "csv.py", "verification": {"CSV opens": "Test passes"},
        }, "data")
        self.action("wait")
        self.project = Project(self.root, lambda: self.now)
        self.project.record("input", {"type": "answer", "target": "schedule", "text": "Every Monday."})
        self.submit("close-cycle", {"summary": "Reorders weekly."})
        self.submit("decide", {"question": "Choose one week or a longer horizon."}, "horizon")
        self.action("wait")
        self.project.record("input", {
            "type": "decision", "target": "horizon", "choice": "One week", "rationale": "Weekly reorder",
            "revisit_if": "Reorder cadence changes",
        })
        self.verify_demo()
        self.assertEqual(self.project.status()["decisions"]["horizon"]["outcomes"][0]["source"], "user")

    def test_receipts_are_atomic_and_restart_safe(self):
        action = self.action("intake")
        self.assertEqual(Project(self.root).next()["id"], action["id"])
        with self.assertRaises(WorkflowError):
            self.project.record(action["id"], {
                "hypothesis": "Uncommitted", "slices": {"demo": slice_plan("Demo", "Works", ("x",))},
            })
        self.assertEqual(self.project.status()["hypotheses"], [])
        payload = {"hypothesis": "Show a forecast", "slices": {"demo": slice_plan("Demo", "Works")}}
        with ThreadPoolExecutor(max_workers=2) as executor:
            receipts = list(executor.map(lambda _: self.project.record(action["id"], payload), range(2)))
        self.assertEqual(sum(item.get("duplicate", False) for item in receipts), 1)
        with self.assertRaises(WorkflowError):
            self.project.record(action["id"], {"hypothesis": "Different"})
        self.assertEqual(len(self.project.status()["hypotheses"]), 1)

    def test_prototype_can_defer_judgment_and_request_feedback(self):
        self.intake(
            decisions={
                "display": {"question": "Which display?", "owner": "agent", "before": ["demo"],
                            "deadline": "Before implementation"},
            },
            gaps={
                "reaction": {"decision": "display", "question": "Does the user spot the cue?",
                             "method": "prototype"},
            },
        )
        self.submit("open-cycle", {"minutes": 30})
        self.submit("prototype", {
            "defer": "A person still needs to try the mock.",
            "artifact": "mock.html",
            "evidence": ["The status has an explicit label."],
            "gaps": {
                "try-mock": {"decision": "display", "question": "Which row caught your eye?",
                             "method": "ask"},
            },
        }, "reaction")
        self.submit("close-cycle", {"summary": "Mock available for the user to try."})
        self.submit("open-cycle", {"minutes": 30})
        self.submit("ask", {"question": "Which row caught your eye?"}, "try-mock")
        self.action("wait")
        state = self.project.status()
        self.assertEqual(state["gaps"]["reaction"]["status"], "deferred")
        self.assertEqual(state["gaps"]["reaction"]["attempts"][0]["artifact"], "mock.html")

    def test_timebox_closes_and_retains_pending_question(self):
        self.intake(
            decisions={
                "display": {"question": "Which display?", "owner": "agent", "before": ["demo"],
                            "deadline": "Before implementation"},
            },
            gaps={
                "reader": {"decision": "display", "question": "Who looks at it?", "method": "ask"},
            },
            cycle={"gaps": ["reader"], "minutes": 1},
        )
        pending = self.action("ask", "reader")
        self.now += timedelta(minutes=2)
        self.assertEqual(self.action("ask", "reader")["id"], pending["id"])
        self.project.record(pending["id"], {"question": "Who looks at it?"})
        self.submit("close-cycle", {"summary": "Waiting for the reader's identity."})
        self.action("wait")
        self.assertEqual(self.project.status()["gaps"]["reader"]["status"], "waiting")

    def test_feedback_reopens_completed_slice(self):
        self.intake()
        self.verify_demo()
        self.submit("plan", {"finish": "First demo complete."})
        self.project.record("input", {
            "type": "feedback", "id": "rendering", "slice": "demo",
            "artifact": "demo.html", "text": "The chart is blank.",
        })
        self.submit("triage", {
            "status": "correction", "reason": "Rendering was an agreed check.",
        }, "rendering")
        self.verify_demo("fixed.html")
        self.assertEqual(len(self.project.status()["slices"]["demo"]["deliveries"]), 2)

    def test_unapproved_scope_preserves_completed_plan(self):
        self.intake()
        self.verify_demo()
        self.submit("plan", {"finish": "Demo complete."})
        self.project.record("input", {
            "type": "feedback", "id": "new-feature", "slice": "demo",
            "artifact": "demo.html", "text": "Could a later version support alerts?",
        })
        action = self.action("triage", "new-feature")
        with self.assertRaises(WorkflowError):
            self.project.record(action["id"], {
                "status": "scope-change", "reason": "New behavior",
                "plan": {"slices": {"alert": slice_plan("Alert", "Alert displays")}},
            })
        self.project.record(action["id"], {"status": "scope-change", "reason": "New behavior"})
        self.action("complete")
        self.assertNotIn("alert", self.project.status()["slices"])

    def test_cli_start_and_status(self):
        def invoke(*args, input=None):
            return subprocess.run(
                [sys.executable, "-m", "raven", "--project", self.root, *args],
                cwd=Path(__file__).resolve().parents[1],
                input=input, capture_output=True, text=True, check=True,
            ).stdout

        with TemporaryDirectory(dir=self.root) as subproject:
            self.root = subproject
            invoke("start", "--intent-file", "-", input="A literal `idea`.\n")
            action = json.loads(invoke("next"))
            self.assertEqual(action["skill"], "raven-clarify")
            self.assertIn("A literal `idea`.", invoke("status"))


if __name__ == "__main__":
    unittest.main()

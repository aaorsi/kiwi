from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from kiwi.store import Project
from kiwi.workflow import WorkflowError


def slice_plan(outcome, check, depends_on=()):
    return {
        "outcome": outcome, "checks": [check], "depends_on": list(depends_on),
        "prototype": f"Run the phase artifact and confirm: {check}",
    }


class ProjectTest(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = scratch.name
        self.now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.project = Project(self.root, lambda: self.now)
        self.project.start("I need to know what to reorder on Monday.\n")

        with self.project.transaction() as database:
            state = self.project.load(database)
            state["lifecycle"].pop("flow")
            state.pop("vvuq_required")
            self.project.save(database, state)

    def action(self, kind, target=None):
        action = self.project.next()
        self.assertEqual((action["kind"], action["target"]), (kind, target))
        return action

    def submit(self, kind, payload, target=None):
        action = self.action(kind, target)
        return self.project.record(action["id"], payload)

    def ask_context(self):
        questions = ["What happens before a reorder?", "What would make the result actionable?"]
        self.submit("intake", {"questions": questions})
        self.assertEqual(self.action("wait")["questions"], questions)
        self.project.record("input", {
            "type": "stage-answer", "target": "intake",
            "text": "I count stock first. I need to know what to order.",
        })

    def frame_learning(self):
        return self.submit("frame-learning", {
            "key_decisions": {
                "display": {"question": "What should the view show?", "needed_by": "mockup",
                            "why": "It changes the experience."},
            },
            "knowledge_gaps": {
                "view-precedent": {"question": "Which established views support this decision?",
                                   "decision": "display", "method": "research"},
            },
        })

    def capture_context(self, hypothesis):
        self.ask_context()
        self.submit("intake", {"hypothesis": hypothesis})
        self.frame_learning()

    def prepare_design(self):
        self.capture_context("A planner can use a forecast when deciding what to reorder.")
        self.submit("challenge", {
            "direction": "proceed",
            "comparison": "A forecast-only view fits the initial goal.",
            "recommendation": "Keep the proposed direction.",
            "evidence": ["Reviewed two comparable tools."],
            "gap_findings": {"view-precedent": "The source comparison was recorded."},
        })
        self.submit("mockup", {"artifact": "mock.html", "journey": "From a sample input to reorder guidance."})

    def intake(self, **extras):
        self.prepare_design()
        self.submit("plan", {
            "slices": {"demo": slice_plan("See a projection", "Chart renders")},
            **extras,
        })

    def finish(self, summary):
        self.submit("review", {
            "status": "pass", "summary": "Main flow matches the mockup.", "evidence": ["Walkthrough"],
        })
        self.submit("harden", {
            "status": "pass", "summary": "Empty data fallback checked.",
            "evidence": ["Empty input check"], "cases": ["Empty input displays guidance."],
        })
        self.submit("final-review", {
            "status": "pass", "summary": summary, "evidence": ["End-to-end regression checks"],
        })

    def verify_demo(self, artifact="demo.html"):
        self.submit("implement", {
            "status": "verified", "artifact": artifact, "prototype_evidence": "Open the demo.",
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
                               "method": "spike"},
                "backtest": {"decision": "model", "question": "What is the backtest error?",
                             "method": "research"},
            },
            cycle={"gaps": ["quick-mock"], "minutes": 30},
        )
        self.submit("spike", {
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
            "status": "verified", "artifact": "release.html", "prototype_evidence": "Open the release.",
            "verification": {"Error displays": "Opened release with sample data."},
        }, "release")
        self.finish("Demo and release verified.")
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
            "status": "verified", "artifact": "csv.py", "prototype_evidence": "Run csv.py.", "verification": {"CSV opens": "Test passes"},
        }, "data")
        self.action("wait")
        self.project = Project(self.root, lambda: self.now)
        self.project.record("input", {"type": "answer", "target": "schedule", "text": "Every Monday."})
        self.submit("close-cycle", {"summary": "Reorders weekly."})
        self.submit("decide", {"question": "Choose one week or a longer horizon."}, "horizon")
        self.action("wait")
        self.project.record("input", {
            "type": "decision", "target": "horizon", "choice": "One week", "rationale": "Weekly reorder",
            "message": "Use one week because I reorder on Mondays.",
            "revisit_if": "Reorder cadence changes",
        })
        self.verify_demo()
        self.assertEqual(self.project.status()["decisions"]["horizon"]["outcomes"][0]["source"], "user")

    def test_receipts_are_atomic_and_restart_safe(self):
        self.ask_context()
        action = self.action("intake")
        self.assertEqual(Project(self.root).next()["id"], action["id"])
        with self.assertRaises(WorkflowError):
            self.project.record(action["id"], {
                "hypothesis": "Uncommitted", "slices": {"demo": slice_plan("Demo", "Works", ("x",))},
            })
        self.assertEqual(self.project.status()["hypotheses"], [])
        payload = {"hypothesis": "Show a forecast"}
        with ThreadPoolExecutor(max_workers=2) as executor:
            receipts = list(executor.map(lambda _: self.project.record(action["id"], payload), range(2)))
        self.assertEqual(sum(item.get("duplicate", False) for item in receipts), 1)
        with self.assertRaises(WorkflowError):
            self.project.record(action["id"], {"hypothesis": "Different"})
        self.assertEqual(len(self.project.status()["hypotheses"]), 1)

    def test_spike_can_defer_judgment_and_request_feedback(self):
        self.intake(
            decisions={
                "display": {"question": "Which display?", "owner": "agent", "before": ["demo"],
                            "deadline": "Before implementation"},
            },
            gaps={
                "reaction": {"decision": "display", "question": "Does the user spot the cue?",
                             "method": "spike"},
            },
        )
        self.submit("open-cycle", {"minutes": 30})
        self.submit("spike", {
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
        self.finish("First demo complete.")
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
        self.finish("Demo complete.")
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

    def test_challenge_waits_for_a_material_design_pivot_before_mockup(self):
        self.submit("intake", {"questions": ["What happens just before Monday's reorder?",
                                             "What information helps you choose?"]})
        self.assertEqual(self.action("wait")["blocked_by"], ["intake"])
        self.project.record("input", {"type": "stage-answer", "target": "intake", "text": "I count stock."})
        self.submit("intake", {"hypothesis": "A planner needs reorder guidance after counting stock."})
        self.frame_learning()
        self.submit("challenge", {
            "direction": "ask",
            "comparison": "Comparable tools give a short action list.",
            "recommendation": "Consider an action list instead of a forecast chart.",
            "evidence": ["Comparable design evidence"],
            "gap_findings": {"view-precedent": "The source comparison was recorded."},
            "question": "Which would help more after counting, a chart or an action list?",
        })
        self.assertEqual(self.action("wait")["blocked_by"], ["challenge"])
        self.project.record("input", {"type": "stage-answer", "target": "challenge", "text": "Use an action list."})
        self.submit("mockup", {
            "artifact": "first.html", "journey": "Count stock, then see a list.",
            "question": "Does it help to see item quantities here?",
        })
        self.assertEqual(self.action("wait")["blocked_by"], ["mockup"])
        self.project.record("input", {
            "type": "stage-answer", "target": "mockup", "text": "Show quantities first.", "redo_mockup": True, "authorized": True,
        })
        self.submit("mockup", {"artifact": "second.html", "journey": "See quantities, then act."})
        self.action("plan")
        state = self.project.status()
        self.assertEqual(state["slices"], {})
        self.assertEqual(state["lifecycle"]["mockup"]["artifact"], "second.html")
        self.assertEqual(len(state["lifecycle"]["mockups"]), 2)

    def test_optional_mockup_feedback_can_restart_the_mockup_before_planning(self):
        self.prepare_design()
        superseded_plan = self.action("plan")
        self.project.record("input", {
            "type": "feedback", "id": "journey", "artifact": "mock.html",
            "text": "I need to see the quantity before the recommendation.",
        })
        with self.assertRaisesRegex(WorkflowError, "superseded"):
            self.project.record(superseded_plan["id"], {})
        self.submit("triage", {"status": "correction", "reason": "The journey omitted a required step."},
                    "journey")
        self.action("mockup")

    def test_revised_intent_before_planning_reopens_the_design_challenge(self):
        self.prepare_design()
        self.project.record("input", {
            "type": "revise-intent", "text": "The warehouse manager, rather than a planner, needs alerts.",
        })
        self.action("frame-learning")
        self.assertEqual(len(self.project.status()["lifecycle"]["challenges"]), 1)

    def test_requires_a_phase_prototype_and_runs_reviews_in_order(self):
        self.prepare_design()
        plan = self.action("plan")
        with self.assertRaisesRegex(WorkflowError, "phase demonstration"):
            self.project.record(plan["id"], {
                "slices": {"demo": {"outcome": "Show a chart", "checks": ["Chart renders"]}},
            })
        self.project.record(plan["id"], {"slices": {"demo": slice_plan("Show a chart", "Chart renders")}})
        delivery = self.action("implement", "demo")
        with self.assertRaisesRegex(WorkflowError, "planned prototype"):
            self.project.record(delivery["id"], {
                "status": "verified", "artifact": "demo.html", "verification": {"Chart renders": "Opened"},
            })
        self.verify_demo()
        self.finish("Ready")
        self.action("complete")
        history = self.project.status()["lifecycle"]["reviews"]
        self.assertEqual([entry["stage"] for entry in history], ["review", "harden", "final-review"])

    def test_review_rework_runs_through_verification_and_hardening_again(self):
        self.intake()
        self.verify_demo()
        self.submit("review", {
            "status": "rework", "summary": "Chart fails on the main sample.",
            "evidence": ["Main flow playback"], "reopen_slices": ["demo"],
        })
        self.verify_demo("fixed.html")
        self.finish("Ready")
        self.action("complete")
        self.assertEqual(len(self.project.status()["lifecycle"]["reviews"]), 4)

    def test_legacy_state_resumes_existing_actions(self):
        with self.project.transaction() as database:
            state = self.project.load(database)
            state.pop("lifecycle")
            self.project.save(database, state)
        self.submit("intake", {
            "hypothesis": "Show a chart.",
            "slices": {"demo": {"outcome": "Show a chart.", "checks": ["Chart renders"]}},
            "decisions": {
                "chart": {"question": "Is a chart viable?", "owner": "agent", "before": ["demo"],
                          "deadline": "Before implementation"},
            },
            "gaps": {"try-chart": {"decision": "chart", "question": "Does it render?", "method": "prototype"}},
        })
        self.submit("open-cycle", {"minutes": 30})
        pending = self.action("prototype", "try-chart")
        with self.project.transaction() as database:
            stored = {key: value for key, value in pending.items() if key != "id"}
            stored["skill"] = "kiwi-prototype"
            database.execute("UPDATE actions SET action = ? WHERE id = ?",
                             (json.dumps(stored), pending["id"]))
        self.assertEqual(self.project.next()["skill"], "kiwi-implement")
        self.project.record(pending["id"], {
            "artifact": "old-prototype.html", "finding": "Chart rendered", "evidence": ["Opened HTML"],
        })
        self.submit("close-cycle", {"summary": "Chart rendered."})
        self.submit("decide", {
            "choice": "Chart", "rationale": "It rendered", "revisit_if": "Data shape changes.",
        }, "chart")
        self.submit("implement", {
            "status": "verified", "artifact": "demo.html", "verification": {"Chart renders": "Opened"},
        }, "demo")
        self.submit("plan", {"finish": "Legacy run complete."})
        self.action("complete")

    def test_verbatim_input_and_mid_phase_resume_survive_restarts(self):
        self.intake()
        action = self.action("implement", "demo")
        context = Path(self.root) / ".kiwi" / "context"
        raw = "  Keep the heading.\r\n~~~~\r\nMake the chart readable  \r\n"
        payload = {"type": "note", "message": raw, "message_id": "pantry-note"}
        receipt = self.project.record("input", payload)
        self.assertTrue(self.project.record("input", payload)["duplicate"])
        self.assertEqual(self.project.status()["documentation"]["inputs"][-1]["message"], raw)
        self.assertIn(("~~~~~text\n" + raw + "~~~~~").encode(), (context / "inputs.md").read_bytes())
        self.project.record("checkpoint", {
            "action": action["id"], "summary": "Chart renders on sample data.", "next": "Run the phone layout check.",
            "artifact": "chart.html", "verified": "Sample chart opened.",
        })
        (context / "resume.md").unlink()
        (context / "implementation/demo.md").unlink()
        restarted = Project(self.root, lambda: self.now)
        self.assertEqual(restarted.next()["id"], action["id"])
        self.assertIn("Run the phone layout check.", (context / "resume.md").read_text())
        self.assertIn("chart.html", (context / "implementation/demo.md").read_text())
        self.assertIn(receipt["input_id"], (context / "implementation/demo.md").read_text())

    def test_stage_closure_publishes_distinct_handoffs_and_updates(self):
        self.intake()
        context = Path(self.root) / ".kiwi" / "context"
        mockup_update = context / "updates/002-mockup.md"
        before = mockup_update.read_bytes()
        self.assertIn(b"From a sample input", before)
        self.assertIn(b"Planned 1", (context / "status.md").read_bytes())
        self.verify_demo()
        self.finish("Ready to use")
        self.action("complete")
        self.assertEqual(mockup_update.read_bytes(), before)
        self.assertIn("Ready to use", (context / "status.md").read_text())
        self.assertIn("End-to-end regression checks", (context / "07-final-review.md").read_text())
        self.assertEqual(len(list((context / "updates").glob("*.md"))), 7)

    def test_completed_phase_returns_full_one_pager_for_chat(self):
        self.intake(slices={
            "demo": slice_plan("See a projection", "Chart renders"),
            "export": slice_plan("Export a forecast", "CSV downloads", ("demo",)),
        })
        result = {
            "status": "verified", "artifact": "demo.html", "prototype_evidence": "Open sample chart.",
            "verification": {"Chart renders": "Chart renders with fixture data."},
        }
        action = self.action("implement", "demo")
        receipt = self.project.record(action["id"], result)
        saved = (Path(self.root) / receipt["one_pager"]).read_text()
        self.assertEqual(receipt["one_pager_text"], saved.split("\n\n[Stage handoff]", 1)[0] + "\n")
        self.assertIn("## Main decisions", receipt["one_pager_text"])
        self.assertIn("Export a forecast", receipt["one_pager_text"])
        self.assertEqual(self.project.record(action["id"], result)["one_pager_text"], receipt["one_pager_text"])
        export = self.submit("implement", {
            "status": "verified", "artifact": "forecast.csv", "prototype_evidence": "Open the fixture export.",
            "verification": {"CSV downloads": "Downloaded fixture CSV."},
        }, "export")
        self.assertIn("Project update · Implementation · export", export["one_pager_text"])
        self.assertNotEqual(receipt["one_pager"], export["one_pager"])

    def test_documentation_write_failure_blocks_promotion_and_is_repairable(self):
        self.capture_context("Check stock.")
        self.submit("challenge", {
            "direction": "proceed", "comparison": "Existing examples use a short list.",
            "recommendation": "Show a list.", "evidence": ["Comparable designs"],
            "gap_findings": {"view-precedent": "The source comparison was recorded."},
        })
        pending = self.action("mockup")
        handoff = Path(self.root) / ".kiwi/context/02-mockup.md"
        handoff.unlink()
        handoff.mkdir()
        result = {"artifact": "mock.html", "journey": "Read the stock list."}
        with self.assertRaises(OSError):
            self.project.record(pending["id"], result)
        with self.assertRaises(OSError):
            self.project.next()
        handoff.rmdir()
        receipt = self.project.record(pending["id"], result)
        self.assertTrue(receipt["duplicate"])
        self.assertTrue((Path(self.root) / receipt["one_pager"]).is_file())
        self.action("plan")

    def test_pending_mockup_question_delays_promotion_until_user_answer(self):
        self.capture_context("Check stock.")
        self.submit("challenge", {
            "direction": "proceed", "comparison": "Similar tools show actions.", "recommendation": "Use a list.",
            "gap_findings": {"view-precedent": "The source comparison was recorded."},
            "evidence": ["Comparable example"],
        })
        recorded = self.submit("mockup", {
            "artifact": "mock.html", "journey": "Check sample stock.", "question": "Is this a helpful list?",
        })
        self.assertNotIn("one_pager", recorded)
        self.action("wait")
        with self.assertRaisesRegex(WorkflowError, "explicit user-authorized change"):
            self.project.record("input", {
                "type": "stage-answer", "target": "mockup", "text": "Yes.", "redo_mockup": True,
            })
        self.assertEqual(self.action("wait")["blocked_by"], ["mockup"])
        response = self.project.record("input", {
            "type": "stage-answer", "target": "mockup", "text": "Yes.",
            "message": "Yes. Keep the sort order as shown.",
        })
        self.assertTrue((Path(self.root) / response["one_pager"]).is_file())
        self.assertIn(response["input_id"], (Path(self.root) / response["handoff"]).read_text())
        self.action("plan")

    def test_revision_after_mockup_regenerates_context_before_planning(self):
        self.prepare_design()
        plan = self.action("plan")
        original = "  The mock should show quantities first.\nPlease revise it.  "
        request = self.project.record("input", {
            "type": "revision", "id": "quantities", "message": original,
            "text": "Show quantities first.", "artifact": "mock.html", "authorized": True,
        })
        with self.assertRaisesRegex(WorkflowError, "superseded"):
            self.project.record(plan["id"], {})
        review = self.action("triage", "quantities")
        self.assertEqual(review["skill"], "kiwi-review")
        self.assertTrue(review["context"]["handoff"].endswith("revisions.md"))
        self.project.record(review["id"], {
            "status": "apply", "reason": "The user requested a different inspection order.",
            "revisit": "mockup", "assumptions": ["Show quantities before advice."],
        })
        self.submit("mockup", {"artifact": "mock-v2.html", "journey": "See quantities, then advice."})
        self.action("plan")
        context = Path(self.root) / ".kiwi/context"
        self.assertIn(original.encode(), (context / "inputs.md").read_bytes())
        self.assertIn(request["input_id"], (context / "revisions.md").read_text())
        self.assertIn("Show quantities before advice.", (context / "01-intent-and-design.md").read_text())
        self.assertIn("mock.html", (context / "updates/002-mockup.md").read_text())
        self.assertIn("mock-v2.html", (context / "02-mockup.md").read_text())

    def test_revision_to_completed_phase_reopens_dependent_delivery(self):
        self.intake(slices={
            "demo": slice_plan("See a projection", "Chart renders"),
            "export": slice_plan("Export the forecast", "CSV downloads", ("demo",)),
            "notes": slice_plan("Read help", "Help opens"),
        })
        self.verify_demo()
        self.submit("implement", {
            "status": "verified", "artifact": "forecast.csv", "prototype_evidence": "Open CSV.",
            "verification": {"CSV downloads": "Downloaded fixture."},
        }, "export")
        self.submit("implement", {
            "status": "verified", "artifact": "help.html", "prototype_evidence": "Open help.",
            "verification": {"Help opens": "Opened fixture."},
        }, "notes")
        self.finish("Delivery done.")
        self.action("complete")
        self.project.record("input", {
            "type": "revision", "id": "edge-evidence", "message": "Update the chart to show evidence.",
            "text": "Add an evidence view.", "slice": "demo", "authorized": True,
        })
        self.submit("triage", {
            "status": "apply", "reason": "The evidence should travel with the chart and dependent export.",
            "phase_edits": {"demo": {"checks": ["Chart renders", "Evidence opens"]}},
        }, "edge-evidence")
        state = self.project.status()
        self.assertIsNone(state["completion"])
        self.assertEqual([item["status"] for item in state["slices"].values()], ["planned", "planned", "verified"])
        self.assertEqual(state["slices"]["demo"]["revisions"][0]["checks"], ["Chart renders"])
        self.assertEqual(state["slices"]["export"]["deliveries"][0]["artifact"], "forecast.csv")
        self.action("implement", "demo")

    def test_review_question_holds_only_affected_work_and_records_reply(self):
        self.intake(slices={
            "demo": slice_plan("See a projection", "Chart renders"),
            "notes": slice_plan("Read help", "Help opens"),
        })
        self.project.record("input", {
            "type": "revision", "id": "source-detail", "text": "Could a chart show where its data came from?",
        })
        review = self.action("triage", "source-detail")
        with self.assertRaisesRegex(WorkflowError, "authorize"):
            self.project.record(review["id"], {
                "status": "apply", "reason": "I inferred a requirement.",
                "phase_edits": {"demo": {"checks": ["Chart renders", "Source opens"]}},
            })
        self.project.record(review["id"], {
            "status": "needs-input", "reason": "The user has two viable interaction options.",
            "question": "Should the source open inline or in its own panel?", "hold": ["demo"],
        })
        self.submit("implement", {
            "status": "verified", "artifact": "help.html", "prototype_evidence": "Open help.",
            "verification": {"Help opens": "Opened fixture."},
        }, "notes")
        self.assertEqual(self.action("wait")["review"], "source-detail")
        answer = self.project.record("input", {
            "type": "revision-answer", "target": "source-detail", "text": "Open it inline.",
            "message": "Open it inline. Please implement it.", "authorized": True,
        })
        self.submit("triage", {
            "status": "apply", "reason": "User chose inline details.",
            "phase_edits": {"demo": {"checks": ["Chart renders", "Source opens inline"]}},
        }, "source-detail")
        log = Path(self.root) / ".kiwi/context/revisions.md"
        self.assertIn(answer["input_id"], log.read_text())
        self.action("implement", "demo")

    def test_revised_understanding_can_revisit_design_and_reuse_the_existing_plan(self):
        self.intake()
        self.project.record("input", {
            "type": "revision", "id": "new-audience", "text": "Warehouse staff need the result.", "authorized": True,
        })
        self.submit("triage", {
            "status": "apply", "reason": "A different audience needs a new design challenge.",
            "hypothesis": "Warehouse staff can identify the reorder quantities before selecting items.",
        }, "new-audience")
        self.frame_learning()
        self.submit("challenge", {
            "direction": "proceed", "comparison": "A short list supports the warehouse workflow.",
            "recommendation": "Keep the list.", "evidence": ["Comparable design"],
            "gap_findings": {"view-precedent": "The source comparison was recorded."},
        })
        self.submit("mockup", {"artifact": "warehouse.html", "journey": "Review the items and their quantities."})
        update = self.submit("plan", {"summary": "The existing phases still cover the revised journey."})
        self.assertIn("existing phases", update["one_pager_text"])
        self.assertEqual(list(self.project.status()["slices"]), ["demo"])
        self.action("implement", "demo")

    def test_existing_project_reviews_code_before_intake_and_retains_handoff(self):
        with TemporaryDirectory() as target:
            root = Path(target)
            (root / "app.py").write_text("def forecast():\n    return [1, 2, 3]\n")
            project = Project(root, lambda: self.now)
            project.start("Add an export to the forecast.", mode="existing")
            pending = project.next()
            self.assertEqual(pending["kind"], "codebase-review")
            self.assertEqual(pending["skill"], "kiwi-codebase")
            self.assertEqual(Project(root, lambda: self.now).next()["id"], pending["id"])
            review = {
                "summary": "A small Python app returns deterministic forecasts.",
                "related_flow": "CSV export would use the output from forecast().",
                "entry_points": ["app.py · forecast()"],
                "constraints": ["Preserve the existing API response."],
                "verification": ["Tests identified but not run."],
                "unknowns": ["Whether the export should reuse the current response."],
                "vvuq": {
                    "verification": ["Read app.py and confirmed the forecast entry point."],
                    "validation": {"status": "planned", "method": "Run representative CSV exports",
                                   "criterion": "CSV contains each forecast value once"},
                    "uncertainty": {"status": "not-needed", "basis": "The export matches a deterministic list."},
                },
                "evidence": [{"path": "app.py", "observation": "forecast() returns a list."}],
            }
            receipt = project.record(pending["id"], review)
            self.assertIn("Existing codebase", receipt["one_pager_text"])
            self.assertEqual(project.next()["kind"], "intake")
            context = root / ".kiwi/context"
            self.assertIn("CSV export", (context / "00-codebase-context.md").read_text())
            self.assertIn("00-codebase-context.md", (context / "01-intent-and-design.md").read_text())
            self.assertIn("00-codebase-context.md", (context / "resume.md").read_text())

    def test_existing_review_rejects_unverified_or_out_of_project_evidence(self):
        with TemporaryDirectory() as target:
            project = Project(target, lambda: self.now)
            project.start("Extend the codebase.", mode="existing")
            action = project.next()
            review = {
                "summary": "Fixture application.",
                "related_flow": "Relevant code path.",
                "entry_points": [], "constraints": [], "verification": [], "unknowns": [],
            }
            with self.assertRaisesRegex(WorkflowError, "requires evidence"):
                project.record(action["id"], review)
            for path in ("missing.py", "../app.py", str(Path(__file__).resolve())):
                with self.subTest(path=path), self.assertRaisesRegex(WorkflowError, "file in this project"):
                    project.record(action["id"], {
                        **review, "evidence": [{"path": path, "observation": "A file."}],
                    })
            self.assertEqual(project.next()["id"], action["id"])
            self.assertIsNone(project.status()["codebase"])

    def test_new_project_starts_at_intake_without_codebase_scan(self):
        self.assertEqual(self.project.status()["mode"], "new")
        self.action("intake")
        self.assertFalse((Path(self.root) / ".kiwi/context/00-codebase-context.md").exists())

    def test_context_questions_and_learning_frame_precede_the_first_mockup(self):
        action = self.action("intake")
        with self.assertRaisesRegex(WorkflowError, "several context questions"):
            self.project.record(action["id"], {"hypothesis": "Show a forecast."})
        self.submit("intake", {"question": "Who uses the result?"})
        self.action("wait")
        self.project.record("input", {"type": "stage-answer", "target": "intake", "text": "A planner."})
        action = self.action("intake")
        with self.assertRaisesRegex(WorkflowError, "several context questions"):
            self.project.record(action["id"], {"hypothesis": "A planner needs a forecast."})
        self.submit("intake", {"question": "What does the planner do with the result?"})
        self.project.record("input", {"type": "stage-answer", "target": "intake", "text": "Place an order."})
        self.submit("intake", {"hypothesis": "A planner uses the forecast to place an order."})
        frame = self.action("frame-learning")
        with self.assertRaisesRegex(WorkflowError, "Key Decision"):
            self.project.record(frame["id"], {"key_decisions": {}, "knowledge_gaps": {}})
        self.frame_learning()
        challenge = self.action("challenge")
        result = {
            "direction": "proceed", "comparison": "Nearby examples show forecasts.",
            "recommendation": "Show the forecast.", "evidence": ["Comparison fixture"],
        }
        with self.assertRaisesRegex(WorkflowError, "research gap"):
            self.project.record(challenge["id"], result)
        self.project.record(challenge["id"], {**result, "gap_findings": {"view-precedent": "See fixture."}})
        self.action("mockup")
        context = Path(self.root) / ".kiwi/context"
        self.assertIn("view-precedent", (context / "learning.md").read_text())
        self.assertEqual(self.project.status()["lifecycle"].get("mockups", []), [])

    def test_cli_start_and_status(self):
        def invoke(*args, input=None):
            return subprocess.run(
                [sys.executable, "-m", "kiwi", "--project", self.root, *args],
                cwd=Path(__file__).resolve().parents[1],
                input=input, capture_output=True, text=True, check=True,
            ).stdout

        with TemporaryDirectory(dir=self.root) as subproject:
            self.root = subproject
            invoke("start", "--intent-file", "-", input="A literal `idea`.\n")
            action = json.loads(invoke("next"))
            self.assertEqual(action["skill"], "kiwi-clarify")
            self.assertIn("A literal `idea`.", invoke("status"))


if __name__ == "__main__":
    unittest.main()

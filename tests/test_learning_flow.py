import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from kiwi.store import Project
from kiwi.workflow import WorkflowError


class LearningFlowTest(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.project = Project(self.root)

    def submit(self, kind, payload):
        action = self.project.next()
        self.assertEqual(action["kind"], kind, action)
        validation = {
            "status": "planned", "method": "Run the representative graph fixture",
            "criterion": "A student can inspect the evidence behind each edge",
        }
        if kind in ("implement", "review", "harden", "final-review"):
            validation.update(status="met", evidence=["The arrow and its evidence open in the representative fixture."])
        evidence = {
            "verification": ["Checked the stage result against the fixture and recorded requirements."],
            "validation": validation,
            "uncertainty": {"status": "not-needed", "basis": "This fixture tests deterministic behavior."},
        }
        return self.project.record(action["id"], {"vvuq": evidence, **payload})

    def answer(self, stage, text, **extra):
        pending = self.project.next()
        self.assertEqual(pending["kind"], "wait", pending)
        self.assertIn(stage, pending["blocked_by"])
        return self.project.record("input", {"type": "stage-answer", "target": stage, "text": text, **extra})

    def agenda(self):
        self.project.start("Build a causal graph explorer.")
        self.submit("intake", {"questions": ["Who uses it?", "What should they learn?"]})
        self.answer("intake", "A student should learn why an arrow was added.")
        self.submit("intake", {"hypothesis": "A student can inspect why a causal arrow was added."})
        decisions = {
            "display": {"question": "Which graph layout?", "needed_by": "mockup", "why": "Guides the view."},
            "evidence": {"question": "What evidence fits?", "needed_by": "plan", "why": "Guides planned checks."},
            "latency": {"question": "What latency is workable?", "needed_by": "implementation",
                        "why": "Guides execution."},
        }
        gaps = {
            "whole-archive": {"decision": "display", "impact": "low", "effort": "high"},
            "compare-all": {"decision": "display", "impact": "high", "effort": "high"},
            "compare-two": {"decision": "display", "impact": "high", "effort": "low"},
            "source": {"decision": "evidence", "impact": "high", "effort": "low"},
            "timing": {"decision": "latency", "impact": "high", "effort": "low"},
        }
        for key, gap in gaps.items():
            gap.update(question=f"What does research on {key} show?", method="research")
        self.submit("frame-learning", {"key_decisions": decisions, "knowledge_gaps": gaps})

    def participate(self, mode, include=()):
        pending = self.project.next()
        self.assertEqual(pending["blocked_by"], ["learning-agenda"])
        self.assertTrue(pending["context"]["handoff"].endswith("learning-agenda.md"))
        self.project.record("input", {
            "type": "research-participation", "mode": mode, "include_gaps": list(include), "text": mode,
        })

    @staticmethod
    def finding(status="resolved"):
        return {"status": status, "finding": "Observed fixture behavior.", "evidence": ["fixture"]}

    def challenge(self, keys, **extra):
        upcoming = self.project.next()
        self.assertEqual(upcoming["gaps"], keys)
        return self.submit("challenge", {
            "direction": "proceed", "comparison": "Compared two displays.",
            "recommendation": "Use two panels.", "evidence": ["fixture"],
            "findings": {key: self.finding() for key in keys},
            "key_decision_outcomes": {
                "display": {"choice": "Two panels", "rationale": "Shows alternatives.", "gaps": keys},
            },
            **extra,
        })

    def choose_mockup(self, target, choice):
        pending = self.project.next()
        self.assertEqual((pending["kind"], pending["mockup_preference"]), ("wait", target))
        return self.project.record("input", {
            "type": "mockup-preference", "target": target, "choice": choice,
            "message": f"Please {choice} the {target}.",
        })

    def test_research_agenda_two_mockups_and_feedback(self):
        self.agenda()
        agenda = self.root / ".kiwi/context/learning-agenda.md"
        text = agenda.read_text()
        for key in ("compare-two", "compare-all", "whole-archive", "source", "timing"):
            self.assertIn(key, text)
        self.assertLess(text.index("compare-two"), text.index("compare-all"))
        self.participate("delegate")
        challenge = self.challenge(["compare-two", "compare-all"])
        self.assertIn("Concept challenge", challenge["one_pager_text"])
        self.assertTrue(challenge["handoff"].endswith("01a-concept-challenge.md"))
        self.choose_mockup("mockup", "show")
        self.submit("mockup", {"artifact": "initial.html", "journey": "Inspect an arrow."})
        self.submit("plan-research", {
            "findings": {"source": self.finding("inconclusive")},
            "key_decision_outcomes": {
                "evidence": {"choice": "Show sample counts", "rationale": "Useful default.", "gaps": ["source"]},
            },
        })
        plan = {
            "slices": {"inspect": {"outcome": "Inspect an arrow", "prototype": "Open the demo", "checks": ["Arrow opens"]}},
            "requirements": {"functional": ["Inspect a graph edge"], "nonfunctional": ["Show accessibility labels"]},
        }
        with self.assertRaisesRegex(WorkflowError, "Schedule timing"):
            self.submit("plan", plan)
        plan.update(
            decisions={"latency": {"question": "What latency?", "owner": "agent",
                                   "before": ["inspect"], "deadline": "Before the demo"}},
            gaps={"timing": {"question": "What is the measured time?", "decision": "latency", "method": "spike",
                             "impact": "high", "effort": "low"}},
        )
        self.assertIn("Plan", self.submit("plan", plan)["one_pager_text"])
        refined = {
            "artifact": "initial.html", "journey": "Inspect an arrow and its evidence.",
            "changes": ["Add sample counts."], "functional": ["Inspect an edge"],
            "nonfunctional": ["Show accessibility labels"], "design_basis": "Evidence decision is provisional.",
        }
        self.choose_mockup("refined-mockup", "show")
        with self.assertRaisesRegex(WorkflowError, "separately"):
            self.submit("refined-mockup", refined)
        self.submit("refined-mockup", {**refined, "artifact": "refined.html"})
        self.submit("open-cycle", {"minutes": 20})
        self.submit("spike", {"finding": "Fast enough on sample records.",
                              "evidence": ["sample timings"], "artifact": "benchmark.json"})
        self.submit("close-cycle", {"summary": "Checked the timings."})
        self.submit("decide", {"choice": "Use the current renderer", "rationale": "Fast enough",
                               "revisit_if": "Dataset grows", "evidence": ["timing"]})
        self.submit("implement", {"status": "verified", "artifact": "demo.html", "prototype_evidence": "Open demo",
                                 "verification": {"Arrow opens": "Ran fixture."}})
        self.answer("prototype-feedback", "The prototype is fine.")
        self.submit("review", {"status": "pass", "summary": "The journey works.", "evidence": ["Demo"]})
        hardening = self.submit("harden", {"status": "pass", "summary": "Handled empty results.",
                                         "cases": ["Empty graph displays guidance"], "evidence": ["Fixture"]})
        self.assertIn("**source** · inconclusive", hardening["one_pager_text"])
        self.assertIn("**whole-archive** · deferred pending explicit selection", hardening["one_pager_text"])
        self.assertNotIn("**timing**", hardening["one_pager_text"])
        self.answer("release-feedback", "Keep the unresolved research for later.")
        final = self.project.next()
        completion = {"status": "pass", "summary": "Ready.", "evidence": ["Fixture"]}
        with self.assertRaisesRegex(WorkflowError, "requires a vvuq record"):
            self.project.record(final["id"], completion)
        with self.assertRaisesRegex(WorkflowError, "requires a met validation criterion"):
            self.project.record(final["id"], {**completion, "vvuq": {
                "verification": ["Release fixture examined."],
                "validation": {"status": "planned", "method": "Run the demo", "criterion": "Arrow opens"},
            }})
        self.assertEqual(self.project.next()["id"], final["id"])
        receipt = self.submit("final-review", completion)
        self.assertIn("Validation (met)", receipt["one_pager_text"])
        self.assertIn("final-review", (self.root / ".kiwi/context/assurance.md").read_text())
        self.assertEqual(self.project.next()["kind"], "complete")
        self.assertIn("inconclusive", agenda.read_text())
        self.assertIn("deferred pending explicit selection", agenda.read_text())

    def test_collaboration_researches_only_explicitly_selected_low_priority_gaps(self):
        self.agenda()
        self.participate("collaborate", ["whole-archive"])
        self.challenge(["compare-two", "compare-all", "whole-archive"], question="Which layout would you use?")
        self.answer("challenge", "Use the overlay.", decision_choices={"display": "Overlay"})
        outcome = self.project.status()["lifecycle"]["challenge"]["outcomes"]["display"]
        self.assertEqual((outcome["choice"], outcome["source"]), ("Overlay", "user"))
        self.assertIn("input_id", outcome)
        self.assertEqual(self.project.next()["mockup_preference"], "mockup")

    def test_skipping_initial_mockup_keeps_research_and_allows_either_refined_choice(self):
        for refined_choice in ("show", "skip"):
            with self.subTest(refined_choice=refined_choice):
                self.project = Project(self.root / refined_choice)
                self.agenda()
                self.participate("delegate")
                with self.assertRaisesRegex(WorkflowError, "No preference is pending"):
                    self.project.record("input", {
                        "type": "mockup-preference", "target": "mockup", "choice": "skip", "message": "Skip it.",
                    })
                self.challenge(["compare-two", "compare-all"])
                initial = self.choose_mockup("mockup", "skip")
                self.project = Project(self.root / refined_choice)
                context = self.root / refined_choice / ".kiwi/context"
                self.assertIn("Please skip the mockup.", (context / "inputs.md").read_text())
                self.assertIn(initial["input_id"], (context / "02-mockup.md").read_text())
                self.submit("plan-research", {
                    "findings": {"source": self.finding()},
                    "key_decision_outcomes": {
                        "evidence": {"choice": "Use sample counts", "rationale": "Clear evidence.", "gaps": ["source"]},
                    },
                })
                self.submit("plan", {
                    "requirements": {"functional": ["Inspect an edge"], "nonfunctional": ["Accessible labels"]},
                    "slices": {"inspect": {"outcome": "Inspect an edge", "prototype": "Open demo", "checks": ["Arrow opens"]}},
                    "decisions": {"latency": {"question": "What latency?", "owner": "agent",
                                              "before": ["inspect"], "deadline": "Before demo"}},
                    "gaps": {"timing": {"question": "How fast?", "decision": "latency", "method": "spike",
                                       "impact": "high", "effort": "low"}},
                })
                self.choose_mockup("refined-mockup", refined_choice)
                if refined_choice == "show":
                    self.submit("refined-mockup", {
                        "artifact": "refined.html", "journey": "Inspect an edge",
                        "functional": ["Inspect an edge"], "nonfunctional": ["Accessible labels"],
                        "design_basis": "The plan calls for sample counts.",
                    })
                self.assertEqual(self.project.next()["kind"], "open-cycle")
                state = self.project.status()["lifecycle"]
                self.assertIsNone(state["mockup"])
                self.assertEqual(state["refined_mockup"] is None, refined_choice == "skip")
                if refined_choice == "skip":
                    self.project.record("input", {
                        "type": "revision", "id": "request-preview", "authorized": True,
                        "message": "Please show the refined mockup after all.",
                        "text": "Show the refined mockup.",
                    })
                    self.submit("triage", {
                        "status": "apply", "reason": "The user now wants a preview.", "revisit": "refined-mockup",
                    })
                    self.assertEqual(self.project.next()["kind"], "refined-mockup")

    def test_context_requires_verification_and_records_quantified_uncertainty(self):
        self.project.start("Build a causal graph explorer.")
        intake = self.project.next()
        self.project.record(intake["id"], {"questions": ["Who uses it?", "What should they learn?"]})
        self.answer("intake", "A student should learn why an arrow was added.")
        intake = self.project.next()
        result = {"hypothesis": "Students can inspect the evidence for graph edges."}
        with self.assertRaisesRegex(WorkflowError, "requires a vvuq record"):
            self.project.record(intake["id"], {**result, "status": "blocked"})
        evidence = {
            "verification": ["Matched the hypothesis against both user answers."],
            "validation": {"status": "planned", "method": "Student walkthrough", "criterion": "Explain one inferred edge"},
            "uncertainty": {"status": "quantified", "basis": "Pilot records from the supplied dataset."},
        }
        with self.assertRaisesRegex(WorkflowError, "uncertainty estimate"):
            self.project.record(intake["id"], {**result, "vvuq": evidence})
        evidence["uncertainty"]["estimate"] = "2 of 20 pilot records lack source labels."
        self.project.record(intake["id"], {**result, "vvuq": evidence})
        restarted = Project(self.root)
        self.assertEqual(restarted.next()["kind"], "frame-learning")
        self.assertIn("2 of 20 pilot records", (self.root / ".kiwi/context/assurance.md").read_text())

    def test_clarification_cannot_be_recorded_as_research(self):
        self.project.start("Build a graph explorer.")
        self.submit("intake", {"questions": ["Who uses it?", "What should they learn?"]})
        self.answer("intake", "Students learn why an edge appears.")
        self.submit("intake", {"hypothesis": "Students inspect graph edges."})
        with self.assertRaisesRegex(WorkflowError, "learning method"):
            self.submit("frame-learning", {
                "key_decisions": {
                    "view": {"question": "Which view?", "needed_by": "mockup", "why": "Affects the journey."},
                },
                "knowledge_gaps": {
                    "preference": {"question": "Which view does the user like?", "decision": "view",
                                   "impact": "high", "effort": "low", "method": "user"},
                },
            })

    def test_existing_workflow_can_request_documentation_and_resume(self):
        self.project.start("Extend the existing app.", mode="existing")
        self.submit("codebase-review", {"question": "Where is the existing technical documentation?"})
        answer = self.answer("codebase-review", "The existing importer reads CSV from a local drop folder.")
        self.submit("codebase-review", {
            "summary": "Existing importer", "related_flow": "Reads files from a local folder",
            "entry_points": [], "constraints": [], "verification": [], "unknowns": [],
            "evidence": [{"input_id": answer["input_id"], "observation": "User supplied importer context."}],
        })
        self.assertEqual(self.project.next()["kind"], "intake")

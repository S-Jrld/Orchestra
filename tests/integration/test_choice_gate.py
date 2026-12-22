"""Integration tests for mid-task manual choice gates (ADR-0001 Phase 1)."""

import tempfile
import unittest
from pathlib import Path

from orchestra.adapters.mock import MockAdapter
from orchestra.budget.manager import BudgetManager
from orchestra.budget.profiles import BudgetProfileManager
from orchestra.models import (
    ChoiceGate,
    ChoiceOption,
    RunStatus,
    StepStatus,
    StructuredResult,
    Tier,
    WorkflowDefinition,
    WorkflowStep,
)
from orchestra.security.policy import SecurityPolicyEngine
from orchestra.workflow.engine import WorkflowEngine
from orchestra.workflow.state import RunStateManager


def _gate(on_non_interactive="fail", allow_custom=True):
    return ChoiceGate(
        question="Which database should this step target?",
        options=[
            ChoiceOption(id="1", label="SQLite", description="Local file, zero deps"),
            ChoiceOption(id="2", label="Postgres", description="Server database", recommended=True),
            ChoiceOption(id="3", label="MySQL", description="Server database"),
        ],
        allow_custom=allow_custom,
        on_non_interactive=on_non_interactive,
    )


def _workflow(gate):
    steps = [
        WorkflowStep(id="step1", name="Plan", agent_role="researcher", dependencies=[]),
        WorkflowStep(
            id="step2",
            name="Implement",
            agent_role="orchestra",
            dependencies=["step1"],
            choice_gate=gate,
        ),
        WorkflowStep(id="step3", name="Verify", agent_role="tester", dependencies=["step2"]),
    ]
    return WorkflowDefinition(
        schema_version="1.0.0",
        id="test-choice-gate",
        version="1.0.0",
        name="Choice Gate Test Workflow",
        description="Testing mid-task manual choice gates",
        tier=Tier.NORMAL,
        steps=steps,
        acceptance_criteria=[],
    )


class _CapturingAdapter(MockAdapter):
    def __init__(self):
        super().__init__()
        self.observed_choice = {}

    def invoke_step(self, step, contract, context):
        if "selected_choice" in contract.input_artifacts:
            self.observed_choice[step.id] = contract.input_artifacts["selected_choice"]
        return super().invoke_step(step, contract, context)


class TestChoiceGate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.state_mgr = RunStateManager(self.root, enable_analytics=False)
        self.sec = SecurityPolicyEngine(self.root)
        self.profile = BudgetProfileManager.get_profile(Tier.NORMAL.value)

    def tearDown(self):
        self.tmp.cleanup()

    def _engine(self, wf, adapter, **kw):
        return WorkflowEngine(wf, adapter, self.state_mgr, BudgetManager(self.profile), self.sec, **kw)

    def test_provider_answer_proceeds_before_step_runs(self):
        wf = _workflow(_gate())
        adapter = _CapturingAdapter()
        seen = {}

        def provider(gate, step):
            seen["question"] = gate.question
            return {"choice_id": "2"}

        record = self._engine(wf, adapter, choice_provider=provider).run(run_id="run_gate_provider")
        self.assertEqual(record.status, RunStatus.SUCCEEDED)
        self.assertEqual(seen["question"], "Which database should this step target?")
        self.assertEqual(adapter.observed_choice.get("step2"), "2")
        step2 = [s for s in record.step_records if s.step_id == "step2"][0]
        self.assertEqual(step2.selected_choice, "2")

    def test_no_provider_fail_policy_pauses_run(self):
        wf = _workflow(_gate(on_non_interactive="fail"))
        adapter = MockAdapter()
        record = self._engine(wf, adapter).run(run_id="run_gate_pause")
        self.assertEqual(record.status, RunStatus.WAITING_APPROVAL)
        statuses = {s.step_id: s.status for s in record.step_records}
        self.assertEqual(statuses["step1"], StepStatus.SUCCEEDED)
        self.assertEqual(statuses["step2"], StepStatus.WAITING_APPROVAL)
        self.assertEqual(statuses["step3"], StepStatus.PENDING)
        invoked = [s.id for s in adapter.invoked_steps]
        self.assertEqual(invoked, ["step1"])
        gate_file = self.root / ".orchestra" / "runs" / "run_gate_pause" / "checkpoints" / "step2_choice_gate.json"
        self.assertTrue(gate_file.is_file())

    def test_pause_then_resume_with_choice(self):
        wf = _workflow(_gate(on_non_interactive="fail"))
        adapter = _CapturingAdapter()
        self._engine(wf, adapter).run(run_id="run_gate_resume")
        record = self._engine(wf, adapter).resume("run_gate_resume", choice_answers={"step2": "3"})
        self.assertEqual(record.status, RunStatus.SUCCEEDED)
        self.assertEqual(adapter.observed_choice.get("step2"), "3")
        step2 = [s for s in record.step_records if s.step_id == "step2"][0]
        self.assertEqual(step2.selected_choice, "3")

    def test_recommended_policy_auto_picks(self):
        wf = _workflow(_gate(on_non_interactive="recommended"))
        adapter = MockAdapter()
        record = self._engine(wf, adapter).run(run_id="run_gate_recommended")
        self.assertEqual(record.status, RunStatus.SUCCEEDED)
        step2 = [s for s in record.step_records if s.step_id == "step2"][0]
        self.assertEqual(step2.selected_choice, "2")

    def test_invalid_choice_rejected_and_run_stays_waiting(self):
        wf = _workflow(_gate(on_non_interactive="fail", allow_custom=False))
        adapter = MockAdapter()
        self._engine(wf, adapter).run(run_id="run_gate_invalid")
        with self.assertRaises(ValueError):
            self._engine(wf, adapter).resume("run_gate_invalid", choice_answers={"step2": "nope"})
        record = self.state_mgr.load_run("run_gate_invalid")
        self.assertEqual(record.status, RunStatus.WAITING_APPROVAL)


if __name__ == "__main__":
    unittest.main()

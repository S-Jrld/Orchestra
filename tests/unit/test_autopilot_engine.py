"""TDD tests for deferred batched choice gates, loop safety, and adapter parity."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from typing import Dict, List, Tuple

from orchestra.adapters.antigravity import AntigravityAdapter
from orchestra.adapters.base import ClientAdapter
from orchestra.budget.manager import BudgetExceededError, BudgetManager
from orchestra.models import (
    BudgetLimit,
    ChoiceGate,
    ChoiceOption,
    RunStatus,
    StepStatus,
    StructuredResult,
    TaskContract,
    Tier,
    WorkflowDefinition,
    WorkflowStep,
)
from orchestra.security.policy import SecurityPolicyEngine, SecurityViolationError
from orchestra.workflow.engine import WorkflowEngine
from orchestra.workflow.state import RunStateManager


def _res(step: WorkflowStep, contract: TaskContract, usage: Dict[str, int] | None = None) -> StructuredResult:
    return StructuredResult(
        schema_version="1.0.0",
        task_id=contract.task_id,
        step_id=step.id,
        agent_role=step.agent_role,
        status="succeeded",
        summary=f"done {step.id}",
        changed_files=[],
        verification_evidence="verified: exit 0",
        token_usage=usage if usage is not None else {"input_tokens": 10, "output_tokens": 5},
    )


def _wf(wf_id: str, steps: List[WorkflowStep]) -> WorkflowDefinition:
    return WorkflowDefinition(
        schema_version="1.0.0",
        id=wf_id,
        name=wf_id,
        version="1.0.0",
        description=wf_id,
        tier=Tier.NORMAL,
        steps=steps,
        acceptance_criteria=[],
    )


class _FakeAdapter(ClientAdapter):
    def __init__(self, handler=None):
        self.handler = handler
        self.calls: List[str] = []

    def get_name(self) -> str:
        return "fake"

    def get_capabilities(self) -> Dict[str, bool]:
        return {"supports_choice_gate": True}

    def validate_environment(self) -> Tuple[bool, List[str]]:
        return True, []

    def install_skills(self, skills, target_dir=None) -> List[str]:
        return []

    def cancel(self, task_id: str) -> None:
        return None

    def invoke_step(self, step: WorkflowStep, contract: TaskContract, context=None) -> StructuredResult:
        self.calls.append(step.id)
        if self.handler:
            return self.handler(step, contract, context)
        return _res(step, contract)


def _make_engine(root: Path, wf: WorkflowDefinition, adapter: ClientAdapter, max_tokens: int = 50000, **kwargs):
    state = RunStateManager(root)
    budget = BudgetManager(BudgetLimit(max_total_tokens=max_tokens, max_calls=50))
    sec = SecurityPolicyEngine(root)
    return WorkflowEngine(wf, adapter, state, budget, sec, **kwargs), state


def _gate(q: str) -> ChoiceGate:
    return ChoiceGate(
        question=q,
        options=[ChoiceOption(id="a", label="A", recommended=True), ChoiceOption(id="b", label="B")],
        on_non_interactive="fail",
    )


class TestBatchedGatesAndLoopSafety(unittest.TestCase):
    def test_independent_step_completes_before_batched_choice_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            order: List[str] = []

            def on_step(step, contract, ctx):
                order.append(f"exec:{step.id}")
                return _res(step, contract, {"input_tokens": 5, "output_tokens": 5})

            batch_calls: List[List[str]] = []

            def batch_provider(pending):
                ids = [s.id for s, _ in pending]
                batch_calls.append(ids)
                order.append(f"batch:{','.join(sorted(ids))}")
                return {sid: "a" for sid in ids}

            wf = _wf(
                "wf_batch",
                [
                    WorkflowStep(id="s_indep", name="indep", agent_role="researcher"),
                    WorkflowStep(id="s_gate1", name="g1", agent_role="advisor", choice_gate=_gate("Q1")),
                    WorkflowStep(id="s_gate2", name="g2", agent_role="advisor", choice_gate=_gate("Q2")),
                    WorkflowStep(id="s_dep", name="dep", agent_role="tester", dependencies=["s_gate1"]),
                ],
            )
            adapter = _FakeAdapter(on_step)
            eng, _ = _make_engine(root, wf, adapter, batch_choice_provider=batch_provider)
            rec = eng.run()
            self.assertEqual(rec.status, RunStatus.SUCCEEDED)
            self.assertEqual(len(batch_calls), 1)
            self.assertEqual(sorted(batch_calls[0]), ["s_gate1", "s_gate2"])
            self.assertLess(order.index("exec:s_indep"), order.index("batch:s_gate1,s_gate2"))
            self.assertIn("exec:s_dep", order)

    def test_deferred_gates_pause_all_pending_when_no_provider(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            wf = _wf(
                "wf_wait",
                [
                    WorkflowStep(id="s_indep", name="indep", agent_role="researcher"),
                    WorkflowStep(id="s_gate1", name="g1", agent_role="advisor", choice_gate=_gate("Q1")),
                    WorkflowStep(id="s_gate2", name="g2", agent_role="advisor", choice_gate=_gate("Q2")),
                    WorkflowStep(id="s_dep", name="dep", agent_role="tester", dependencies=["s_gate1"]),
                ],
            )
            eng, _ = _make_engine(root, wf, _FakeAdapter())
            rec = eng.run()
            self.assertEqual(rec.status, RunStatus.WAITING_APPROVAL)
            by_id = {s.step_id: s.status for s in rec.step_records}
            self.assertEqual(by_id["s_indep"], StepStatus.SUCCEEDED)
            self.assertEqual(by_id["s_gate1"], StepStatus.WAITING_APPROVAL)
            self.assertEqual(by_id["s_gate2"], StepStatus.WAITING_APPROVAL)
            self.assertNotEqual(by_id["s_dep"], StepStatus.SUCCEEDED)
            chk = root / ".orchestra" / "runs" / rec.run_id / "checkpoints"
            self.assertTrue((chk / "s_gate1_choice_gate.json").is_file())
            self.assertTrue((chk / "s_gate2_choice_gate.json").is_file())

    def test_plateau_breaker_stops_identical_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def fail_same(step, contract, ctx):
                raise RuntimeError("exit 1: failure on line 42")

            wf = _wf("wf_plateau", [WorkflowStep(id="s1", name="s1", agent_role="tester", retry_limit=3)])
            adapter = _FakeAdapter(fail_same)
            eng, _ = _make_engine(root, wf, adapter)
            with self.assertRaises(RuntimeError) as cm:
                eng.run()
            self.assertIn("plateau", str(cm.exception).lower())
            self.assertEqual(len(adapter.calls), 2)

    def test_security_violation_not_retried(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def fail_sec(step, contract, ctx):
                raise SecurityViolationError("blocked command")

            wf = _wf("wf_sec", [WorkflowStep(id="s1", name="s1", agent_role="tester", retry_limit=3)])
            adapter = _FakeAdapter(fail_sec)
            eng, _ = _make_engine(root, wf, adapter)
            with self.assertRaises(SecurityViolationError):
                eng.run()
            self.assertEqual(len(adapter.calls), 1)

    def test_budget_checked_inside_retry_loop(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def spend_then_fail_verify(step, contract, ctx):
                return _res(step, contract, {"input_tokens": 400, "output_tokens": 200})

            wf = _wf(
                "wf_budget",
                [
                    WorkflowStep(
                        id="s1",
                        name="s1",
                        agent_role="tester",
                        retry_limit=3,
                        verification_command='python3 -c "raise SystemExit(1)"',
                    )
                ],
            )
            adapter = _FakeAdapter(spend_then_fail_verify)
            # 600 used on attempt 0; + 800 estimate > 1000 cap -> attempt 1 blocked!
            eng, _ = _make_engine(root, wf, adapter, max_tokens=1000)
            with self.assertRaises(BudgetExceededError):
                eng.run()
            self.assertEqual(len(adapter.calls), 1)

    def test_missing_token_usage_records_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            wf = _wf("wf_zero", [WorkflowStep(id="s1", name="s1", agent_role="researcher")])
            eng, _ = _make_engine(root, wf, _FakeAdapter(lambda s, c, x: _res(s, c, {})))
            rec = eng.run()
            self.assertEqual(rec.status, RunStatus.SUCCEEDED)
            usage = rec.step_records[0].token_usage
            self.assertEqual(usage["input_tokens"], 0)
            self.assertEqual(usage["output_tokens"], 0)
            self.assertEqual(usage["total_tokens"], 0)

    def test_antigravity_adapter_declares_choice_gate(self):
        self.assertTrue(AntigravityAdapter().get_capabilities().get("supports_choice_gate"))

    def test_post_choice_gate_can_stop_workflow(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            wf = _wf("post-gate", [
                WorkflowStep(
                    id="s1", name="s1", agent_role="tester",
                    verification_command="python3 -c \"pass\"",
                    post_choice_gate=ChoiceGate(
                        question="Continue?",
                        options=[
                            ChoiceOption(id="continue", label="Continue", recommended=True),
                            ChoiceOption(id="stop", label="Stop"),
                        ],
                        on_non_interactive="fail",
                    ),
                ),
                WorkflowStep(id="s2", name="s2", agent_role="tester", dependencies=["s1"],
                             verification_command="python3 -c \"pass\""),
            ])
            adapter = _FakeAdapter(lambda step, contract, ctx: _res(step, contract))
            state = RunStateManager(root)
            profile = BudgetLimit(max_calls=20, max_total_tokens=100000, max_input_tokens=50000, max_output_tokens=50000)
            engine = WorkflowEngine(wf, adapter, state, BudgetManager(profile), SecurityPolicyEngine(root),
                                    choice_provider=lambda gate, step: "stop")
            record = engine.run(task_description="t")
            self.assertEqual(record.status, RunStatus.CANCELLED)
            self.assertEqual(adapter.calls, ["s1"])


if __name__ == "__main__":
    unittest.main()

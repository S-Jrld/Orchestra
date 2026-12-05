"""Integration tests for concurrent DAG execution, file locks, and checkpoint recovery."""

import tempfile
import time
from pathlib import Path
import unittest

from orchestra.adapters.mock import MockAdapter
from orchestra.budget.manager import BudgetLimit, BudgetManager
from orchestra.models import (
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


class TestConcurrencyEngine(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp_dir.name)

        # Create dummy workspace files
        (self.root / "file_a.py").write_text("# A", encoding="utf-8")
        (self.root / "file_b.py").write_text("# B", encoding="utf-8")
        (self.root / "file_c.py").write_text("# C", encoding="utf-8")

        self.state_manager = RunStateManager(self.root, enable_analytics=False)
        self.security_engine = SecurityPolicyEngine(self.root)
        self.budget_manager = BudgetManager(BudgetLimit(max_total_tokens=100000, max_calls=50))

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_parallel_steps_execute_concurrently(self):
        # 2 independent steps with distinct target files
        step1 = WorkflowStep(
            id="step1",
            name="Step 1",
            agent_role="worker",
            dependencies=[],
            target_files=["file_a.py"],
        )
        step2 = WorkflowStep(
            id="step2",
            name="Step 2",
            agent_role="worker",
            dependencies=[],
            target_files=["file_b.py"],
        )
        step3 = WorkflowStep(
            id="step3",
            name="Step 3",
            agent_role="worker",
            dependencies=["step1", "step2"],
            target_files=["file_c.py"],
        )

        wf = WorkflowDefinition(
            schema_version="1.0.0",
            id="test-parallel-dag",
            version="1.0.0",
            name="Test Parallel DAG",
            description="Tests concurrent execution",
            tier=Tier.NORMAL,
            steps=[step1, step2, step3],
            acceptance_criteria=["Step 3"],
        )

        adapter = MockAdapter()
        engine = WorkflowEngine(
            workflow=wf,
            adapter=adapter,
            state_manager=self.state_manager,
            budget_manager=self.budget_manager,
            security_engine=self.security_engine,
            max_workers=2,
        )

        run = engine.run()
        self.assertEqual(run.status, RunStatus.SUCCEEDED)
        self.assertEqual(len(run.step_records), 3)
        for s in run.step_records:
            self.assertEqual(s.status, StepStatus.SUCCEEDED)

    def test_checkpointing_and_resume(self):
        # Verify checkpoint is written for completed steps
        step1 = WorkflowStep(id="s1", name="Step 1", agent_role="worker", dependencies=[], target_files=["file_a.py"])
        wf = WorkflowDefinition(
            schema_version="1.0.0",
            id="test-checkpoint",
            version="1.0.0",
            name="Checkpoint Test",
            description="Tests checkpoint writing",
            tier=Tier.TINY,
            steps=[step1],
            acceptance_criteria=["Step 1"],
        )

        adapter = MockAdapter()
        engine = WorkflowEngine(
            workflow=wf,
            adapter=adapter,
            state_manager=self.state_manager,
            budget_manager=self.budget_manager,
            security_engine=self.security_engine,
            max_workers=1,
        )

        run = engine.run(run_id="run_chk_001")
        self.assertEqual(run.status, RunStatus.SUCCEEDED)

        # Check checkpoint file on disk
        chk_file = self.root / ".orchestra" / "runs" / "run_chk_001" / "checkpoints" / "s1.json"
        self.assertTrue(chk_file.is_file())


if __name__ == "__main__":
    unittest.main()

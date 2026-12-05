"""Unit tests for deterministic reconciliation ordering and collision detection."""

import tempfile
import unittest
from pathlib import Path

from orchestra.models import StructuredResult
from orchestra.reconciliation.engine import ReconciliationConflictError, ReconciliationEngine


class TestReconciliationOrdering(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.engine = ReconciliationEngine(self.tmp_dir.name)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_reverse_thread_arrival_order_succeeds(self):
        # Step B depends on Step A, both touch common_file.py
        res_a = StructuredResult(
            schema_version="1.0.0",
            task_id="t1",
            step_id="step_a",
            agent_role="worker",
            status="succeeded",
            summary="Initial write",
            changed_files=["common_file.py"],
            verification_evidence="Evidence A",
        )
        res_b = StructuredResult(
            schema_version="1.0.0",
            task_id="t1",
            step_id="step_b",
            agent_role="reviewer",
            status="succeeded",
            summary="Refinement write",
            changed_files=["common_file.py"],
            verification_evidence="Evidence B",
        )

        deps = {"step_b": ["step_a"], "step_a": []}

        # Passing in reverse completion order: [res_b, res_a]
        merged = self.engine.merge_results([res_b, res_a], step_dependencies=deps)
        self.assertEqual(merged.status, "succeeded")
        self.assertEqual(merged.changed_files, ["common_file.py"])

    def test_uncoordinated_parallel_collision_raises_error(self):
        # Two independent steps with NO dependency touch the same file
        res_x = StructuredResult(
            schema_version="1.0.0",
            task_id="t1",
            step_id="step_x",
            agent_role="worker",
            status="succeeded",
            summary="Branch X write",
            changed_files=["collision.py"],
            verification_evidence="Evidence X",
        )
        res_y = StructuredResult(
            schema_version="1.0.0",
            task_id="t1",
            step_id="step_y",
            agent_role="worker",
            status="succeeded",
            summary="Branch Y write",
            changed_files=["collision.py"],
            verification_evidence="Evidence Y",
        )

        deps = {"step_x": [], "step_y": []}

        with self.assertRaises(ReconciliationConflictError):
            self.engine.merge_results([res_x, res_y], step_dependencies=deps)


if __name__ == "__main__":
    unittest.main()

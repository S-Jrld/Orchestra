"""Unit tests for deterministic output reconciliation and contract validation."""

import tempfile
from pathlib import Path
import unittest

from orchestra.models import StructuredResult, TaskContract
from orchestra.reconciliation.engine import ReconciliationEngine, ReconciliationConflictError


class TestReconciliationEngine(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp_dir.name)

        # Create dummy workspace files
        (self.root / "auth.py").write_text("def auth(): pass\n", encoding="utf-8")
        self.engine = ReconciliationEngine(self.root)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_valid_structured_result_reconciliation(self):
        contract = TaskContract(
            schema_version="1.0.0",
            task_id="t1",
            objective="Add auth",
            agent_role="worker",
            scope={"allowed_paths": ["auth.py"]},
            acceptance_criteria=["auth implemented"],
            verification_command="true",
        )
        result = StructuredResult(
            schema_version="1.0.0",
            task_id="t1",
            step_id="step1",
            agent_role="worker",
            status="succeeded",
            summary="Implemented auth",
            changed_files=["auth.py"],
            verification_evidence="All unit tests passed",
            token_usage={"input_tokens": 100, "output_tokens": 50, "total_tokens": 150},
        )

        validation = self.engine.validate_result(contract, result)
        self.assertTrue(validation.valid)
        self.assertEqual(validation.errors, [])

    def test_unauthorized_file_modification_rejected(self):
        contract = TaskContract(
            schema_version="1.0.0",
            task_id="t2",
            objective="Add auth",
            agent_role="worker",
            scope={"allowed_paths": ["auth.py"]},
            acceptance_criteria=["auth implemented"],
            verification_command="true",
        )
        result = StructuredResult(
            schema_version="1.0.0",
            task_id="t2",
            step_id="step2",
            agent_role="worker",
            status="succeeded",
            summary="Modified unauthorized files",
            changed_files=["auth.py", "unauthorized_secret.py"],
            verification_evidence="Passed",
            token_usage={"input_tokens": 100, "output_tokens": 50, "total_tokens": 150},
        )

        validation = self.engine.validate_result(contract, result)
        self.assertFalse(validation.valid)
        self.assertTrue(any("unauthorized" in err.lower() for err in validation.errors))

    def test_deterministic_merge_aggregates_evidence(self):
        res1 = StructuredResult(
            schema_version="1.0.0",
            task_id="t1",
            step_id="step1",
            agent_role="worker",
            status="succeeded",
            summary="Step 1 done",
            changed_files=["auth.py"],
            verification_evidence="Step 1 tests pass",
            token_usage={"input_tokens": 100, "output_tokens": 50, "total_tokens": 150},
        )
        (self.root / "db.py").write_text("def db(): pass\n", encoding="utf-8")
        res2 = StructuredResult(
            schema_version="1.0.0",
            task_id="t2",
            step_id="step2",
            agent_role="worker",
            status="succeeded",
            summary="Step 2 done",
            changed_files=["db.py"],
            verification_evidence="Step 2 tests pass",
            token_usage={"input_tokens": 200, "output_tokens": 80, "total_tokens": 280},
        )

        merged = self.engine.merge_results([res1, res2])
        self.assertEqual(merged.status, "succeeded")
        self.assertEqual(set(merged.changed_files), {"auth.py", "db.py"})
        self.assertEqual(merged.total_token_usage["input_tokens"], 300)
        self.assertEqual(merged.total_token_usage["output_tokens"], 130)


if __name__ == "__main__":
    unittest.main()

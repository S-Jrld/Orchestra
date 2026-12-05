"""Integration tests for concurrent SQLite analytics writes and foreign key cascades."""

import concurrent.futures
import tempfile
import unittest
from pathlib import Path

from orchestra.models import RunRecord, RunStatus, StepRunRecord, StepStatus
from orchestra.workflow.analytics import RunAnalyticsDB


class TestAnalyticsConcurrency(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "analytics_test.db"
        self.analytics = RunAnalyticsDB(self.db_path)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_concurrent_multithreaded_indexing(self):
        def _index_worker(worker_id: int):
            for i in range(10):
                step = StepRunRecord(
                    step_id=f"step_{worker_id}_{i}",
                    name=f"Step {worker_id}-{i}",
                    agent_role="worker",
                    status=StepStatus.SUCCEEDED,
                    start_time="2026-11-14T00:00:00+00:00",
                    end_time="2026-11-14T00:00:01+00:00",
                    token_usage={"input_tokens": 100, "output_tokens": 50, "total_tokens": 150},
                )
                run = RunRecord(
                    schema_version="1.0.0",
                    run_id=f"run_{worker_id}_{i}",
                    workflow_id="concurrent_wf",
                    tier="Normal",
                    status=RunStatus.SUCCEEDED,
                    adapter="mock",
                    created_at="2026-11-14T00:00:00+00:00",
                    step_records=[step],
                    total_token_usage={"input_tokens": 100, "output_tokens": 50, "total_tokens": 150},
                )
                self.analytics.index_run(run)

        # Execute 5 threads concurrently
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
            futures = [executor.submit(_index_worker, w) for w in range(5)]
            for fut in concurrent.futures.as_completed(futures):
                fut.result()

        runs = self.analytics.query_runs(limit=100)
        self.assertEqual(len(runs), 50)

    def test_foreign_key_cascade_deletion(self):
        step = StepRunRecord(
            step_id="step_fk_1",
            name="Step FK 1",
            agent_role="worker",
            status=StepStatus.SUCCEEDED,
        )
        run = RunRecord(
            schema_version="1.0.0",
            run_id="run_fk_parent",
            workflow_id="fk_wf",
            tier="Tiny",
            status=RunStatus.SUCCEEDED,
            adapter="mock",
            created_at="2026-11-14T00:00:00+00:00",
            step_records=[step],
        )
        self.analytics.index_run(run)

        # Verify step exists in step_runs
        with self.analytics._get_connection() as conn:
            c = conn.cursor()
            c.execute("SELECT COUNT(*) FROM step_runs WHERE run_id = 'run_fk_parent'")
            self.assertEqual(c.fetchone()[0], 1)

            # Delete parent run
            c.execute("DELETE FROM runs WHERE run_id = 'run_fk_parent'")
            conn.commit()

            # Verify ON DELETE CASCADE cleaned up child step_runs
            c.execute("SELECT COUNT(*) FROM step_runs WHERE run_id = 'run_fk_parent'")
            self.assertEqual(c.fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()

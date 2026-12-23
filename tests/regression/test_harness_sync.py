"""Generated harness trees must stay in sync with canonical sources."""

import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from orchestra.cli import OrchestraCLI
from scripts.generate_harness_trees import check_harness_trees

ROOT = Path(__file__).resolve().parent.parent.parent


class TestHarnessSync(unittest.TestCase):
    def test_committed_harness_trees_match_canonical(self):
        drift = check_harness_trees(ROOT)
        self.assertEqual(drift, [], f"Harness drift detected (regenerate with scripts/generate_harness_trees.py): {drift[:10]}")

    def test_doctor_reports_all_adapters(self):
        cli = OrchestraCLI(workspace_root=ROOT)
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli.run(["doctor", "--json"])
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        for key in ("opencode_adapter", "antigravity_adapter", "cursor_adapter", "claude_adapter", "codex_adapter"):
            self.assertIn(key, data)


if __name__ == "__main__":
    unittest.main()

"""Regression tests for Antigravity uninstall rollback cleanup (F5)."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from orchestra.cli import OrchestraCLI

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


class TestUninstallAntigravity(unittest.TestCase):
    def _seed_fake_home(self, home: Path) -> None:
        gemini = home / ".gemini"
        (gemini / "protocols").mkdir(parents=True)
        (gemini / "templates").mkdir(parents=True)
        (gemini / "AGENTS.md").write_text("# AGENT CONSTITUTION (ORCHESTRA KERNEL)\n", encoding="utf-8")
        (gemini / "ORCHESTRATOR.md").write_text("# ORCHESTRATOR\n", encoding="utf-8")
        # Copy one real Orchestra protocol and template file, plus unrelated user files
        (gemini / "protocols" / "CONTEXT_HANDOFF.md").write_text("orch", encoding="utf-8")
        (gemini / "templates" / "HANDOFF.md").write_text("orch", encoding="utf-8")
        (gemini / "protocols" / "USER_NOTES.md").write_text("keep", encoding="utf-8")
        (gemini / "templates" / "USER_TMPL.md").write_text("keep", encoding="utf-8")

    def test_cli_uninstall_removes_orchestra_protocols_and_templates_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            self._seed_fake_home(home)
            cli = OrchestraCLI(workspace_root=REPO_ROOT)
            with patch("pathlib.Path.home", return_value=home):
                rc = cli.run(["uninstall", "antigravity"])
            self.assertEqual(rc, 0)
            self.assertFalse((home / ".gemini" / "AGENTS.md").exists())
            self.assertFalse((home / ".gemini" / "ORCHESTRATOR.md").exists())
            self.assertFalse((home / ".gemini" / "protocols" / "CONTEXT_HANDOFF.md").exists())
            self.assertFalse((home / ".gemini" / "templates" / "HANDOFF.md").exists())
            self.assertTrue((home / ".gemini" / "protocols" / "USER_NOTES.md").exists())
            self.assertTrue((home / ".gemini" / "templates" / "USER_TMPL.md").exists())

    def test_install_sh_uninstall_removes_orchestra_files_and_empty_dirs(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            gemini = home / ".gemini"
            (gemini / "protocols").mkdir(parents=True)
            (gemini / "templates").mkdir(parents=True)
            (gemini / "AGENTS.md").write_text("# AGENT CONSTITUTION (ORCHESTRA KERNEL)\n", encoding="utf-8")
            (gemini / "ORCHESTRATOR.md").write_text("# ORCHESTRATOR\n", encoding="utf-8")
            (gemini / "protocols" / "CONTEXT_HANDOFF.md").write_text("orch", encoding="utf-8")
            (gemini / "templates" / "HANDOFF.md").write_text("orch", encoding="utf-8")
            env = {**os.environ, "HOME": str(home)}
            r = subprocess.run(
                ["bash", str(REPO_ROOT / "scripts" / "install.sh"), "uninstall", "antigravity"],
                env=env,
                capture_output=True,
                text=True,
                timeout=15,
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertFalse((gemini / "protocols" / "CONTEXT_HANDOFF.md").exists())
            self.assertFalse((gemini / "templates" / "HANDOFF.md").exists())
            self.assertFalse((gemini / "protocols").exists())
            self.assertFalse((gemini / "templates").exists())


if __name__ == "__main__":
    unittest.main()

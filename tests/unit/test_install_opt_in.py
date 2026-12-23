"""Tests for default --opt-in (zero ambient load) vs --always-on installer modes."""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


class TestInstallOptIn(unittest.TestCase):
    def _run_install(self, home: Path, *args: str) -> subprocess.CompletedProcess:
        env = {**os.environ, "HOME": str(home)}
        return subprocess.run(
            ["bash", str(REPO_ROOT / "scripts" / "install.sh"), *args],
            env=env,
            capture_output=True,
            text=True,
            timeout=20,
        )

    def test_antigravity_default_opt_in_skips_always_on_rules_and_skills(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            r = self._run_install(home, "antigravity")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertFalse((home / ".gemini" / "AGENTS.md").exists())
            skills_dir = home / ".gemini" / "config" / "skills"
            self.assertFalse(skills_dir.exists() and any(skills_dir.iterdir()))
            # Lazy reference files stay available on demand
            self.assertTrue((home / ".gemini" / "ORCHESTRATOR.md").is_file())
            self.assertTrue((home / ".gemini" / "protocols" / "CONTEXT_HANDOFF.md").is_file())

    def test_opencode_default_opt_in_skips_always_on_rules_and_skills(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            r = self._run_install(home, "opencode")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertFalse((home / ".config" / "opencode" / "AGENTS.md").exists())
            skills_dir = home / ".config" / "opencode" / "skills"
            self.assertFalse(skills_dir.exists() and any(skills_dir.iterdir()))
            self.assertTrue((home / ".config" / "opencode" / "ORCHESTRATOR.md").is_file())
            self.assertTrue((home / ".config" / "opencode" / "plugins" / "handoff" / "plugin.js").is_file())

    def test_antigravity_always_on_installs_rules_and_subset_skills(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            r = self._run_install(home, "antigravity", "--always-on")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertTrue((home / ".gemini" / "AGENTS.md").is_file())
            self.assertTrue((home / ".gemini" / "config" / "skills" / "tdd" / "SKILL.md").is_file())


if __name__ == "__main__":
    unittest.main()

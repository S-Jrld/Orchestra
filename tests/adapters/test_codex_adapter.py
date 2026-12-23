"""Adapter conformance tests for CodexAdapter."""

import tempfile
from pathlib import Path
import unittest

from orchestra.adapters.codex import CodexAdapter
from orchestra.models import SkillManifest


def _manifest(skill_id, kind="task-leaf", tier="Normal"):
    return SkillManifest(
        schema_version="1.0.0",
        id=skill_id,
        name=skill_id.title(),
        version="1.0.0",
        kind=kind,
        summary="Summary",
        triggers={"intents": ["test"], "keywords": ["test"]},
        capabilities=["testing"],
        execution={"tier": tier},
        path=None,
    )


class TestCodexAdapter(unittest.TestCase):
    def test_capabilities_and_name(self):
        adapter = CodexAdapter()
        self.assertEqual(adapter.get_name(), "codex")
        caps = adapter.get_capabilities()
        self.assertFalse(caps["supports_choice_gate"])
        self.assertTrue(caps["supports_plugins"])

    def test_install_skills_writes_openai_yaml_gating(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            adapter = CodexAdapter(str(root))
            for skill_id, kind, tier in [("task_skill", "task-leaf", "Normal"), ("ambient_skill", "session-ambient", "Ambient")]:
                src = root / f"src_{skill_id}"
                src.mkdir()
                (src / "SKILL.md").write_text("# Skill")
                manifest = _manifest(skill_id, kind, tier)
                manifest.path = str(src)
                installed = adapter.install_skills([manifest])
                self.assertEqual(installed, [skill_id])
                gating = (adapter.skills_dir / skill_id / "agents" / "openai.yaml").read_text(encoding="utf-8")
                if kind == "session-ambient":
                    self.assertIn("allow_implicit_invocation: true", gating)
                else:
                    self.assertIn("allow_implicit_invocation: false", gating)

    def test_generate_memory_idempotent_markers(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            (root / "AGENTS.md").write_text("# Project\n", encoding="utf-8")
            (root / "ORCHESTRATOR.md").write_text("# Router\n", encoding="utf-8")
            adapter = CodexAdapter(str(root))
            out = adapter.generate_memory()
            adapter.generate_memory()
            text = out.read_text(encoding="utf-8")
            self.assertEqual(text.count("orchestra:begin"), 1)
            self.assertIn("# Project", text)
            self.assertIn("# Router", text)


if __name__ == "__main__":
    unittest.main()

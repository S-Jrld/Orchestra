"""Phase 4: pstack port provenance and completeness checks."""

import unittest
from pathlib import Path

from orchestra.registry import SkillDiscovery

ROOT = Path(__file__).resolve().parent.parent.parent
PINNED = "0e62c9820c8b4a4b755e5fd3d7942635298fdd4d"


class TestPstackPort(unittest.TestCase):
    def setUp(self):
        self.skills = SkillDiscovery().discover_workspace(ROOT)

    def test_principles_ported(self):
        principles = [s for s in self.skills.values() if s.id.startswith("principle-")]
        self.assertEqual(len(principles), 24)

    def test_verification_and_mode_ported(self):
        for skill_id in (
            "create-verification-skill",
            "maintain-verification-skill",
            "create-formal-verification-skill",
            "maintain-formal-verification-skill",
            "statechart",
            "poteto-mode",
        ):
            self.assertIn(skill_id, self.skills, skill_id)

    def test_provenance_pinned(self):
        for skill_id, skill in self.skills.items():
            if skill_id.startswith("principle-") or skill_id in (
                "benchmark-checklist", "poteto-mode", "statechart",
                "create-verification-skill", "maintain-verification-skill",
                "create-formal-verification-skill", "maintain-formal-verification-skill",
            ):
                self.assertIsNotNone(skill.source, skill_id)
                self.assertEqual(skill.source.get("revision"), PINNED, skill_id)
                self.assertEqual(skill.source.get("license"), "MIT", skill_id)

    def test_poteto_playbooks_ported_scripts_skipped(self):
        playbooks = list((ROOT / "skills" / "poteto-mode" / "playbooks").glob("*.md"))
        self.assertEqual(len(playbooks), 22)
        self.assertFalse((ROOT / "skills" / "poteto-mode" / "scripts").exists())
        self.assertFalse((ROOT / "skills" / "statechart" / "scripts").exists())


if __name__ == "__main__":
    unittest.main()

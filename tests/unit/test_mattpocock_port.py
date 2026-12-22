"""Phase 6: mattpocock/skills port completeness and provenance."""

import unittest
from pathlib import Path

from orchestra.registry import SkillDiscovery

ROOT = Path(__file__).resolve().parent.parent.parent
PINNED = "6634aff3416b6cd9cc6ac825ab68349096ff35eb"

ENGINEERING = [
    "ask-matt", "code-review", "codebase-design", "diagnosing-bugs",
    "domain-modeling", "grill-with-docs", "implement-spec", "implement",
    "improve-codebase-architecture", "pr", "prototype", "research",
    "retro", "setup-matt-pocock-skills", "tdd", "to-spec", "to-tickets",
    "triage", "wayfinder", "wizard",
]
PRODUCTIVITY = [
    "grill-me", "grilling", "handoff", "teach", "to-questionnaire",
    "wait-what", "writing-for-agents",
]


class TestMattpocockPort(unittest.TestCase):
    def setUp(self):
        self.skills = SkillDiscovery().discover_workspace(ROOT)

    def test_engineering_skills_ported(self):
        for skill_id in ENGINEERING:
            self.assertIn(skill_id, self.skills, skill_id)

    def test_productivity_skills_ported(self):
        for skill_id in PRODUCTIVITY:
            self.assertIn(skill_id, self.skills, skill_id)

    def test_provenance_pinned(self):
        for skill_id in ENGINEERING + PRODUCTIVITY:
            skill = self.skills.get(skill_id)
            self.assertIsNotNone(skill, skill_id)
            self.assertEqual(skill.source.get("repo"), "https://github.com/mattpocock/skills", skill_id)
            self.assertEqual(skill.source.get("revision"), PINNED, skill_id)
            self.assertEqual(skill.source.get("license"), "MIT", skill_id)

    def test_setup_skill_extras_ported(self):
        setup_dir = ROOT / "skills" / "setup-matt-pocock-skills"
        self.assertTrue((setup_dir / "issue-tracker-github.md").is_file())
        self.assertTrue((setup_dir / "triage-labels.md").is_file())


if __name__ == "__main__":
    unittest.main()

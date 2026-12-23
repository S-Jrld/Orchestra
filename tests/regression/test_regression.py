"""Regression tests verifying existing contracts, scripts, and token bounds."""

import subprocess
from pathlib import Path
import unittest


class TestRegression(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).parent.parent.parent

    def test_validate_sh_passes(self):
        cmd = ["bash", "scripts/validate.sh"]
        res = subprocess.run(cmd, cwd=str(self.root), capture_output=True, text=True)
        self.assertEqual(
            res.returncode,
            0,
            f"scripts/validate.sh failed with exit code {res.returncode}:\n{res.stdout}\n{res.stderr}",
        )
        self.assertIn("ALL CHECKS PASSED", res.stdout)

    def test_constitution_bounds(self):
        agents_md = (self.root / "AGENTS.md").read_text(encoding="utf-8")
        lines = len(agents_md.strip().split("\n"))
        self.assertLessEqual(lines, 90, f"AGENTS.md has {lines} lines, exceeding 90 line bound")

    def test_router_bounds(self):
        router_md = (self.root / "ORCHESTRATOR.md").read_text(encoding="utf-8")
        lines = len(router_md.strip().split("\n"))
        self.assertLessEqual(lines, 90, f"ORCHESTRATOR.md has {lines} lines, exceeding 90 line bound")

    def test_always_loaded_budget(self):
        # ADR-0004: host-agnostic byte caps + per-host surfaces.
        import re

        def file_bytes(p: Path) -> int:
            return len(p.read_bytes())

        def parse_fm_desc_bytes(p: Path):
            raw = p.read_text(encoding="utf-8")
            m = re.match(r"(?s)^---\r?\n(.*?)\r?\n---", raw)
            if not m:
                return 0, 0
            fm = m.group(1)
            dm = re.search(r"(?s)description:\s*(.+?)(\r?\n[A-Za-z_-]+:|\Z)", fm)
            desc = dm.group(1).strip() if dm else ""
            return len(fm.encode("utf-8")), len(desc.encode("utf-8"))

        agents_b = file_bytes(self.root / "AGENTS.md")
        orch_b = file_bytes(self.root / "ORCHESTRATOR.md")
        primary_b = file_bytes(self.root / "agents" / "orchestra.md")
        self.assertLessEqual(agents_b, 1600, f"AGENTS.md {agents_b}B > 1600B cap")
        self.assertLessEqual(orch_b, 1200, f"ORCHESTRATOR.md {orch_b}B > 1200B cap")
        self.assertLessEqual(primary_b, 1300, f"agents/orchestra.md {primary_b}B > 1300B cap")

        install = (self.root / "scripts" / "install.sh").read_text(encoding="utf-8")
        core_block = install.split("CORE_SKILLS=(", 1)[1].split(")", 1)[0]
        core = [w for w in core_block.replace(",", " ").split() if not w.startswith("#")]
        agy_block = install.split("AGY_GLOBAL_SKILLS=(", 1)[1].split(")", 1)[0]
        agy_skills = [w for w in agy_block.replace(",", " ").split() if not w.startswith("#")]

        core_desc_b = sum(parse_fm_desc_bytes(self.root / "skills" / s / "SKILL.md")[1] for s in core)
        agy_fm_b = sum(parse_fm_desc_bytes(self.root / "skills" / s / "SKILL.md")[0] for s in agy_skills)
        agy_desc_b = sum(parse_fm_desc_bytes(self.root / "skills" / s / "SKILL.md")[1] for s in agy_skills)

        agy_total = agents_b + max(agy_fm_b, agy_desc_b)
        oc_total = agents_b + orch_b + primary_b + core_desc_b

        self.assertLessEqual(agy_total, 2250, f"agy surface {agy_total}B > 2250B ADR-0004 budget")
        self.assertLessEqual(oc_total, 6200, f"OpenCode surface {oc_total}B > 6200B ADR-0004 budget")
        self.assertNotIn("diagnosing-bugs", core, "diagnosing-bugs should stay on-demand (ADR-0004)")
        self.assertLessEqual(len(core), 15, "core skill allowlist grew; catalog tax is per-session")

    def test_primary_agent_mode(self):
        orch_md = (self.root / "agents" / "orchestra.md").read_text(encoding="utf-8")
        self.assertIn("mode: primary", orch_md)

        for spec in ["advisor", "researcher", "reviewer", "tester"]:
            sub_md = (self.root / "agents" / f"{spec}.md").read_text(encoding="utf-8")
            self.assertIn("mode: subagent", sub_md)


if __name__ == "__main__":
    unittest.main()

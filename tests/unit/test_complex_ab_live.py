"""Live agy driver tests for run_complex_ab.py using a fake agy CLI (zero live spend)."""

import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path

from scripts.ab_bench import run_complex_ab as rc


def _fake_agy(dirpath: Path) -> Path:
    script = dirpath / "agy"
    script.write_text(
        "#!/bin/sh\n"
        "cat <<'JSON'\n"
        '{"response":"done","num_turns":1,"duration_seconds":0.01,'
        '"usage":{"input_tokens":100,"output_tokens":10,"thinking_tokens":2,'
        '"cache_read_tokens":5,"total_tokens":110}}\n'
        "JSON\n",
        encoding="utf-8",
    )
    script.chmod(0o755)
    return script


class TestInvokeAgy(unittest.TestCase):
    def test_parses_json_usage_and_response(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cli = _fake_agy(root)
            work = root / "fixture"
            work.mkdir()
            rec = rc.invoke_agy(cli, work, root, "do the task")
            self.assertEqual(rec["exit"], 0)
            self.assertEqual(rec["response"], "done")
            self.assertEqual(rec["usage"]["total"], 110)
            self.assertEqual(rec["usage"]["input"], 100)

    def test_refuses_workdir_inside_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cli = _fake_agy(root)
            with self.assertRaises(RuntimeError):
                rc.invoke_agy(cli, rc.REPO_ROOT / "scripts", root, "do the task")


class TestGlobalStateAgy(unittest.TestCase):
    def _home(self, root: Path) -> Path:
        home = root / "home"
        gemini = home / ".gemini"
        (gemini / "config" / "skills" / "foo-skill").mkdir(parents=True)
        (gemini / "config" / "skills" / "foo-skill" / "SKILL.md").write_text("foo\n", encoding="utf-8")
        (gemini / "AGENTS.md").write_text("original rules\n", encoding="utf-8")
        return home

    def test_setup_conditions_and_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = self._home(root)
            rules = home / ".gemini" / "AGENTS.md"
            skills = home / ".gemini" / "config" / "skills"
            orig_sha = hashlib.sha256(rules.read_bytes()).hexdigest()
            gs = rc.AgyGlobalState(home)
            gs.snapshot()
            try:
                gs.set_bare()
                self.assertFalse(rules.exists())
                self.assertFalse(skills.exists())

                gs.set_slim_agents()
                self.assertEqual(rules.read_text(encoding="utf-8"), (rc.REPO_ROOT / "AGENTS.md").read_text(encoding="utf-8"))
                self.assertFalse(skills.exists())

                gs.set_orch_full()
                self.assertTrue((skills / "foo-skill" / "SKILL.md").is_file())
                for name in rc.agy_global_skills():
                    self.assertTrue((skills / name / "SKILL.md").is_file(), name)
            finally:
                gs.restore()
            self.assertEqual(hashlib.sha256(rules.read_bytes()).hexdigest(), orig_sha)
            self.assertTrue((skills / "foo-skill" / "SKILL.md").is_file())
            for name in rc.agy_global_skills():
                self.assertFalse((skills / name).exists(), name)
            self.assertFalse((home / ".gemini" / "AGENTS.md.ab-bak").exists())
            self.assertFalse((home / ".gemini" / "config" / "skills.ab-bak").exists())


class TestRunLiveFake(unittest.TestCase):
    def test_completes_and_restores(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home"
            (home / ".gemini").mkdir(parents=True)
            (home / ".gemini" / "AGENTS.md").write_text("original rules\n", encoding="utf-8")
            cli = _fake_agy(root)
            out = root / "results.json"
            code = rc.run_live_agy(
                home=home, cli_bin=cli, conditions=("bare",), runs=1,
                max_tokens=100000, out_path=out,
            )
            self.assertEqual(code, 0)
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(len(data["records"]), 5)  # c1, c2, c3, c4_r1, c4_r2
            self.assertTrue(data["restore_ok"])
            self.assertEqual((home / ".gemini" / "AGENTS.md").read_text(encoding="utf-8"), "original rules\n")

    def test_token_cap_truncates_and_restores(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home = root / "home"
            (home / ".gemini").mkdir(parents=True)
            (home / ".gemini" / "AGENTS.md").write_text("original rules\n", encoding="utf-8")
            cli = _fake_agy(root)
            out = root / "results.json"
            code = rc.run_live_agy(
                home=home, cli_bin=cli, conditions=("bare", "orch_full"), runs=1,
                max_tokens=1, out_path=out,
            )
            self.assertEqual(code, 2)
            data = json.loads(out.read_text(encoding="utf-8"))
            self.assertTrue(data["truncated"])
            self.assertLess(len(data["records"]), 10)
            self.assertTrue(data["restore_ok"])
            self.assertEqual((home / ".gemini" / "AGENTS.md").read_text(encoding="utf-8"), "original rules\n")


if __name__ == "__main__":
    unittest.main()

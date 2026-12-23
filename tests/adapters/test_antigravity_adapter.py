"""Adapter conformance tests for AntigravityAdapter."""

import json
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from orchestra.adapters.antigravity import AntigravityAdapter
from orchestra.models import SkillManifest


class TestAntigravityAdapter(unittest.TestCase):
    def test_environment_validation(self):
        adapter = AntigravityAdapter()
        with patch("shutil.which", return_value="/usr/local/bin/agy"):
            ok, issues = adapter.validate_environment()
            self.assertTrue(ok)
            self.assertEqual(len(issues), 0)

        with patch("shutil.which", return_value=None):
            ok_missing, issues_missing = adapter.validate_environment()
            self.assertFalse(ok_missing)
            self.assertIn("not found in PATH", issues_missing[0])

    def test_plugin_packaging(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            adapter = AntigravityAdapter(tmp_dir)
            out_dir = Path(tmp_dir) / "packaged"
            plugin_dir = adapter.package_plugin(out_dir)

            self.assertTrue(plugin_dir.is_dir())
            manifest_file = plugin_dir / "plugin.json"
            self.assertTrue(manifest_file.is_file())

            with open(manifest_file) as f:
                data = json.load(f)
            self.assertEqual(data["name"], "orchestra")

    def test_workspace_skill_staging(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            adapter = AntigravityAdapter(tmp_dir)
            skill_src = Path(tmp_dir) / "src_skill"
            skill_src.mkdir()
            (skill_src / "SKILL.md").write_text("# Antigravity Skill")

            manifest = SkillManifest(
                schema_version="1.0.0",
                id="agy_skill",
                name="Agy Skill",
                version="1.0.0",
                kind="task-leaf",
                summary="Summary",
                triggers={"intents": ["test"], "keywords": ["test"]},
                capabilities=["testing"],
                path=str(skill_src),
            )

            installed = adapter.install_skills([manifest])
            self.assertEqual(installed, ["agy_skill"])
            self.assertTrue((adapter.skills_dir / "agy_skill" / "SKILL.md").is_file())


class TestAntigravityInvokeStep(unittest.TestCase):
    def _step_contract(self):
        from orchestra.models import TaskContract, WorkflowStep

        step = WorkflowStep(
            id="fix_step", name="Fix the app bug", agent_role="tester",
            target_files=["src/app.py"], verification_command="true",
        )
        contract = TaskContract(
            schema_version="1.0.0", task_id="task_001", objective="Fix the app bug",
            agent_role="tester", scope={"allowed_paths": ["src/app.py"]},
            acceptance_criteria=["Tests green"], verification_command="true",
        )
        return step, contract

    def _fake_agy(self, root: Path, body: str) -> Path:
        script = root / "fake-agy"
        script.write_text("#!/bin/sh\n" + body + "\n", encoding="utf-8")
        script.chmod(0o755)
        return script

    def test_invoke_runs_cli_reports_real_usage_and_changed_files(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            (root / "src").mkdir()
            (root / "src" / "app.py").write_text("x = 1\n", encoding="utf-8")
            fake = self._fake_agy(root, (
                "printf '\\n# fixed by fake agy\\n' >> src/app.py\n"
                "cat <<'JSON'\n"
                '{"response":"fixed it","num_turns":1,"duration_seconds":0.5,'
                '"usage":{"input_tokens":1000,"output_tokens":100,"thinking_tokens":10,'
                '"cache_read_tokens":0,"total_tokens":1100}}\n'
                "JSON\n"
            ))
            adapter = AntigravityAdapter(str(root), agy_bin=str(fake))
            step, contract = self._step_contract()
            res = adapter.invoke_step(step, contract, {})
            self.assertEqual(res.status, "succeeded")
            self.assertEqual(res.token_usage["input_tokens"], 1000)
            self.assertEqual(res.token_usage["output_tokens"], 100)
            self.assertEqual(res.changed_files, ["src/app.py"])
            self.assertIn("fixed by fake agy", (root / "src" / "app.py").read_text(encoding="utf-8"))

    def test_invoke_raises_on_cli_failure(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            (root / "src").mkdir()
            (root / "src" / "app.py").write_text("x = 1\n", encoding="utf-8")
            fake = self._fake_agy(root, "echo boom >&2\nexit 3")
            adapter = AntigravityAdapter(str(root), agy_bin=str(fake))
            step, contract = self._step_contract()
            with self.assertRaises(RuntimeError):
                adapter.invoke_step(step, contract, {})

    def test_invoke_raises_when_binary_missing(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            adapter = AntigravityAdapter(tmp_dir, agy_bin="/nonexistent/agy-bin")
            step, contract = self._step_contract()
            with self.assertRaises(RuntimeError):
                adapter.invoke_step(step, contract, {})


if __name__ == "__main__":
    unittest.main()

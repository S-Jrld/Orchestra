"""Adapter conformance tests for OpenCodeAdapter."""

import tempfile
from pathlib import Path
import unittest

from orchestra.adapters.opencode import OpenCodeAdapter
from orchestra.models import SkillManifest


class TestOpenCodeAdapter(unittest.TestCase):
    def test_environment_validation(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            adapter = OpenCodeAdapter(tmp_dir)
            ok, issues = adapter.validate_environment()
            # On this machine, opencode is installed in PATH
            self.assertTrue(adapter.agents_dir.is_dir())
            self.assertTrue(adapter.skills_dir.is_dir())

    def test_skill_installation(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            adapter = OpenCodeAdapter(tmp_dir)
            # Create a mock source skill
            skill_src = Path(tmp_dir) / "src_skill"
            skill_src.mkdir()
            (skill_src / "SKILL.md").write_text("# Mock Skill")

            manifest = SkillManifest(
                schema_version="1.0.0",
                id="test_skill",
                name="Test Skill",
                version="1.0.0",
                kind="task-leaf",
                summary="Summary",
                triggers={"intents": ["test"], "keywords": ["test"]},
                capabilities=["testing"],
                path=str(skill_src),
            )

            installed = adapter.install_skills([manifest])
            self.assertEqual(installed, ["test_skill"])
            dest_file = adapter.skills_dir / "test_skill" / "SKILL.md"
            self.assertTrue(dest_file.is_file())


class TestOpenCodeInvokeStep(unittest.TestCase):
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

    def test_invoke_parses_ndjson_usage_and_changed_files(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            ws = root / "ws"
            (ws / "src").mkdir(parents=True)
            (ws / "src" / "app.py").write_text("x = 1\n", encoding="utf-8")
            fake = root / "fake-opencode"
            fake.write_text(
                "#!/bin/sh\n"
                "printf '\\n# fixed by fake opencode\\n' >> src/app.py\n"
                "cat <<'EOF'\n"
                '{"type":"text","part":{"type":"text","text":"fixed it"}}\n'
                '{"type":"step_finish","part":{"type":"step-finish","tokens":{"input":1000,"output":50,"reasoning":10,"cache":{"read":5,"write":0}}}}\n'
                '{"type":"step_finish","part":{"type":"step-finish","tokens":{"input":200,"output":20,"reasoning":5,"cache":{"read":0,"write":0}}}}\n'
                "EOF\n",
                encoding="utf-8",
            )
            fake.chmod(0o755)
            adapter = OpenCodeAdapter(str(root / "cfg"), workspace_root=str(ws), opencode_bin=str(fake))
            step, contract = self._step_contract()
            res = adapter.invoke_step(step, contract, {})
            self.assertEqual(res.status, "succeeded")
            self.assertEqual(res.token_usage["input_tokens"], 1200)
            self.assertEqual(res.token_usage["output_tokens"], 85)
            self.assertEqual(res.token_usage["total_tokens"], 1285)
            self.assertEqual(res.changed_files, ["src/app.py"])
            self.assertIn("fixed it", res.verification_evidence)

    def test_invoke_raises_on_cli_failure(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            ws = root / "ws"
            ws.mkdir()
            fake = root / "fake-opencode"
            fake.write_text("#!/bin/sh\necho boom >&2\nexit 3\n", encoding="utf-8")
            fake.chmod(0o755)
            adapter = OpenCodeAdapter(str(root / "cfg"), workspace_root=str(ws), opencode_bin=str(fake))
            step, contract = self._step_contract()
            with self.assertRaises(RuntimeError):
                adapter.invoke_step(step, contract, {})


if __name__ == "__main__":
    unittest.main()

"""Phase 2 tests: terminal prompt, OpenCode provider, CLI run answer."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from orchestra.cli import OrchestraCLI
from orchestra.models import ChoiceGate, ChoiceOption, RunStatus, Tier, WorkflowStep
from orchestra.workflow.choice import (
    OpenCodeChoiceProvider,
    TerminalChoiceProvider,
    format_choice_prompt,
)
from orchestra.workflow.state import RunStateManager


def _gate(allow_custom=True):
    return ChoiceGate(
        question="Which database should this step target?",
        options=[
            ChoiceOption(id="1", label="SQLite", description="Local file"),
            ChoiceOption(id="2", label="Postgres", description="Server database", recommended=True),
        ],
        allow_custom=allow_custom,
        on_non_interactive="fail",
    )


def _step():
    return WorkflowStep(id="step2", name="Implement", agent_role="orchestra")


class TestChoiceProviders(unittest.TestCase):
    def test_prompt_lists_numbered_options(self):
        text = format_choice_prompt(_gate())
        self.assertIn("Which database should this step target?", text)
        self.assertIn("1. SQLite", text)
        self.assertIn("2. Postgres", text)
        self.assertIn("recommended", text)

    def test_terminal_provider_retries_until_valid(self):
        answers = iter(["nope", "2"])
        prompts = []
        provider = TerminalChoiceProvider(
            input_fn=lambda prompt="": (prompts.append(prompt), next(answers))[1],
            output_fn=lambda msg="": None,
        )
        self.assertEqual(provider(_gate(allow_custom=False), _step()), "2")
        self.assertGreaterEqual(len(prompts), 1)

    def test_terminal_provider_custom_answer(self):
        provider = TerminalChoiceProvider(input_fn=lambda prompt="": "my own db", output_fn=lambda msg="": None)
        self.assertEqual(provider(_gate(allow_custom=True), _step()), "my own db")

    def test_opencode_native_request_shape(self):
        provider = OpenCodeChoiceProvider()
        req = provider.build_question_request(_gate(), _step())
        self.assertEqual(req["question"], "Which database should this step target?")
        self.assertEqual([o["label"] for o in req["options"]], ["SQLite", "Postgres"])
        self.assertTrue(req["custom"])

    def test_opencode_provider_maps_label_answer_to_id(self):
        provider = OpenCodeChoiceProvider(prompt_fn=lambda request: "Postgres")
        self.assertEqual(provider(_gate(), _step()), "2")


class TestRunAnswerCLI(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "workflows").mkdir()
        self.wf_file = self.root / "workflows" / "gated.json"
        self.wf_file.write_text(json.dumps({
            "schema_version": "1.0.0",
            "id": "gated-test",
            "version": "1.0.0",
            "name": "Gated Test",
            "description": "Workflow with a choice gate",
            "tier": "Normal",
            "steps": [
                {"id": "step1", "name": "Plan", "agent_role": "researcher", "dependencies": []},
                {
                    "id": "step2",
                    "name": "Implement",
                    "agent_role": "orchestra",
                    "dependencies": ["step1"],
                    "choice_gate": {
                        "question": "Which database should this step target?",
                        "options": [
                            {"id": "1", "label": "SQLite"},
                            {"id": "2", "label": "Postgres", "recommended": True},
                        ],
                        "allow_custom": True,
                        "on_non_interactive": "fail",
                    },
                },
            ],
            "acceptance_criteria": [],
        }), encoding="utf-8")
        self.cli = OrchestraCLI(workspace_root=self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def _run_paused(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = self.cli.run(["workflow", "run", str(self.wf_file), "--adapter", "mock", "--choice-mode", "none"])
        self.assertEqual(rc, 0)
        for line in buf.getvalue().splitlines():
            if line.startswith("Run ID:"):
                return line.split(":", 1)[1].strip()
        self.fail(f"No Run ID in output: {buf.getvalue()}")

    def test_run_answer_resumes_paused_run(self):
        run_id = self._run_paused()
        sm = RunStateManager(self.root, enable_analytics=False)
        self.assertEqual(sm.load_run(run_id).status, RunStatus.WAITING_APPROVAL)
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = self.cli.run([
                "run", "answer", run_id,
                "--step", "step2",
                "--choice", "2",
                "--workflow", str(self.wf_file),
            ])
        self.assertEqual(rc, 0)
        record = sm.load_run(run_id)
        self.assertEqual(record.status, RunStatus.SUCCEEDED)
        step2 = [s for s in record.step_records if s.step_id == "step2"][0]
        self.assertEqual(step2.selected_choice, "2")

    def test_interactive_terminal_run_answers_gate(self):
        buf = io.StringIO()
        with patch("builtins.input", return_value="1"):
            with redirect_stdout(buf):
                rc = self.cli.run([
                    "workflow", "run", str(self.wf_file),
                    "--adapter", "mock", "--choice-mode", "terminal",
                ])
        self.assertEqual(rc, 0, buf.getvalue())
        sm = RunStateManager(self.root, enable_analytics=False)
        run_id = [l.split(":", 1)[1].strip() for l in buf.getvalue().splitlines() if l.startswith("Run ID:")][0]
        record = sm.load_run(run_id)
        self.assertEqual(record.status, RunStatus.SUCCEEDED)
        step2 = [s for s in record.step_records if s.step_id == "step2"][0]
        self.assertEqual(step2.selected_choice, "1")


if __name__ == "__main__":
    unittest.main()

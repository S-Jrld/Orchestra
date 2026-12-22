"""Tests for the shared multi-host handoff hook (plugins/handoff/hook.py).

Feeds Claude-Code/Codex-shaped JSON hooks on stdin and asserts ledger rows,
checkpoint stubs, and stdout directives. The hook always exits 0.
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
HOOK = ROOT / "plugins" / "handoff" / "hook.py"


def run_hook(mode, payload, cwd):
    r = subprocess.run(
        [sys.executable, str(HOOK), *([mode] if mode else [])],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=str(cwd),
        timeout=30,
    )
    return r


class HookCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def ledger_rows(self):
        p = self.dir / ".orchestra" / "handoffs" / "ledger.jsonl"
        if not p.is_file():
            return []
        return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


class TestUserPrompt(HookCase):
    def test_standalone_word_triggers_manual_directive(self):
        r = run_hook(
            "userprompt",
            {"cwd": str(self.dir), "session_id": "s1", "prompt": "handoff", "model": "m1"},
            self.dir,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("MANUAL", r.stdout)
        rows = self.ledger_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["kind"], "manual_handoff")

    def test_slash_command_triggers(self):
        r = run_hook("userprompt", {"cwd": str(self.dir), "prompt": "/handoff now"}, self.dir)
        self.assertEqual(r.returncode, 0)
        self.assertIn("MANUAL", r.stdout)

    def test_embedded_word_does_not_trigger(self):
        r = run_hook(
            "userprompt",
            {"cwd": str(self.dir), "prompt": "explain the handoff process please"},
            self.dir,
        )
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), "")
        self.assertEqual(self.ledger_rows(), [])


class TestPreCompact(HookCase):
    def test_precompact_writes_ledger_and_instructions(self):
        r = run_hook(
            "precompact",
            {"cwd": str(self.dir), "session_id": "s2", "trigger": "auto"},
            self.dir,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("handoff", r.stdout.lower())
        rows = self.ledger_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["kind"], "precompact")
        stubs = list((self.dir / ".orchestra" / "handoffs").glob("*.json"))
        self.assertTrue(stubs)

    def test_autodetect_from_hook_event_name(self):
        r = run_hook(
            None,
            {
                "cwd": str(self.dir),
                "hook_event_name": "PreCompact",
                "session_id": "s3",
                "trigger": "manual",
            },
            self.dir,
        )
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self.ledger_rows()[0]["kind"], "precompact")


if __name__ == "__main__":
    unittest.main()

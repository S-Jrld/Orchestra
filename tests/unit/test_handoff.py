"""Unit tests for context handoff loader/writer and CLI verbs (Phase 2)."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from orchestra.cli import OrchestraCLI
from orchestra.context.handoff import (
    HandoffError,
    build_resume_context,
    dirty_snapshot_sha,
    load_handoff,
    resolve_chain,
    validate_handoff,
    verify_against_disk,
    write_handoff,
)


def git(root: Path, *args: str) -> str:
    r = subprocess.run(
        ["git", "-C", str(root), *args], capture_output=True, text=True, timeout=30
    )
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


class HandoffCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        git(self.root, "init", "-b", "main")
        git(self.root, "config", "user.email", "t@t.t")
        git(self.root, "config", "user.name", "t")
        (self.root / "ACTIVE_TASK.md").write_text(
            "# ACTIVE TASK\n\n## Goal\nFix the token bug\n\n## Checklist\n"
            "- [x] 1. RED test written\n- [ ] 2. GREEN implementation\n",
            encoding="utf-8",
        )
        git(self.root, "add", "-A")
        git(self.root, "commit", "-m", "init")

    def tearDown(self):
        self._tmp.cleanup()


class TestWriteLoadValidate(HandoffCase):
    def test_write_creates_md_sidecar_and_pointer(self):
        path = write_handoff(self.root)
        self.assertTrue(path.is_file())
        sidecar = path.with_suffix(".json")
        self.assertTrue(sidecar.is_file(), "sidecar JSON must exist")
        data = json.loads(sidecar.read_text(encoding="utf-8"))
        self.assertEqual(data["trigger_tier"], "manual")
        self.assertEqual(data["chain_depth"], 0)
        pointer = (self.root / "ACTIVE_TASK.md").read_text(encoding="utf-8")
        self.assertIn("Latest handoff:", pointer)
        self.assertIn(path.name, pointer)

    def test_second_write_chains_to_first(self):
        first = write_handoff(self.root)
        second = write_handoff(self.root)
        h = load_handoff(second)
        self.assertEqual(h.meta["chain_depth"], 1)
        self.assertTrue(str(h.meta["parent_handoff"]).endswith(first.name))
        chain = resolve_chain(h)
        self.assertEqual([c.path for c in chain], [second, first])

    def test_validate_ok_and_broken(self):
        path = write_handoff(self.root)
        self.assertEqual(validate_handoff(load_handoff(path)), [])
        h = load_handoff(path)
        h.meta.pop("task")
        errors = validate_handoff(h)
        self.assertTrue(any("task" in e for e in errors), errors)

    def test_validate_rejects_bad_tier(self):
        path = write_handoff(self.root)
        h = load_handoff(path)
        h.meta["trigger_tier"] = "bogus"
        self.assertTrue(any("trigger_tier" in e for e in validate_handoff(h)))

    def test_validate_preserves_leading_zero_numeric_sha(self):
        path = write_handoff(self.root)
        sidecar_path = path.with_suffix(".json")
        raw_md = path.read_text(encoding="utf-8")
        sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
        old_head = sidecar["head"]
        old_dirty = sidecar["dirty_snapshot_sha"]
        sidecar["head"] = "0123456"
        sidecar["dirty_snapshot_sha"] = "0000789"
        sidecar_path.write_text(json.dumps(sidecar), encoding="utf-8")
        raw_md = raw_md.replace(f"head: {old_head}", "head: 0123456", 1)
        raw_md = raw_md.replace(
            f"dirty_snapshot_sha: {old_dirty}", "dirty_snapshot_sha: 0000789", 1
        )
        path.write_text(raw_md, encoding="utf-8")
        loaded = load_handoff(path)
        self.assertEqual(loaded.meta["head"], "0123456")
        self.assertEqual(loaded.meta["dirty_snapshot_sha"], "0000789")
        self.assertEqual(validate_handoff(loaded), [])


class TestVerify(HandoffCase):
    def test_verify_ok_immediately_then_dirty_detected(self):
        path = write_handoff(self.root)
        h = load_handoff(path)
        report = verify_against_disk(h, self.root)
        self.assertTrue(report.ok, report.issues)
        (self.root / "ACTIVE_TASK.md").write_text(
            (self.root / "ACTIVE_TASK.md").read_text(encoding="utf-8") + "\ndrift\n",
            encoding="utf-8",
        )
        # ACTIVE_TASK.md is excluded from snapshot; use a tracked code file instead
        (self.root / "code.py").write_text("x=1\n", encoding="utf-8")
        report2 = verify_against_disk(h, self.root)
        self.assertFalse(report2.ok)
        self.assertTrue(any("dirty" in i.lower() for i in report2.issues), report2.issues)


class TestChainErrors(HandoffCase):
    def test_missing_parent_raises(self):
        path = write_handoff(self.root)
        h = load_handoff(path)
        h.meta["parent_handoff"] = str(self.root / ".orchestra" / "handoffs" / "nope.md")
        with self.assertRaises(HandoffError):
            resolve_chain(h)

    def test_cycle_raises(self):
        first = write_handoff(self.root)
        second = write_handoff(self.root)
        h2 = load_handoff(second)
        h2.meta["parent_handoff"] = str(first)
        # rewrite first to point back at second (cycle)
        text = first.read_text(encoding="utf-8")
        text = text.replace("parent_handoff: null", f"parent_handoff: {second}")
        first.write_text(text, encoding="utf-8")
        with self.assertRaises(HandoffError):
            resolve_chain(load_handoff(first))


class TestResumeContext(HandoffCase):
    def test_manifest_contains_handoff_as_l3(self):
        path = write_handoff(self.root)
        h = load_handoff(path)
        manifest = build_resume_context(h, self.root)
        l3 = [it for it in manifest.items if it.layer == "L3"]
        self.assertTrue(any(path.name in it.path for it in l3))


class TestCliVerbs(HandoffCase):
    def test_handoff_then_resume_round_trip(self):
        cli = OrchestraCLI(workspace_root=self.root)
        self.assertEqual(cli.run(["handoff"]), 0)
        files = sorted((self.root / ".orchestra" / "handoffs").glob("*.md"))
        self.assertEqual(len(files), 1)
        self.assertEqual(cli.run(["resume", str(files[0])]), 0)

    def test_resume_after_drift_returns_1(self):
        cli = OrchestraCLI(workspace_root=self.root)
        self.assertEqual(cli.run(["handoff"]), 0)
        f = sorted((self.root / ".orchestra" / "handoffs").glob("*.md"))[0]
        (self.root / "code.py").write_text("x=1\n", encoding="utf-8")
        self.assertEqual(cli.run(["resume", str(f)]), 1)

    def test_resume_missing_file_returns_2(self):
        cli = OrchestraCLI(workspace_root=self.root)
        self.assertEqual(cli.run(["resume", str(self.root / "nope.md")]), 2)

    def test_dirty_sha_stable_across_handoff_files(self):
        before = dirty_snapshot_sha(self.root)
        write_handoff(self.root)
        after = dirty_snapshot_sha(self.root)
        self.assertEqual(before, after)


class TestLedger(HandoffCase):
    def test_write_handoff_appends_ledger_rows(self):
        from orchestra.context.handoff import ledger_summary

        write_handoff(self.root)
        write_handoff(self.root)
        ledger = self.root / ".orchestra" / "handoffs" / "ledger.jsonl"
        self.assertTrue(ledger.is_file())
        rows = [json.loads(l) for l in ledger.read_text(encoding="utf-8").splitlines() if l.strip()]
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["kind"], "handoff_written")
        self.assertEqual(rows[1]["chain_depth"], 1)
        summary = ledger_summary(self.root)
        self.assertEqual(summary["rows"], 2)
        self.assertEqual(summary["by_model"]["unknown (cli)"]["handoffs"], 2)


if __name__ == "__main__":
    unittest.main()

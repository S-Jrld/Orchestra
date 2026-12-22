"""Phase 7: Karpathy LLM Wiki operations (ingest/index/log/lint)."""

import tempfile
import unittest
from pathlib import Path

import importlib.util

ROOT = Path(__file__).resolve().parent.parent.parent
_spec = importlib.util.spec_from_file_location(
    "wiki_ops", ROOT / ".agents" / "scripts" / "wiki_ops.py"
)
wiki_ops = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(wiki_ops)


class TestWikiOps(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "raw").mkdir()
        (self.root / "raw" / "note.md").write_text(
            "# My Note\n\nImportant knowledge about databases.\n", encoding="utf-8"
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_ingest_creates_page_index_and_log(self):
        page = wiki_ops.ingest(self.root, "raw/note.md", date="2026-12-22")
        self.assertTrue(page.is_file())
        self.assertIn("databases", page.read_text(encoding="utf-8"))
        index = (self.root / "wiki" / "index.md").read_text(encoding="utf-8")
        self.assertIn(page.name, index)
        log = (self.root / "wiki" / "log.md").read_text(encoding="utf-8")
        self.assertIn("## [2026-12-22] ingest | My Note", log)

    def test_ingest_never_modifies_source(self):
        src = self.root / "raw" / "note.md"
        before = src.read_text(encoding="utf-8")
        wiki_ops.ingest(self.root, "raw/note.md", date="2026-12-22")
        self.assertEqual(src.read_text(encoding="utf-8"), before)

    def test_reingest_same_day_no_duplicate_section(self):
        wiki_ops.ingest(self.root, "raw/note.md", date="2026-12-22")
        wiki_ops.ingest(self.root, "raw/note.md", date="2026-12-22")
        log = (self.root / "wiki" / "log.md").read_text(encoding="utf-8")
        self.assertEqual(log.count("ingest | My Note"), 1)

    def test_ingest_rejects_wiki_source(self):
        wiki_ops.ingest(self.root, "raw/note.md", date="2026-12-22")
        with self.assertRaises(ValueError):
            wiki_ops.ingest(self.root, "wiki/note.md", date="2026-12-22")

    def test_lint_clean_after_ingest(self):
        wiki_ops.ingest(self.root, "raw/note.md", date="2026-12-22")
        self.assertEqual(wiki_ops.lint_wiki(self.root), [])

    def test_lint_finds_broken_link_and_orphan(self):
        wiki_ops.ingest(self.root, "raw/note.md", date="2026-12-22")
        orphan = self.root / "wiki" / "orphan.md"
        orphan.write_text("# Orphan\n\n[missing](missing-page.md)\n", encoding="utf-8")
        findings = wiki_ops.lint_wiki(self.root)
        joined = "\n".join(findings)
        self.assertIn("broken link", joined)
        self.assertIn("orphan", joined)
        self.assertIn("missing from index", joined)


if __name__ == "__main__":
    unittest.main()

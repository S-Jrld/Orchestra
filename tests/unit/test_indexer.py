"""Unit tests for KnowledgeIndexer."""

import tempfile
from pathlib import Path
import unittest

from orchestra.context.indexer import KnowledgeIndexer, DocumentSection


class TestKnowledgeIndexer(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp_dir.name)

        # Create sample markdown documents
        self.doc1 = self.root / "docs" / "auth.md"
        self.doc1.parent.mkdir(parents=True, exist_ok=True)
        self.doc1.write_text(
            """# Authentication Service

Overview of authentication policies and JWT handling.

## JWT Validation

JWT tokens must use RS256 algorithm with 15-minute expiration.
Tags: #security #auth

### Token Refresh Rules

Refresh tokens expire after 7 days.
Rotate refresh token on every usage.

## Password Policy

Passwords must have at least 12 characters, uppercase, lowercase, and symbols.
""",
            encoding="utf-8",
        )

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_indexing_extracts_sections(self):
        indexer = KnowledgeIndexer(cache_dir=self.root / ".cache")
        sections = indexer.index_file(self.doc1)

        self.assertGreaterEqual(len(sections), 3)

        headings = [s.heading for s in sections]
        self.assertIn("Authentication Service", headings)
        self.assertIn("JWT Validation", headings)
        self.assertIn("Token Refresh Rules", headings)
        self.assertIn("Password Policy", headings)

        jwt_sec = next(s for s in sections if s.heading == "JWT Validation")
        self.assertEqual(jwt_sec.level, 2)
        self.assertIn("RS256", jwt_sec.content)
        self.assertIn("security", jwt_sec.tags)
        self.assertTrue(jwt_sec.content_hash)
        self.assertGreater(jwt_sec.token_count, 0)

    def test_incremental_indexing_cache(self):
        cache_dir = self.root / ".cache"
        indexer1 = KnowledgeIndexer(cache_dir=cache_dir)
        sections1 = indexer1.index_file(self.doc1)

        # Re-index without modifications: should load from cache
        indexer2 = KnowledgeIndexer(cache_dir=cache_dir)
        sections2 = indexer2.index_file(self.doc1)

        self.assertEqual(len(sections1), len(sections2))
        self.assertEqual(sections1[0].content_hash, sections2[0].content_hash)

        # Modify file and verify hash updates
        self.doc1.write_text("# Authentication Service\n\nUpdated overview.", encoding="utf-8")
        indexer3 = KnowledgeIndexer(cache_dir=cache_dir)
        sections3 = indexer3.index_file(self.doc1)
        self.assertNotEqual(sections1[0].content_hash, sections3[0].content_hash)


if __name__ == "__main__":
    unittest.main()

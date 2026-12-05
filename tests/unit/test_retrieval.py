"""Unit tests for KnowledgeRetriever and BM25 search."""

import tempfile
from pathlib import Path
import unittest

from orchestra.context.indexer import KnowledgeIndexer
from orchestra.context.retrieval import KnowledgeRetriever


class TestKnowledgeRetriever(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp_dir.name)

        doc1 = self.root / "auth.md"
        doc1.write_text(
            """# Authentication
Overview of identity management.

## JWT Secret Rotation
The secret rotation mechanism occurs daily at midnight UTC.
Uses RS256 asymmetric keys.

## Password Hashing
Argon2id is used for all password hashes.
""",
            encoding="utf-8",
        )

        doc2 = self.root / "database.md"
        doc2.write_text(
            """# Database Architecture
PostgreSQL schema and connection pooling.

## Connection Pool
Uses PgBouncer with maximum 50 pool connections.
""",
            encoding="utf-8",
        )

        self.indexer = KnowledgeIndexer(cache_dir=self.root / ".cache")
        self.sections = self.indexer.index_directory(self.root)
        self.retriever = KnowledgeRetriever(self.sections)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_exact_heading_lookup(self):
        results = self.retriever.retrieve(query="JWT Secret Rotation", max_results=3)
        self.assertTrue(len(results) > 0)
        top = results[0]
        self.assertEqual(top.section.heading, "JWT Secret Rotation")
        self.assertIn("midnight UTC", top.section.content)

    def test_bm25_keyword_ranking(self):
        results = self.retriever.retrieve(query="PgBouncer connection pooling", max_results=3)
        self.assertTrue(len(results) > 0)
        top = results[0]
        self.assertEqual(top.section.heading, "Connection Pool")
        self.assertIn("PgBouncer", top.section.content)

    def test_role_filtering(self):
        # When querying for passwords, shouldn't return database connection pool
        results = self.retriever.retrieve(query="argon2id password", max_results=2)
        headings = [r.section.heading for r in results]
        self.assertIn("Password Hashing", headings)
        self.assertNotIn("Connection Pool", headings)


if __name__ == "__main__":
    unittest.main()

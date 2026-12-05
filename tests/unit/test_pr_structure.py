"""Unit tests for RepositoryStructureInspector and standard practice enforcement."""

import tempfile
import unittest
from pathlib import Path

from orchestra.pr.models import (
    ChangedFile,
    FindingCategory,
    PRMetadata,
)
from orchestra.pr.structure import RepositoryStructureInspector


class TestRepositoryStructureInspector(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.workspace = Path(self.temp_dir.name)
        self.inspector = RepositoryStructureInspector(self.workspace)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_root_pollution_and_duplicate_detected_as_blocker(self):
        # Create Backend directory in workspace to simulate monorepo
        (self.workspace / "Backend" / "app").mkdir(parents=True)

        files = [
            ChangedFile(path="app/services/matching/matcher.py", status="added", patch="+class Matcher: pass\n"),
            ChangedFile(path="Backend/app/services/matching/matcher.py", status="added", patch="+class Matcher: pass\n"),
        ]
        meta = PRMetadata(
            number=1,
            title="feat: add matcher",
            body="Adds matcher",
            author="dev",
            base_ref="main",
            head_ref="feat",
        )

        findings = self.inspector.inspect(meta, files)
        blockers = [f for f in findings if f.category == FindingCategory.BLOCKER]
        self.assertTrue(len(blockers) >= 1)
        self.assertTrue(any("root directory pollution" in b.principle_rationale.lower() for b in blockers))

    def test_phantom_alembic_in_sql_repo_detected_as_blocker(self):
        # Simulate DB/migrations/*.sql existing in workspace
        db_mig = self.workspace / "DB" / "migrations"
        db_mig.mkdir(parents=True)
        (db_mig / "000001_init.sql").write_text("CREATE TABLE users (id UUID);")

        files = [
            ChangedFile(
                path="alembic/versions/xxxx_add_column.py",
                status="added",
                patch="from alembic import op\ndef upgrade(): pass\n",
            )
        ]
        meta = PRMetadata(
            number=2,
            title="feat: alembic migration",
            body="Adds migration",
            author="dev",
            base_ref="main",
            head_ref="feat",
        )

        findings = self.inspector.inspect(meta, files)
        blockers = [f for f in findings if f.category == FindingCategory.BLOCKER]
        self.assertTrue(any("phantom migration framework" in b.principle_rationale.lower() for b in blockers))

    def test_placeholder_migration_filename_detected_as_major(self):
        files = [
            ChangedFile(
                path="DB/migrations/xxxx_add_seed.sql",
                status="added",
                patch="ALTER TABLE foo ADD COLUMN bar INT;\n",
            )
        ]
        meta = PRMetadata(
            number=3,
            title="feat: add seed",
            body="Add seed",
            author="dev",
            base_ref="main",
            head_ref="feat",
        )

        findings = self.inspector.inspect(meta, files)
        majors = [f for f in findings if f.category == FindingCategory.MAJOR]
        self.assertTrue(any("placeholder filename" in m.principle_rationale.lower() for m in majors))

    def test_redundant_sql_ddl_detected_as_major(self):
        patch = (
            "CREATE TABLE IF NOT EXISTS matching_runs (\n"
            "    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),\n"
            "    random_seed INTEGER NOT NULL DEFAULT 42,\n"
            "    algorithm_method VARCHAR(100) NOT NULL DEFAULT 'OVERLAP'\n"
            ");\n"
            "ALTER TABLE matching_runs ADD COLUMN IF NOT EXISTS random_seed INTEGER NOT NULL DEFAULT 42;\n"
        )
        files = [ChangedFile(path="DB/migrations/000050_matching.up.sql", status="added", patch=patch)]
        meta = PRMetadata(
            number=4,
            title="feat: matching",
            body="Adds matching table",
            author="dev",
            base_ref="main",
            head_ref="feat",
        )

        findings = self.inspector.inspect(meta, files)
        majors = [f for f in findings if f.category == FindingCategory.MAJOR]
        self.assertTrue(any("redundant ddl" in m.principle_rationale.lower() for m in majors))

    def test_schema_uuid_divergence_detected_as_major(self):
        # Canonical schema with gen_random_uuid
        schema_dir = self.workspace / "DB" / "schemas"
        schema_dir.mkdir(parents=True)
        (schema_dir / "schema.sql").write_text(
            "CREATE TABLE a (id UUID DEFAULT gen_random_uuid());\n"
            "CREATE TABLE b (id UUID DEFAULT gen_random_uuid());\n"
            "CREATE TABLE c (id UUID DEFAULT gen_random_uuid());\n"
            "CREATE TABLE d (id UUID DEFAULT gen_random_uuid());\n"
        )

        patch = "CREATE TABLE new_table (id UUID PRIMARY KEY DEFAULT uuid_generate_v4());\n"
        files = [ChangedFile(path="DB/migrations/000051_table.up.sql", status="added", patch=patch)]
        meta = PRMetadata(
            number=5,
            title="feat: table",
            body="Table",
            author="dev",
            base_ref="main",
            head_ref="feat",
        )

        findings = self.inspector.inspect(meta, files)
        majors = [f for f in findings if f.category == FindingCategory.MAJOR]
        self.assertTrue(any("schema divergence" in m.principle_rationale.lower() for m in majors))

    def test_orm_init_override_and_lifecycle_default_detected_as_major(self):
        patch = (
            "class MatchingRun(Base):\n"
            "    __tablename__ = 'matching_runs'\n"
            "    status = Column(String(50), default='completed')\n"
            "    def __init__(self, **kwargs):\n"
            "        kwargs.setdefault('status', 'completed')\n"
            "        super().__init__(**kwargs)\n"
        )
        files = [ChangedFile(path="Backend/app/models/matching.py", status="added", patch=patch)]
        meta = PRMetadata(
            number=6,
            title="feat: models",
            body="Models",
            author="dev",
            base_ref="main",
            head_ref="feat",
        )

        findings = self.inspector.inspect(meta, files)
        majors = [f for f in findings if f.category == FindingCategory.MAJOR]
        self.assertTrue(any("sqlalchemy declarative anti-pattern" in m.principle_rationale.lower() for m in majors))
        self.assertTrue(any("semantic lifecycle bug" in m.principle_rationale.lower() for m in majors))

    def test_iterable_str_string_iteration_hazard_detected_as_major(self):
        patch = (
            "def normalize_keywords(keywords: Iterable[str] | None) -> set[str]:\n"
            "    cleaned = set()\n"
            "    for kw in keywords:\n"
            "        cleaned.add(kw.strip().lower())\n"
            "    return cleaned\n"
        )
        files = [ChangedFile(path="Backend/app/services/matcher.py", status="added", patch=patch)]
        meta = PRMetadata(
            number=7,
            title="feat: normalize",
            body="Normalize",
            author="dev",
            base_ref="main",
            head_ref="feat",
        )

        findings = self.inspector.inspect(meta, files)
        majors = [f for f in findings if f.category == FindingCategory.MAJOR]
        self.assertTrue(any("string iteration hazard" in m.principle_rationale.lower() for m in majors))

    def test_loose_duck_typing_silent_failure_detected_as_major(self):
        patch = (
            "def _extract_score(item):\n"
            "    keys_to_check = ['score', 'matching_score', 'combined_score', 'similarity_score', 'tfidf_score']\n"
            "    for k in keys_to_check:\n"
            "        if k in item:\n"
            "            return float(item[k])\n"
            "    return 0.0\n"
        )
        files = [ChangedFile(path="Backend/app/services/matcher.py", status="added", patch=patch)]
        meta = PRMetadata(
            number=8,
            title="feat: extract",
            body="Extract",
            author="dev",
            base_ref="main",
            head_ref="feat",
        )

        findings = self.inspector.inspect(meta, files)
        majors = [f for f in findings if f.category == FindingCategory.MAJOR]
        self.assertTrue(any("loose duck-typing" in m.principle_rationale.lower() for m in majors))

    def test_unclosed_quote_and_narrative_sync_detected(self):
        files = [ChangedFile(path="DB/migrations/000050_add_seed.sql", status="added", patch="-- SQL\n")]
        meta = PRMetadata(
            number=9,
            title='"feat(nlp): unclosed title quote',
            body="- Add migration 000044 and MatchingRun model with random_seed",
            author="dev",
            base_ref="main",
            head_ref="feat",
        )

        findings = self.inspector.inspect(meta, files)
        nits = [f for f in findings if f.category == FindingCategory.NIT]
        minors = [f for f in findings if f.category == FindingCategory.MINOR]

        self.assertTrue(any("unclosed quote in pr title" in n.principle_rationale.lower() for n in nits))
        self.assertTrue(any("description mentions migration" in m.principle_rationale.lower() for m in minors))

    def test_disconnected_class_detected_as_minor(self):
        files = [
            ChangedFile(
                path="Backend/app/services/matching/overlap_matcher.py",
                status="added",
                patch="+class OverlapMatcher:\n+    def compute(self): return 1.0\n",
            ),
            ChangedFile(
                path="Backend/tests/unit/test_overlap_matcher.py",
                status="added",
                patch="+from app.services.matching.overlap_matcher import OverlapMatcher\n",
            ),
        ]
        meta = PRMetadata(
            number=10,
            title="feat: overlap matcher",
            body="Adds overlap matcher",
            author="dev",
            base_ref="main",
            head_ref="feat",
        )

        findings = self.inspector.inspect(meta, files)
        minors = [f for f in findings if f.category == FindingCategory.MINOR]
        self.assertTrue(any("disconnected implementation" in m.principle_rationale.lower() for m in minors))


if __name__ == "__main__":
    unittest.main()

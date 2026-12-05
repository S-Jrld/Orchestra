"""Repository structure, architectural baseline, and conventions inspector for PR evaluation."""

from __future__ import annotations

import contextlib
import re
from pathlib import Path

from orchestra.pr.models import (
    ChangedFile,
    FindingCategory,
    FindingSeverity,
    PRMetadata,
    ReviewFinding,
)


class RepositoryStructureInspector:
    """
    Analyzes repository baseline structure and enforces consistent conventions across:
    1. Monorepo directory hierarchy and duplicate file placement.
    2. Migration framework alignment and schema DDL hygiene.
    3. ORM model architectural patterns and lifecycle defaults.
    4. Defensive typing hazards and silent degradation anti-patterns.
    5. PR metadata and narrative synchronization.
    6. Disconnected / dead code detection for newly introduced components.
    """

    PLACEHOLDER_MIGRATION_PATTERN = re.compile(r"""(?:^|/)(?:xxxx|0000|tmp|template)_.*?\.(?:py|sql)$""", re.IGNORECASE)

    def __init__(self, workspace_root: Path | None = None):
        self.workspace_root = (workspace_root or Path.cwd()).resolve()

    def inspect(
        self,
        metadata: PRMetadata,
        changed_files: list[ChangedFile],
    ) -> list[ReviewFinding]:
        """Runs the complete suite of repository structure and standard practices checks."""
        findings: list[ReviewFinding] = []

        findings.extend(self.audit_monorepo_hierarchy_and_duplicates(changed_files))
        findings.extend(self.audit_migration_and_schema_standards(changed_files))
        findings.extend(self.audit_orm_and_model_practices(changed_files))
        findings.extend(self.audit_clean_code_and_defensive_hazards(changed_files))
        findings.extend(self.audit_pr_metadata_integrity(metadata, changed_files))
        findings.extend(self.audit_disconnected_code(changed_files))

        return findings

    # -------------------------------------------------------------------------
    # 1. Monorepo Hierarchy & Duplicate Path Auditing
    # -------------------------------------------------------------------------

    def audit_monorepo_hierarchy_and_duplicates(
        self, changed_files: list[ChangedFile]
    ) -> list[ReviewFinding]:
        """Detects root directory pollution and duplicate files committed across root and subfolders."""
        findings: list[ReviewFinding] = []
        if not self.workspace_root.exists():
            return findings

        # Identify existing primary subdirectories in the workspace (e.g. Backend, Frontend, DB, packages, apps)
        existing_subdirs = {
            p.name for p in self.workspace_root.iterdir()
            if p.is_dir() and not p.name.startswith(".") and p.name not in ("vendor", "node_modules", "bin")
        }

        all_changed_paths = {f.path for f in changed_files}

        for file_obj in changed_files:
            if file_obj.is_filtered:
                continue

            parts = Path(file_obj.path).parts
            if not parts:
                continue

            # Check if file was committed directly at the repository root
            if len(parts) > 1:
                top_dir = parts[0]

                # Case A: Root file duplicates a file committed in a known subdirectory
                # e.g. path is "app/services/foo.py" while "Backend/app/services/foo.py" is also present
                for sub in existing_subdirs:
                    target_subproject_file = f"{sub}/{file_obj.path}"
                    if target_subproject_file in all_changed_paths:
                        findings.append(
                            ReviewFinding(
                                category=FindingCategory.BLOCKER,
                                severity=FindingSeverity.CRITICAL,
                                path=file_obj.path,
                                start_line=1,
                                end_line=1,
                                principle_rationale=(
                                    f"[Monorepo Hierarchy] Root directory pollution & duplicate file: "
                                    f"`{file_obj.path}` is committed at root but duplicated in `{target_subproject_file}`. "
                                    f"Delete the root duplicate to preserve directory boundaries."
                                ),
                            )
                        )
                        break

                # Case B: Root directory pollution where established subproject houses that domain
                # e.g., root has "app/..." or "alembic/..." or "tests/..." when "Backend/app" or "Backend/tests" exists
                if top_dir in ("app", "tests", "alembic") and "Backend" in existing_subdirs:
                    backend_counterpart = self.workspace_root / "Backend" / top_dir
                    if (
                        (backend_counterpart.exists() or (self.workspace_root / "Backend" / "app").exists())
                        and not file_obj.path.startswith("Backend/")
                    ):
                        findings.append(
                            ReviewFinding(
                                category=FindingCategory.BLOCKER,
                                severity=FindingSeverity.CRITICAL,
                                path=file_obj.path,
                                start_line=1,
                                end_line=1,
                                principle_rationale=(
                                    f"[Monorepo Hierarchy] Root directory pollution: `{file_obj.path}` placed at "
                                    f"project root. Backend application logic belongs inside `Backend/`."
                                ),
                            )
                        )

        return findings

    # -------------------------------------------------------------------------
    # 2. Migration Framework & Schema Standards
    # -------------------------------------------------------------------------

    def audit_migration_and_schema_standards(
        self, changed_files: list[ChangedFile]
    ) -> list[ReviewFinding]:
        """Detects foreign migration frameworks, placeholder filenames, and redundant DDL."""
        findings: list[ReviewFinding] = []

        # Determine if repository uses raw SQL migrations (e.g. DB/migrations/*.sql or migrations/*.sql)
        has_sql_migrations = False
        db_migration_dir = self.workspace_root / "DB" / "migrations"
        root_migration_dir = self.workspace_root / "migrations"
        if (db_migration_dir.exists() and any(db_migration_dir.glob("*.sql"))) or (
            root_migration_dir.exists() and any(root_migration_dir.glob("*.sql"))
        ):
            has_sql_migrations = True

        # Check if Alembic is configured in the repository
        has_alembic_config = (
            (self.workspace_root / "alembic.ini").exists()
            or (self.workspace_root / "Backend" / "alembic.ini").exists()
        )

        # Baseline schema UUID conventions
        canonical_uuid_gen = self._detect_canonical_uuid_generator()

        for file_obj in changed_files:
            path = file_obj.path
            patch = file_obj.patch or ""

            # Check for placeholder migration filenames (e.g. xxxx_..., 0000_...)
            if self.PLACEHOLDER_MIGRATION_PATTERN.search(path):
                findings.append(
                    ReviewFinding(
                        category=FindingCategory.MAJOR,
                        severity=FindingSeverity.HIGH,
                        path=path,
                        start_line=1,
                        end_line=1,
                        principle_rationale=(
                            f"[Migration Standards] Placeholder filename detected in `{path}`. "
                            f"Replace temporary prefix ('xxxx_') with canonical migration sequence number."
                        ),
                    )
                )

            # Check for foreign Alembic migration files in a SQL-migrated repository
            if ("alembic" in path.lower() or "from alembic import" in patch) and has_sql_migrations and not has_alembic_config:
                findings.append(
                    ReviewFinding(
                        category=FindingCategory.BLOCKER,
                        severity=FindingSeverity.CRITICAL,
                        path=path,
                        start_line=1,
                        end_line=1,
                        principle_rationale=(
                            f"[Migration Architecture] Phantom migration framework: `{path}` introduces Alembic "
                            f"migrations, but repository standardizes on raw SQL migrations in `DB/migrations/` "
                            f"without Alembic tooling or configuration."
                        ),
                    )
                )

            # SQL Migration & Schema inspections
            if path.endswith(".sql"):
                # Check for redundant DDL: CREATE TABLE followed by ALTER TABLE ADD COLUMN for same column
                redundant_findings = self._check_redundant_sql_ddl(path, patch)
                findings.extend(redundant_findings)

                # Check for UUID generator divergence (e.g. uuid_generate_v4 vs gen_random_uuid)
                if canonical_uuid_gen and "uuid_generate_v4()" in patch and canonical_uuid_gen == "gen_random_uuid()":
                    findings.append(
                        ReviewFinding(
                            category=FindingCategory.MAJOR,
                            severity=FindingSeverity.HIGH,
                            path=path,
                            start_line=1,
                            end_line=1,
                            principle_rationale=(
                                f"[Schema Standards] Schema divergence: `{path}` uses `uuid_generate_v4()`, "
                                f"whereas repository canonically standardizes on PostgreSQL built-in `gen_random_uuid()`."
                            ),
                        )
                    )

                # Check down migration: DROP COLUMN right before DROP TABLE
                if path.endswith(".down.sql") and "drop column" in patch.lower() and "drop table" in patch.lower():
                    findings.append(
                        ReviewFinding(
                            category=FindingCategory.NIT,
                            severity=FindingSeverity.LOW,
                            path=path,
                            start_line=1,
                            end_line=1,
                            principle_rationale=(
                                f"[Migration Hygiene] Redundant down migration in `{path}`: "
                                f"Dropping columns immediately before dropping the table is superfluous."
                            ),
                        )
                    )

        return findings

    def _detect_canonical_uuid_generator(self) -> str | None:
        """Detects whether repository standardizes on gen_random_uuid() or uuid_generate_v4()."""
        schema_candidates = [
            self.workspace_root / "DB" / "schemas" / "schema.sql",
            self.workspace_root / "schemas" / "schema.sql",
            self.workspace_root / "schema.sql",
        ]
        for sc in schema_candidates:
            if sc.exists():
                with contextlib.suppress(OSError, UnicodeDecodeError):
                    content = sc.read_text(encoding="utf-8", errors="ignore")
                    gen_count = content.count("gen_random_uuid()")
                    v4_count = content.count("uuid_generate_v4()")
                    if gen_count > v4_count and gen_count >= 3:
                        return "gen_random_uuid()"
                    if v4_count > gen_count and v4_count >= 3:
                        return "uuid_generate_v4()"
        return None

    def _check_redundant_sql_ddl(self, path: str, patch: str) -> list[ReviewFinding]:
        """Flags DDL where ALTER TABLE adds a column that was already declared in CREATE TABLE."""
        findings = []
        # Find CREATE TABLE block
        create_match = re.search(r"""CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(\w+)\s*\((.*?)\);""", patch, re.DOTALL | re.IGNORECASE)
        if not create_match:
            return findings

        table_name = create_match.group(1).lower()
        create_body = create_match.group(2)

        # Extract columns in CREATE TABLE
        created_columns = set()
        for line in create_body.splitlines():
            line_str = line.strip()
            if not line_str or line_str.upper().startswith(("CONSTRAINT", "PRIMARY", "UNIQUE", "FOREIGN", "CHECK")):
                continue
            col_match = re.match(r"""^(\w+)\s+""", line_str)
            if col_match:
                created_columns.add(col_match.group(1).lower())

        # Check ALTER TABLE ADD COLUMN statements
        alter_matches = re.finditer(
            r"""ALTER\s+TABLE\s+(\w+)\s+ADD\s+COLUMN\s+(?:IF\s+NOT\s+EXISTS\s+)?(\w+)""",
            patch,
            re.IGNORECASE,
        )
        for m in alter_matches:
            target_table = m.group(1).lower()
            added_column = m.group(2).lower()
            if target_table == table_name and added_column in created_columns:
                findings.append(
                    ReviewFinding(
                        category=FindingCategory.MAJOR,
                        severity=FindingSeverity.HIGH,
                        path=path,
                        start_line=1,
                        end_line=1,
                        principle_rationale=(
                            f"[SQL DDL Hygiene] Redundant DDL in `{path}`: column `{added_column}` is already "
                            f"defined in `CREATE TABLE {table_name}`. The subsequent `ALTER TABLE ADD COLUMN` is redundant."
                        ),
                    )
                )

        return findings

    # -------------------------------------------------------------------------
    # 3. ORM Model Design & Lifecycle Standards
    # -------------------------------------------------------------------------

    def audit_orm_and_model_practices(self, changed_files: list[ChangedFile]) -> list[ReviewFinding]:
        """Audits SQLAlchemy models for constructor anti-patterns and invalid lifecycle defaults."""
        findings: list[ReviewFinding] = []

        for file_obj in changed_files:
            if not file_obj.path.endswith(".py") or file_obj.is_filtered:
                continue

            patch = file_obj.patch or ""

            # Check for declarative model __init__ override using setdefault
            if "def __init__(self" in patch and "setdefault" in patch:
                findings.append(
                    ReviewFinding(
                        category=FindingCategory.MAJOR,
                        severity=FindingSeverity.HIGH,
                        path=file_obj.path,
                        start_line=1,
                        end_line=1,
                        principle_rationale=(
                            f"[ORM Standards] SQLAlchemy declarative anti-pattern in `{file_obj.path}`: "
                            f"Overriding `__init__` with `kwargs.setdefault(...)` is redundant and interferes with "
                            f"declarative `Column(..., default=...)` configurations."
                        ),
                    )
                )

            # Check for operational run models defaulting to 'completed'
            is_run_model = any(term in file_obj.path.lower() for term in ("matching", "run", "task", "job", "execution"))
            if is_run_model and re.search(r"""status\s*=\s*(?:sa\.)?Column\(.*?default=['"]completed['"]""", patch, re.DOTALL | re.IGNORECASE):
                findings.append(
                    ReviewFinding(
                        category=FindingCategory.MAJOR,
                        severity=FindingSeverity.HIGH,
                        path=file_obj.path,
                        start_line=1,
                        end_line=1,
                        principle_rationale=(
                            f"[Lifecycle State Machine] Semantic lifecycle bug in `{file_obj.path}`: "
                            f"Operational execution record defaults `status` to terminal state `'completed'`. "
                            f"Initial execution status must default to `'pending'` or `'running'`."
                        ),
                    )
                )

        return findings

    # -------------------------------------------------------------------------
    # 4. Clean Code & Defensive Typing Pitfalls
    # -------------------------------------------------------------------------

    def audit_clean_code_and_defensive_hazards(self, changed_files: list[ChangedFile]) -> list[ReviewFinding]:
        """Detects Python Iterable[str] string traps, duck-typing guesswork, and silent failures."""
        findings: list[ReviewFinding] = []

        for file_obj in changed_files:
            if not file_obj.path.endswith(".py") or file_obj.is_filtered:
                continue

            patch = file_obj.patch or ""

            # Python Iterable[str] string iteration hazard
            # If function accepts Iterable[str] and iterates without checking isinstance(x, (str, bytes))
            if (
                re.search(r"""def\s+\w+\([^)]*:\s*Iterable\[str\]""", patch)
                and "for " in patch
                and "isinstance(" not in patch
            ):
                findings.append(
                        ReviewFinding(
                            category=FindingCategory.MAJOR,
                            severity=FindingSeverity.HIGH,
                            path=file_obj.path,
                            start_line=1,
                            end_line=1,
                            principle_rationale=(
                                f"[Defensive Typing] String iteration hazard in `{file_obj.path}`: "
                                f"Function accepts `Iterable[str]` and iterates over it without checking "
                                f"`isinstance(param, (str, bytes))`. In Python, a raw string iterates character-by-character."
                            ),
                        )
                    )

            # Loose duck-typing guesswork & silent degradation
            # Detects checking 4+ arbitrary attribute names with silent fallback return 0.0 or str(item)
            has_attribute_list = re.search(
                r"""(?:keys_to_check|for\s+attr\s+in)\s*=\s*\[[^\]]{40,}\]""",
                patch,
            )
            if has_attribute_list and ("return 0.0" in patch or "return str(item)" in patch):
                findings.append(
                    ReviewFinding(
                        category=FindingCategory.MAJOR,
                        severity=FindingSeverity.HIGH,
                        path=file_obj.path,
                        start_line=1,
                        end_line=1,
                        principle_rationale=(
                            f"[Code Architecture] Loose duck-typing & silent failure anti-pattern in `{file_obj.path}`: "
                            f"Heuristic scanning of multiple arbitrary attribute names masking missing fields. "
                            f"Define an explicit dataclass/Pydantic/Protocol contract and fail fast."
                        ),
                    )
                )

        return findings

    # -------------------------------------------------------------------------
    # 5. PR Metadata & Narrative Synchronization
    # -------------------------------------------------------------------------

    def audit_pr_metadata_integrity(
        self, metadata: PRMetadata, changed_files: list[ChangedFile]
    ) -> list[ReviewFinding]:
        """Audits PR title formatting, unclosed quotes, and description vs diff consistency."""
        findings: list[ReviewFinding] = []

        # 1. Unclosed quote in PR title
        title = (metadata.title or "").strip()
        if (title.startswith('"') and not title.endswith('"')) or (
            title.startswith("'") and not title.endswith("'")
        ):
            findings.append(
                ReviewFinding(
                    category=FindingCategory.NIT,
                    severity=FindingSeverity.LOW,
                    path="pr/title",
                    start_line=1,
                    end_line=1,
                    principle_rationale=(
                        f"[PR Metadata Hygiene] Unclosed quote in PR title: `{title}`. "
                        f"Remove leading stray quote or close the quote string."
                    ),
                )
            )

        # 2. Migration number referenced in description vs changed files
        body = metadata.body or ""
        mentioned_migrations = set(re.findall(r"""migration\s+([0-9]{3,6})""", body, re.IGNORECASE))
        if mentioned_migrations:
            actual_migration_numbers = set()
            for f in changed_files:
                match = re.search(r"""(?:^|/)([0-9]{3,6})_.*?\.sql""", f.path)
                if match:
                    actual_migration_numbers.add(match.group(1))

            if actual_migration_numbers:
                mismatched = mentioned_migrations - actual_migration_numbers
                if mismatched:
                    mismatched_str = ", ".join(sorted(mismatched))
                    actual_str = ", ".join(sorted(actual_migration_numbers))
                    findings.append(
                        ReviewFinding(
                            category=FindingCategory.MINOR,
                            severity=FindingSeverity.MEDIUM,
                            path="pr/description",
                            start_line=1,
                            end_line=1,
                            principle_rationale=(
                                f"[PR Narrative Sync] Description mentions migration ({mismatched_str}), "
                                f"but actual diff contains migration ({actual_str}). Synchronize PR description."
                            ),
                        )
                    )

        return findings

    # -------------------------------------------------------------------------
    # 6. Disconnected / Dead Code Detection
    # -------------------------------------------------------------------------

    def audit_disconnected_code(self, changed_files: list[ChangedFile]) -> list[ReviewFinding]:
        """Detects newly introduced classes in non-test files that are not referenced anywhere."""
        findings: list[ReviewFinding] = []

        # Find classes added in new non-test files
        newly_added_classes: list[tuple[str, str]] = []  # (class_name, file_path)

        for file_obj in changed_files:
            if file_obj.status != "added" or file_obj.is_filtered:
                continue
            path = file_obj.path
            if "test" in path.lower() or not path.endswith((".py", ".ts", ".js")):
                continue

            patch = file_obj.patch or ""
            class_matches = re.findall(r"""\+class\s+([A-Z]\w+)""", patch)
            for cname in class_matches:
                newly_added_classes.append((cname, path))

        if not newly_added_classes:
            return findings

        # Check references across all changed files (excluding the file itself and its tests)
        for cname, def_path in newly_added_classes:
            is_referenced = False
            for f in changed_files:
                if f.path == def_path or "test" in f.path.lower():
                    continue
                if f.patch and cname in f.patch:
                    is_referenced = True
                    break

            if not is_referenced and self.workspace_root.exists():
                # Check workspace files if available
                # (Look for imports of cname in the workspace)
                with contextlib.suppress(OSError, UnicodeDecodeError):
                    for src_file in self.workspace_root.glob("**/*.py"):
                        if def_path in str(src_file) or "test" in str(src_file):
                            continue
                        text = src_file.read_text(encoding="utf-8", errors="ignore")
                        if cname in text:
                            is_referenced = True
                            break

            if not is_referenced:
                findings.append(
                    ReviewFinding(
                        category=FindingCategory.MINOR,
                        severity=FindingSeverity.MEDIUM,
                        path=def_path,
                        start_line=1,
                        end_line=1,
                        principle_rationale=(
                            f"[Architecture / Dead Code] Disconnected implementation: newly defined class `{cname}` "
                            f"in `{def_path}` is not referenced or imported by any service or production caller. "
                            f"Wire component into active pipeline or endpoints."
                        ),
                    )
                )

        return findings

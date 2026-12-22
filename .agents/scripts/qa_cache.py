#!/usr/bin/env python3
"""
ask-vault: Local knowledge retrieval, note navigator, and episodic Q&A recall CLI.
Backed by SQLite FTS5 + WAL at .agents/runtime/qa_cache.db.
"""

import argparse
import json
import os
import re
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import wiki_ops  # noqa: E402

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
RUNTIME_DIR = ROOT_DIR / ".agents" / "runtime"
DB_PATH = RUNTIME_DIR / "qa_cache.db"

RESTRICTED_DIRS = {
    "00 Inbox",
    "08 Meetings",
    "10 Compliance and Budget",
    "12 Defense",
    "Archive",
    ".git",
    "node_modules",
    "venv",
    ".venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
}

TRANSCRIPT_ROOTS = [
    Path.home() / ".gemini" / "antigravity-cli" / "brain",
    Path.home() / ".claude" / "projects",
]


def get_conn() -> sqlite3.Connection:
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS sessions (
            id TEXT PRIMARY KEY,
            path TEXT NOT NULL,
            last_mtime REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS qa_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            question TEXT NOT NULL,
            answer TEXT NOT NULL,
            FOREIGN KEY(session_id) REFERENCES sessions(id) ON DELETE CASCADE
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS qa_fts USING fts5(
            question, answer, content='qa_entries', content_rowid='id'
        );

        CREATE TRIGGER IF NOT EXISTS qa_ai AFTER INSERT ON qa_entries BEGIN
            INSERT INTO qa_fts(rowid, question, answer) VALUES (new.id, new.question, new.answer);
        END;
        CREATE TRIGGER IF NOT EXISTS qa_ad AFTER DELETE ON qa_entries BEGIN
            INSERT INTO qa_fts(qa_fts, rowid, question, answer) VALUES ('delete', old.id, old.question, old.answer);
        END;

        CREATE TABLE IF NOT EXISTS vault_notes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            path TEXT UNIQUE NOT NULL,
            title TEXT NOT NULL,
            tags TEXT NOT NULL,
            headings TEXT NOT NULL,
            last_mtime REAL NOT NULL
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(
            path, title, tags, headings, content='vault_notes', content_rowid='id'
        );

        CREATE TRIGGER IF NOT EXISTS notes_ai AFTER INSERT ON vault_notes BEGIN
            INSERT INTO notes_fts(rowid, path, title, tags, headings)
            VALUES (new.id, new.path, new.title, new.tags, new.headings);
        END;
        CREATE TRIGGER IF NOT EXISTS notes_ad AFTER DELETE ON vault_notes BEGIN
            INSERT INTO notes_fts(notes_fts, rowid, path, title, tags, headings)
            VALUES ('delete', old.id, old.path, old.title, old.tags, old.headings);
        END;

        CREATE TABLE IF NOT EXISTS vault_chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            path TEXT NOT NULL,
            note_title TEXT NOT NULL,
            heading TEXT NOT NULL,
            content TEXT NOT NULL,
            tags TEXT NOT NULL,
            last_mtime REAL NOT NULL
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
            path, note_title, heading, content, tags, content='vault_chunks', content_rowid='id'
        );

        CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON vault_chunks BEGIN
            INSERT INTO chunks_fts(rowid, path, note_title, heading, content, tags)
            VALUES (new.id, new.path, new.note_title, new.heading, new.content, new.tags);
        END;
        CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON vault_chunks BEGIN
            INSERT INTO chunks_fts(chunks_fts, rowid, path, note_title, heading, content, tags)
            VALUES ('delete', old.id, old.path, old.note_title, old.heading, old.content, old.tags);
        END;

        CREATE TABLE IF NOT EXISTS vault_glossary (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            term TEXT NOT NULL,
            category TEXT NOT NULL,
            meaning TEXT NOT NULL,
            purpose_or_source TEXT NOT NULL
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS glossary_fts USING fts5(
            term, category, meaning, purpose_or_source, content='vault_glossary', content_rowid='id'
        );

        CREATE TRIGGER IF NOT EXISTS glossary_ai AFTER INSERT ON vault_glossary BEGIN
            INSERT INTO glossary_fts(rowid, term, category, meaning, purpose_or_source)
            VALUES (new.id, new.term, new.category, new.meaning, new.purpose_or_source);
        END;
        CREATE TRIGGER IF NOT EXISTS glossary_ad AFTER DELETE ON vault_glossary BEGIN
            INSERT INTO glossary_fts(glossary_fts, rowid, term, category, meaning, purpose_or_source)
            VALUES ('delete', old.id, old.term, old.category, old.meaning, old.purpose_or_source);
        END;
        """
    )
    conn.commit()


def is_restricted(path: Path) -> bool:
    return any(part in RESTRICTED_DIRS for part in path.parts)


def parse_frontmatter(text: str) -> tuple[str, str]:
    title = ""
    tags = ""
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) >= 3:
            fm = parts[1]
            m_title = re.search(r"^title:\s*(.+)$", fm, re.MULTILINE)
            if m_title:
                title = m_title.group(1).strip().strip("\"'")
            m_tags = re.search(r"^tags:\s*(.+)$", fm, re.MULTILINE)
            if m_tags:
                tags = m_tags.group(1).strip()
    return title, tags


def chunk_markdown(text: str) -> list[tuple[str, str]]:
    chunks: list[tuple[str, str]] = []
    current_heading = "Overview"
    buf: list[str] = []
    for line in text.splitlines():
        if re.match(r"^#{1,3}\s+", line):
            if buf:
                body = "\n".join(buf).strip()
                if body:
                    chunks.append((current_heading, body))
                buf = []
            current_heading = re.sub(r"^#{1,3}\s+", "", line).strip()
        else:
            buf.append(line)
    if buf:
        body = "\n".join(buf).strip()
        if body:
            chunks.append((current_heading, body))
    return chunks


def sync_markdown(conn: sqlite3.Connection, force: bool = False) -> None:
    existing = {
        row["path"]: row["last_mtime"]
        for row in conn.execute("SELECT path, last_mtime FROM vault_notes")
    }
    seen_paths: set[str] = set()

    for md_path in ROOT_DIR.rglob("*.md"):
        rel = md_path.relative_to(ROOT_DIR)
        if is_restricted(rel):
            continue
        rel_str = rel.as_posix()
        seen_paths.add(rel_str)
        mtime = md_path.stat().st_mtime
        if not force and rel_str in existing and abs(existing[rel_str] - mtime) < 1e-6:
            continue

        try:
            text = md_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue

        title, tags = parse_frontmatter(text)
        if not title:
            m_h1 = re.search(r"^#\s+(.+)$", text, re.MULTILINE)
            title = m_h1.group(1).strip() if m_h1 else md_path.stem

        headings = [
            re.sub(r"^#{1,3}\s+", "", h).strip()
            for h in re.findall(r"^#{1,3}\s+.+$", text, re.MULTILINE)
        ]

        conn.execute("DELETE FROM vault_notes WHERE path = ?", (rel_str,))
        conn.execute("DELETE FROM vault_chunks WHERE path = ?", (rel_str,))

        conn.execute(
            "INSERT INTO vault_notes (path, title, tags, headings, last_mtime) VALUES (?, ?, ?, ?, ?)",
            (rel_str, title, tags, " | ".join(headings[:20]), mtime),
        )

        for heading, body in chunk_markdown(text):
            conn.execute(
                "INSERT INTO vault_chunks (path, note_title, heading, content, tags, last_mtime) VALUES (?, ?, ?, ?, ?, ?)",
                (rel_str, title, heading, body, tags, mtime),
            )

        if md_path.name == "SNUHI_Definition_of_Terms.md":
            sync_glossary(conn, text)

    for stale in set(existing.keys()) - seen_paths:
        conn.execute("DELETE FROM vault_notes WHERE path = ?", (stale,))
        conn.execute("DELETE FROM vault_chunks WHERE path = ?", (stale,))

    conn.commit()


def sync_glossary(conn: sqlite3.Connection, text: str) -> None:
    conn.execute("DELETE FROM vault_glossary")
    for line in text.splitlines():
        if line.startswith("|") and not line.startswith("| Term") and not line.startswith("|---"):
            cols = [c.strip() for c in line.strip("|").split("|")]
            if len(cols) >= 3 and cols[0]:
                term = cols[0]
                category = cols[1] if len(cols) > 1 else ""
                meaning = cols[2] if len(cols) > 2 else ""
                source = cols[3] if len(cols) > 3 else ""
                conn.execute(
                    "INSERT INTO vault_glossary (term, category, meaning, purpose_or_source) VALUES (?, ?, ?, ?)",
                    (term, category, meaning, source),
                )


def _extract_role_content(obj: dict) -> tuple[str, str]:
    role = obj.get("role") or obj.get("type") or ""
    content = obj.get("content", "")
    if not content and isinstance(obj.get("message"), dict):
        msg = obj["message"]
        role = role or msg.get("role", "")
        content = msg.get("content", "")
    if isinstance(content, list):
        content = " ".join(
            str(c.get("text", "") or c.get("content", ""))
            for c in content
            if isinstance(c, dict)
        )
    elif isinstance(content, dict):
        content = str(content.get("text", "") or content.get("content", ""))
    if not content and isinstance(obj.get("parts"), list):
        content = " ".join(
            str(p.get("text", "")) for p in obj["parts"] if isinstance(p, dict)
        )
    return str(role).lower(), str(content).strip()


def sync_transcripts(conn: sqlite3.Connection, force: bool = False) -> None:
    existing = {
        row["id"]: row["last_mtime"]
        for row in conn.execute("SELECT id, last_mtime FROM sessions")
    }
    for root in TRANSCRIPT_ROOTS:
        if not root.exists():
            continue
        for t_path in root.rglob("transcript.jsonl"):
            sess_id = t_path.parent.parent.parent.name
            mtime = t_path.stat().st_mtime
            if not force and sess_id in existing and abs(existing[sess_id] - mtime) < 1e-6:
                continue

            conn.execute("DELETE FROM qa_entries WHERE session_id = ?", (sess_id,))
            conn.execute("DELETE FROM sessions WHERE id = ?", (sess_id,))
            conn.execute(
                "INSERT INTO sessions (id, path, last_mtime) VALUES (?, ?, ?)",
                (sess_id, str(t_path), mtime),
            )

            last_user = ""
            try:
                with t_path.open("r", encoding="utf-8", errors="replace") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            obj = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        role, content = _extract_role_content(obj)
                        if role in ("user", "human") and content:
                            last_user = content[:500]
                        elif role in ("assistant", "model", "ai") and content and last_user:
                            conn.execute(
                                "INSERT INTO qa_entries (session_id, question, answer) VALUES (?, ?, ?)",
                                (sess_id, last_user, content[:1500]),
                            )
                            last_user = ""
            except OSError:
                continue
    conn.commit()


def auto_sync_incremental(conn: sqlite3.Connection, force: bool = False) -> None:
    sync_markdown(conn, force=force)
    sync_transcripts(conn, force=force)


def fts_query_str(raw: str) -> str:
    tokens = re.findall(r"[A-Za-z0-9_]+", raw)
    if not tokens:
        return '""'
    return " OR ".join(f'"{t}"' for t in tokens)


def cmd_search(conn: sqlite3.Connection, query: str, compact: bool = False) -> None:
    q = fts_query_str(query)

    glossary = conn.execute(
        "SELECT term, category, meaning FROM glossary_fts WHERE glossary_fts MATCH ? LIMIT 3",
        (q,),
    ).fetchall()
    if glossary:
        print("=== Glossary ===")
        for r in glossary:
            print(f"- {r['term']} ({r['category']}): {r['meaning']}")
        print()

    wiki_chunks = conn.execute(
        """
        SELECT path, note_title, heading, snippet(chunks_fts, 3, '[', ']', '...', 24) AS snip
        FROM chunks_fts WHERE chunks_fts MATCH ? AND path LIKE 'wiki/%' ORDER BY rank LIMIT 5
        """,
        (q,),
    ).fetchall()
    if wiki_chunks:
        if not compact:
            print("=== Wiki (synthesis first) ===")
        for r in wiki_chunks:
            if compact:
                print(f"[wiki] {r['path']} :: {r['heading']} -> {r['snip']}")
            else:
                print(f"- {r['path']} :: {r['heading']}\n  {r['snip']}")
        if not compact:
            print()

    chunks = conn.execute(
        """
        SELECT path, note_title, heading, snippet(chunks_fts, 3, '[', ']', '...', 24) AS snip
        FROM chunks_fts WHERE chunks_fts MATCH ? AND path NOT LIKE 'wiki/%' ORDER BY rank LIMIT 5
        """,
        (q,),
    ).fetchall()
    if chunks:
        if not compact:
            print("=== Authoritative Chunks ===")
        for r in chunks:
            if compact:
                print(f"[chunk] {r['path']} :: {r['heading']} -> {r['snip']}")
            else:
                print(f"- {r['path']} :: {r['heading']}\n  {r['snip']}")
        if not compact:
            print()

    qa = conn.execute(
        """
        SELECT question, snippet(qa_fts, 1, '[', ']', '...', 24) AS snip
        FROM qa_fts WHERE qa_fts MATCH ? ORDER BY rank LIMIT 3
        """,
        (q,),
    ).fetchall()
    if qa:
        print("=== Past Session Recall ===")
        for r in qa:
            print(f"- Q: {r['question'][:120]}\n  A: {r['snip']}")
        print()

    if not (glossary or wiki_chunks or chunks or qa):
        print(f"No results for: {query}")


def cmd_find(conn: sqlite3.Connection, topic: str) -> None:
    q = fts_query_str(topic)
    rows = conn.execute(
        "SELECT path, title, tags, headings FROM notes_fts WHERE notes_fts MATCH ? ORDER BY rank LIMIT 10",
        (q,),
    ).fetchall()
    if not rows:
        print(f"No notes found for: {topic}")
        return
    for r in rows:
        print(f"- {r['path']} | {r['title']} | tags: {r['tags'] or '-'}")
        if r["headings"]:
            print(f"  headings: {r['headings'][:140]}")


def cmd_stats(conn: sqlite3.Connection) -> None:
    db_size = DB_PATH.stat().st_size if DB_PATH.exists() else 0
    notes = conn.execute("SELECT COUNT(*) FROM vault_notes").fetchone()[0]
    chunks = conn.execute("SELECT COUNT(*) FROM vault_chunks").fetchone()[0]
    sessions = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
    qa = conn.execute("SELECT COUNT(*) FROM qa_entries").fetchone()[0]
    glossary = conn.execute("SELECT COUNT(*) FROM vault_glossary").fetchone()[0]
    print(f"DB: {DB_PATH} ({db_size / 1024:.1f} KB)")
    print(f"Notes: {notes} | Chunks: {chunks} | Sessions: {sessions} | Q&A: {qa} | Glossary: {glossary}")


def cmd_dump_file(filename: str) -> None:
    matches = list(ROOT_DIR.rglob(filename))
    if not matches:
        print(f"{filename} not found in {ROOT_DIR}")
        return
    print(matches[0].read_text(encoding="utf-8", errors="replace"))


def main() -> int:
    parser = argparse.ArgumentParser(prog="ask-vault", description="Local knowledge & Q&A recall CLI")
    parser.add_argument("args", nargs="*", help="Query or subcommand (find, term, moc, commitments)")
    parser.add_argument("--sync", action="store_true", help="Trigger sync")
    parser.add_argument("--force", action="store_true", help="Force full re-index")
    parser.add_argument("--stats", action="store_true", help="Show index statistics")
    parser.add_argument("--terms", action="store_true", help="List all glossary terms")
    parser.add_argument("--compact", action="store_true", help="Emit compact, lower-token output")
    ns = parser.parse_args()

    conn = get_conn()
    init_schema(conn)

    if ns.sync:
        t0 = time.time()
        auto_sync_incremental(conn, force=ns.force)
        print(f"Synced in {time.time() - t0:.2f}s")
        if not ns.args and not ns.stats:
            return 0

    if ns.stats:
        auto_sync_incremental(conn)
        cmd_stats(conn)
        return 0

    if ns.terms:
        auto_sync_incremental(conn)
        rows = conn.execute("SELECT term, category, meaning FROM vault_glossary ORDER BY term").fetchall()
        for r in rows:
            print(f"- {r['term']} ({r['category']}): {r['meaning']}")
        return 0

    if not ns.args:
        parser.print_help()
        return 0

    auto_sync_incremental(conn)
    sub = ns.args[0]
    rest = " ".join(ns.args[1:])

    if sub == "ingest" and rest:
        try:
            page = wiki_ops.ingest(ROOT_DIR, rest)
        except ValueError as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1
        print(f"Ingested -> {page.relative_to(ROOT_DIR)}")
        auto_sync_incremental(conn)
    elif sub == "lint":
        findings = wiki_ops.lint_wiki(ROOT_DIR)
        if findings:
            for finding in findings:
                print(f"- {finding}")
            return 1
        print("Wiki lint clean.")
    elif sub == "find" and rest:
        cmd_find(conn, rest)
    elif sub == "term" and rest:
        rows = conn.execute(
            "SELECT term, category, meaning FROM glossary_fts WHERE glossary_fts MATCH ? LIMIT 5",
            (fts_query_str(rest),),
        ).fetchall()
        for r in rows:
            print(f"- {r['term']} ({r['category']}): {r['meaning']}")
    elif sub == "moc":
        cmd_dump_file("000_SNUHI_MOC.md")
    elif sub == "commitments":
        cmd_dump_file("COMMITMENTS.md")
    else:
        cmd_search(conn, " ".join(ns.args), compact=ns.compact)

    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Karpathy LLM Wiki operations for ask-vault v2.

Three layers: raw sources (immutable, human-curated), wiki (agent-owned
markdown pages), schema (templates/WIKI_SCHEMA.md conventions).
Operations: ingest a source into a page + index + log, lint for broken
links / orphans / stale pages / missing sources. Query stays in qa_cache.py
(FTS5 over wiki pages first, then the wider corpus).

shortcut: pages are scaffolds with a source excerpt; synthesis prose is
 authored by the agent/human in the normal editing loop, not generated here.
"""

from __future__ import annotations

import re
from datetime import date as _date_cls
from datetime import date
from pathlib import Path

EXCLUDED_PAGES = {"index.md", "log.md", "SCHEMA.md"}
LINK_RE = re.compile(r"\]\(([^)#]+)(?:#[^)]*)?\)")


def wiki_dir(root: Path) -> Path:
    return Path(root) / "wiki"


def raw_dir(root: Path) -> Path:
    return Path(root) / "raw"


def slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug or "page"


def _frontmatter(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) >= 3:
            for line in parts[1].splitlines():
                m = re.match(r"^(\w[\w-]*):\s*(.+)$", line)
                if m:
                    out[m.group(1)] = m.group(2).strip().strip("\"'")
    return out


def _title_of(text: str, fallback: str) -> str:
    fm = _frontmatter(text)
    if fm.get("title"):
        return fm["title"]
    m = re.search(r"^#\s+(.+)$", text, re.MULTILINE)
    return m.group(1).strip() if m else fallback


def _summary_line(text: str) -> str:
    body = re.sub(r"^---\n.*?\n---\n", "", text, flags=re.DOTALL)
    for line in body.splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            return stripped[:120]
    return ""


def _excerpt(text: str, limit: int = 400) -> str:
    body = re.sub(r"^---\n.*?\n---\n", "", text, flags=re.DOTALL)
    body = re.sub(r"^#\s+.*$", "", body, count=1, flags=re.MULTILINE)
    return re.sub(r"\s+", " ", body).strip()[:limit]


def _log_text(root: Path) -> str:
    log = wiki_dir(root) / "log.md"
    return log.read_text(encoding="utf-8") if log.is_file() else ""


def append_log(root: Path, operation: str, title: str, on: str | None = None) -> None:
    root = Path(root)
    wiki_dir(root).mkdir(parents=True, exist_ok=True)
    log = wiki_dir(root) / "log.md"
    entry = f"## [{on or date.today().isoformat()}] {operation} | {title}\n"
    if log.is_file():
        log.write_text(log.read_text(encoding="utf-8") + entry, encoding="utf-8")
    else:
        log.write_text("# Wiki Log\n\n" + entry, encoding="utf-8")


def regen_index(root: Path) -> Path:
    root = Path(root)
    wdir = wiki_dir(root)
    wdir.mkdir(parents=True, exist_ok=True)
    entries: dict[str, list[tuple[str, str, str]]] = {}
    if wdir.is_dir():
        for page in sorted(wdir.rglob("*.md")):
            if page.name in EXCLUDED_PAGES:
                continue
            text = page.read_text(encoding="utf-8", errors="replace")
            rel = page.relative_to(wdir).as_posix()
            category = page.relative_to(wdir).parent.as_posix()
            category = "notes" if category == "." else category
            entries.setdefault(category, []).append((_title_of(text, page.stem), rel, _summary_line(text)))
    lines = ["# Wiki Index", ""]
    for category in sorted(entries):
        lines += [f"## {category}", ""]
        for title, rel, summary in sorted(entries[category]):
            lines.append(f"- [{title}]({rel})" + (f" — {summary}" if summary else ""))
        lines.append("")
    index = wdir / "index.md"
    index.write_text("\n".join(lines), encoding="utf-8")
    return index


def ingest(root: Path, source_rel: str, date: str | None = None) -> Path:
    """Ingest a source file into a wiki page. Sources are read-only; wiki/ sources are rejected."""
    root = Path(root).resolve()
    source = (root / source_rel).resolve()
    if not str(source).startswith(str(root)):
        raise ValueError(f"Source outside repository root: {source_rel}")
    rel_to_root = source.relative_to(root)
    if rel_to_root.parts and rel_to_root.parts[0] == "wiki":
        raise ValueError(f"Wiki pages cannot be ingest sources (agent-owned layer): {source_rel}")
    if not source.is_file():
        raise ValueError(f"Source not found: {source_rel}")

    today = date or _date_cls.today().isoformat()
    text = source.read_text(encoding="utf-8", errors="replace")
    title = _title_of(text, source.stem)
    wdir = wiki_dir(root)
    wdir.mkdir(parents=True, exist_ok=True)
    page = wdir / f"{slugify(title)}.md"
    source_posix = rel_to_root.as_posix()
    excerpt = _excerpt(text)

    if page.is_file():
        if f"ingest | {title}" in _log_text(root) and f"[{today}] ingest | {title}" in _log_text(root):
            return page
        current = page.read_text(encoding="utf-8")
        current = re.sub(r"^updated:.*$", f"updated: {today}", current, count=1, flags=re.MULTILINE)
        current += f"\n## Ingest {today}\n\nSource: `{source_posix}`\n\n{excerpt}\n"
        page.write_text(current, encoding="utf-8")
    else:
        page.write_text(
            "---\n"
            f"title: {title}\n"
            f"source: {source_posix}\n"
            f"updated: {today}\n"
            "tags: []\n"
            "---\n\n"
            f"# {title}\n\n"
            f"Source: `{source_posix}`\n\n"
            "## Summary\n\n"
            f"{excerpt}\n",
            encoding="utf-8",
        )
    regen_index(root)
    append_log(root, "ingest", title, today)
    return page


def lint_wiki(root: Path) -> list[str]:
    root = Path(root)
    wdir = wiki_dir(root)
    if not wdir.is_dir():
        return []
    findings: list[str] = []
    pages = [p for p in sorted(wdir.rglob("*.md")) if p.name not in EXCLUDED_PAGES]
    inbound: set[Path] = set()
    index_text = ""
    index_file = wdir / "index.md"
    if index_file.is_file():
        index_text = index_file.read_text(encoding="utf-8")
    for page in pages + ([index_file] if index_file.is_file() else []):
        text = page.read_text(encoding="utf-8", errors="replace")
        for link in LINK_RE.findall(text):
            if link.startswith(("http://", "https://", "mailto:")):
                continue
            target = (page.parent / link).resolve()
            inbound.add(target)
            if not target.exists():
                findings.append(f"broken link in {page.relative_to(root).as_posix()}: {link}")
    for page in pages:
        rel = page.relative_to(root).as_posix()
        rel_wiki = page.relative_to(wdir).as_posix()
        in_index = rel_wiki in index_text or page.name in index_text
        if not in_index:
            findings.append(f"missing from index: {rel}")
            if page.resolve() not in inbound:
                findings.append(f"orphan page (not indexed, no inbound links): {rel}")
        fm = _frontmatter(page.read_text(encoding="utf-8", errors="replace"))
        source_rel = fm.get("source")
        if source_rel:
            source = root / source_rel
            if not source.is_file():
                findings.append(f"missing source for {rel}: {source_rel}")
            elif page.stat().st_mtime < source.stat().st_mtime - 1e-6:
                findings.append(f"stale page: {rel} (source {source_rel} is newer)")
    return findings

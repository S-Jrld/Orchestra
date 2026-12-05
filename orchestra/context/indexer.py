"""Knowledge indexer: parses Markdown documents into searchable, hashed sections."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Union


@dataclass
class DocumentSection:
    doc_path: str
    section_id: str
    heading: str
    level: int
    content: str
    token_count: int
    content_hash: str
    tags: List[str] = field(default_factory=list)
    entities: List[str] = field(default_factory=list)


class KnowledgeIndexer:
    """Indexes Markdown documents and Obsidian vault slices with hash-based caching."""

    def __init__(self, cache_dir: Optional[Union[str, Path]] = None):
        self.cache_dir = Path(cache_dir).resolve() if cache_dir else Path(".orchestra/cache")
        self.cache_file = self.cache_dir / "knowledge_index.json"
        self._cache: Dict[str, Any] = self._load_cache()

    def _load_cache(self) -> Dict[str, Any]:
        if self.cache_file.is_file():
            try:
                with open(self.cache_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return {}
        return {}

    def _save_cache(self) -> None:
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            with open(self.cache_file, "w", encoding="utf-8") as f:
                json.dump(self._cache, f, indent=2)
        except Exception:
            pass

    @staticmethod
    def estimate_tokens(text: str) -> int:
        words = len(text.split())
        chars = len(text)
        return max(words * 4 // 3, chars // 4, 1)

    @staticmethod
    def hash_text(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]

    def index_file(self, file_path: Union[str, Path]) -> List[DocumentSection]:
        path = Path(file_path).resolve()
        if not path.is_file():
            return []

        rel_path = str(path)
        try:
            mtime = path.stat().st_mtime
        except Exception:
            mtime = 0.0

        # Check cache
        cached_entry = self._cache.get(rel_path)
        if cached_entry and cached_entry.get("mtime") == mtime:
            return [DocumentSection(**s) for s in cached_entry.get("sections", [])]

        content = path.read_text(encoding="utf-8", errors="replace")
        sections = self.parse_markdown_sections(rel_path, content)

        # Cache result
        self._cache[rel_path] = {
            "mtime": mtime,
            "sections": [asdict(s) for s in sections],
        }
        self._save_cache()
        return sections

    def index_directory(
        self,
        directory: Union[str, Path],
        extensions: Optional[List[str]] = None,
    ) -> List[DocumentSection]:
        dir_path = Path(directory).resolve()
        if not dir_path.is_dir():
            return []

        exts = extensions or [".md", ".markdown"]
        all_sections: List[DocumentSection] = []

        for p in dir_path.rglob("*"):
            if p.is_file() and p.suffix.lower() in exts:
                # Skip hidden directories like .git
                if any(part.startswith(".") and part not in (".orchestra", ".agents") for part in p.parts):
                    continue
                all_sections.extend(self.index_file(p))

        return all_sections

    def parse_markdown_sections(self, doc_path: str, markdown_text: str) -> List[DocumentSection]:
        lines = markdown_text.splitlines()
        sections: List[DocumentSection] = []

        current_heading = Path(doc_path).stem
        current_level = 1
        current_lines: List[str] = []
        heading_pattern = re.compile(r"^(#{1,6})\s+(.+)$")
        tag_pattern = re.compile(r"#([a-zA-Z0-9_-]+)")

        def flush_section():
            if not current_lines:
                return
            body = "\n".join(current_lines).strip()
            if not body:
                return

            sec_id = f"{Path(doc_path).name}#{current_heading.lower().replace(' ', '-')}"
            tags = list(set(tag_pattern.findall(body)))
            # Extract basic capital words as potential entities
            entities = list(set(re.findall(r"\b[A-Z][a-zA-Z0-9]{2,}\b", body)))[:10]

            sections.append(
                DocumentSection(
                    doc_path=doc_path,
                    section_id=sec_id,
                    heading=current_heading,
                    level=current_level,
                    content=body,
                    token_count=self.estimate_tokens(body),
                    content_hash=self.hash_text(body),
                    tags=tags,
                    entities=entities,
                )
            )

        for line in lines:
            m = heading_pattern.match(line)
            if m:
                flush_section()
                current_level = len(m.group(1))
                current_heading = m.group(2).strip()
                current_lines = [line]
            else:
                current_lines.append(line)

        flush_section()
        return sections

"""Context slicer: formats retrieved sections with provenance and enforces token budgets."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

from orchestra.context.indexer import DocumentSection
from orchestra.context.retrieval import RetrievalResult


@dataclass
class SlicedContextItem:
    header: str
    content: str
    token_count: int
    content_hash: str
    provenance: str

    def to_prompt_text(self) -> str:
        return f"<!-- {self.provenance} -->\n{self.content}"


class ContextSlicer:
    """Slices and formats retrieved knowledge preserving provenance within token bounds."""

    def __init__(self, max_tokens: int = 2000):
        self.max_tokens = max_tokens

    def slice_and_format(
        self,
        retrieval_results: List[RetrievalResult],
        max_tokens_override: Optional[int] = None,
    ) -> List[SlicedContextItem]:
        budget = max_tokens_override or self.max_tokens
        accumulated_tokens = 0
        items: List[SlicedContextItem] = []
        seen_hashes = set()

        for res in retrieval_results:
            sec = res.section
            if sec.content_hash in seen_hashes:
                continue

            # Check if this section fits in budget
            if accumulated_tokens + sec.token_count > budget:
                # If we have at least one item, stop; otherwise take partial if single item exceeds
                if items:
                    break

            provenance = (
                f"Sourced from: {sec.doc_path}#{sec.heading} "
                f"[hash: {sec.content_hash}] [reason: {res.reason}]"
            )

            items.append(
                SlicedContextItem(
                    header=f"{sec.doc_path}#{sec.heading}",
                    content=sec.content,
                    token_count=sec.token_count,
                    content_hash=sec.content_hash,
                    provenance=provenance,
                )
            )
            accumulated_tokens += sec.token_count
            seen_hashes.add(sec.content_hash)

        return items

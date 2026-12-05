"""Progressive context builder managing L0/L1/L2/L3 tiers with knowledge slicing and token budgets."""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from orchestra.context.indexer import KnowledgeIndexer
from orchestra.context.retrieval import KnowledgeRetriever
from orchestra.context.slicer import ContextSlicer
from orchestra.models import SkillManifest


@dataclass
class ContextItem:
    layer: str  # L0, L1, L2, L3
    path: str
    content: str
    token_count: int
    content_hash: str
    reason: str


@dataclass
class ContextManifest:
    items: List[ContextItem]
    total_tokens: int
    layer_tokens: Dict[str, int] = field(default_factory=dict)
    budget_exceeded: bool = False

    def assemble_prompt(self) -> str:
        parts = []
        for it in self.items:
            parts.append(f"<!-- Layer: {it.layer} ({it.path}) [{it.reason}] -->\n{it.content}")
        return "\n\n".join(parts)


class ContextBuilder:
    """Assembles minimal required context adhering to Orchestra's 3-layer economy."""

    def __init__(self, root_dir: Union[str, Path], vault_dir: Optional[Union[str, Path]] = None):
        self.root = Path(root_dir).resolve()
        vault_env = os.environ.get("ORCHESTRA_VAULT_PATH")
        self.vault_dir = Path(vault_dir or vault_env).resolve() if (vault_dir or vault_env) else None
        self.cache_dir = self.root / ".orchestra" / "cache"
        self.indexer = KnowledgeIndexer(cache_dir=self.cache_dir)
        self.slicer = ContextSlicer()
        self._retriever: Optional[KnowledgeRetriever] = None

    def estimate_tokens(self, text: str) -> int:
        """Token count estimation (~4 characters per token / 4/3 words)."""
        words = len(text.split())
        chars = len(text)
        return max(words * 4 // 3, chars // 4, 1)

    def hash_content(self, text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]

    def _get_knowledge_retriever(self) -> KnowledgeRetriever:
        if self._retriever is None:
            sections = []
            # Index local specs, protocols, and docs
            for rel_dir in ["docs", "protocols", "specs", "spec"]:
                d = self.root / rel_dir
                if d.is_dir():
                    sections.extend(self.indexer.index_directory(d))

            # Index external Obsidian vault if configured
            if self.vault_dir and self.vault_dir.is_dir():
                sections.extend(self.indexer.index_directory(self.vault_dir))

            self._retriever = KnowledgeRetriever(sections)
        return self._retriever

    def build_context(
        self,
        task: str,
        selected_skills: Optional[List[SkillManifest]] = None,
        task_artifacts: Optional[Dict[str, str]] = None,
        include_l1: bool = True,
        token_budget: Optional[int] = None,
        knowledge_query: Optional[str] = None,
    ) -> ContextManifest:
        items: List[ContextItem] = []
        layer_tokens: Dict[str, int] = {"L0": 0, "L1": 0, "L2": 0, "L3": 0}

        # 1. L0 Kernel: AGENTS.md (Constitutional - never truncated)
        agents_file = self.root / "AGENTS.md"
        if agents_file.is_file():
            content = agents_file.read_text(encoding="utf-8")
            tokens = self.estimate_tokens(content)
            items.append(
                ContextItem(
                    layer="L0",
                    path="AGENTS.md",
                    content=content,
                    token_count=tokens,
                    content_hash=self.hash_content(content),
                    reason="Permanent constitutional kernel & ambient engines (Caveman + Ponytail)",
                )
            )
            layer_tokens["L0"] += tokens

        # 2. L1 Router: ORCHESTRATOR.md (Transient)
        if include_l1:
            router_file = self.root / "ORCHESTRATOR.md"
            if router_file.is_file():
                content = router_file.read_text(encoding="utf-8")
                tokens = self.estimate_tokens(content)
                items.append(
                    ContextItem(
                        layer="L1",
                        path="ORCHESTRATOR.md",
                        content=content,
                        token_count=tokens,
                        content_hash=self.hash_content(content),
                        reason="Transient task & skill classification router",
                    )
                )
                layer_tokens["L1"] += tokens

        # 3. L2 Targeted Leaf Skills (Single active domain leaf)
        if selected_skills:
            for skill in selected_skills:
                if skill.path:
                    skill_md = Path(skill.path) / "SKILL.md"
                    if skill_md.is_file():
                        content = skill_md.read_text(encoding="utf-8")
                        tokens = self.estimate_tokens(content)
                        items.append(
                            ContextItem(
                                layer="L2",
                                path=f"skills/{skill.id}/SKILL.md",
                                content=content,
                                token_count=tokens,
                                content_hash=self.hash_content(content),
                                reason=f"Selected task-leaf skill: {skill.name}",
                            )
                        )
                        layer_tokens["L2"] += tokens

        # 3b. L2 Scoped Knowledge Slices (Retrieved via query or task keywords)
        effective_query = knowledge_query or (task if (knowledge_query is not None or not selected_skills) else None)
        if effective_query:
            retriever = self._get_knowledge_retriever()
            retrieved = retriever.retrieve(effective_query, max_results=3)
            if retrieved:
                # Calculate available tokens for knowledge slices
                current_total = sum(it.token_count for it in items)
                avail_tokens = (token_budget - current_total - 200) if token_budget else 1200
                if avail_tokens > 100:
                    sliced_items = self.slicer.slice_and_format(retrieved, max_tokens_override=avail_tokens)
                    for sl in sliced_items:
                        items.append(
                            ContextItem(
                                layer="L2",
                                path=sl.header,
                                content=sl.to_prompt_text(),
                                token_count=sl.token_count,
                                content_hash=sl.content_hash,
                                reason=f"Retrieved slice: {sl.provenance}",
                            )
                        )
                        layer_tokens["L2"] += sl.token_count

        # 4. L3 Task Artifacts & Evidence
        if task_artifacts:
            for art_name, art_content in task_artifacts.items():
                tokens = self.estimate_tokens(art_content)
                items.append(
                    ContextItem(
                        layer="L3",
                        path=art_name,
                        content=art_content,
                        token_count=tokens,
                        content_hash=self.hash_content(art_content),
                        reason=f"Task artifact: {art_name}",
                    )
                )
                layer_tokens["L3"] += tokens

        # Budget enforcement: check if over budget
        total = sum(it.token_count for it in items)
        budget_exceeded = False
        if token_budget and total > token_budget:
            budget_exceeded = True
            # Compress by shedding non-essential slices from L2 knowledge slices
            filtered_items: List[ContextItem] = []
            cur_tokens = 0
            # L0 is non-negotiable permanent kernel
            l0_items = [it for it in items if it.layer == "L0"]
            cur_tokens = sum(it.token_count for it in l0_items)
            filtered_items.extend(l0_items)

            # If L1 fits, keep it; otherwise shed transient L1 router to respect budget
            l1_items = [it for it in items if it.layer == "L1"]
            for l1 in l1_items:
                if cur_tokens + l1.token_count <= token_budget:
                    filtered_items.append(l1)
                    cur_tokens += l1.token_count

            # Add L2 (skills/slices) and L3 (artifacts) as budget permits
            other_items = [it for it in items if it.layer in ("L2", "L3")]
            for it in other_items:
                if cur_tokens + it.token_count <= token_budget:
                    filtered_items.append(it)
                    cur_tokens += it.token_count

            items = filtered_items
            total = cur_tokens
            layer_tokens = {
                lyr: sum(it.token_count for it in items if it.layer == lyr)
                for lyr in ["L0", "L1", "L2", "L3"]
            }

        return ContextManifest(
            items=items,
            total_tokens=total,
            layer_tokens=layer_tokens,
            budget_exceeded=budget_exceeded,
        )

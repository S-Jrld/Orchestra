"""Prompt assembler separating cache-stable static prefix from task-dynamic suffix."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Dict, List, Optional


@dataclass
class AssembledPrompt:
    static_prefix: str
    dynamic_suffix: str
    prefix_hash: str
    suffix_hash: str

    @property
    def full_prompt(self) -> str:
        return f"{self.static_prefix}\n\n{self.dynamic_suffix}".strip()


class PromptAssembler:
    """Constructs prompts with static prefixes to maximize LLM cache reuse."""

    @staticmethod
    def _hash(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]

    def assemble(
        self,
        static_kernel: str,
        role_instructions: str,
        domain_policies: Optional[str] = None,
        task_objective: str = "",
        target_files: Optional[List[str]] = None,
        context_slices: Optional[List[str]] = None,
        dependency_outputs: Optional[Dict[str, Any]] = None,
        criteria: Optional[List[str]] = None,
        task_id: Optional[str] = None,
    ) -> AssembledPrompt:
        # 1. Static Prefix: L0 Kernel + Role + Stable Policies
        prefix_blocks = [
            "<!-- SECTION: STATIC CONSTITUTION & SYSTEM INSTRUCTIONS -->",
            static_kernel.strip(),
            "<!-- SECTION: AGENT ROLE DEFINITION -->",
            role_instructions.strip(),
        ]
        if domain_policies and domain_policies.strip():
            prefix_blocks.extend([
                "<!-- SECTION: STABLE DOMAIN POLICIES -->",
                domain_policies.strip(),
            ])

        static_prefix = "\n\n".join(prefix_blocks).strip()

        # 2. Dynamic Suffix: Task ID + Objective + Targets + Slices + Criteria
        suffix_blocks = ["<!-- SECTION: DYNAMIC TASK EXECUTION CONTEXT -->"]
        if task_id:
            suffix_blocks.append(f"**Task ID**: `{task_id}`")
        if task_objective:
            suffix_blocks.append(f"**Objective**:\n{task_objective.strip()}")

        if target_files:
            sorted_targets = sorted(target_files)
            targets_text = "\n".join(f"- `{f}`" for f in sorted_targets)
            suffix_blocks.append(f"**Target Files**:\n{targets_text}")

        if context_slices:
            suffix_blocks.append("<!-- Retrieved Knowledge Slices -->\n" + "\n\n".join(context_slices))

        if dependency_outputs:
            # Deterministic JSON serialization
            serialized_deps = json.dumps(dependency_outputs, sort_keys=True, indent=2)
            suffix_blocks.append(f"<!-- Dependency Outputs -->\n```json\n{serialized_deps}\n```")

        if criteria:
            criteria_text = "\n".join(f"- [ ] {c}" for c in criteria)
            suffix_blocks.append(f"**Acceptance Criteria**:\n{criteria_text}")

        dynamic_suffix = "\n\n".join(suffix_blocks).strip()

        return AssembledPrompt(
            static_prefix=static_prefix,
            dynamic_suffix=dynamic_suffix,
            prefix_hash=self._hash(static_prefix),
            suffix_hash=self._hash(dynamic_suffix),
        )

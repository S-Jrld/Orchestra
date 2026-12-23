"""Abstract Base Class for Orchestra client adapters."""

from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from orchestra.models import SkillManifest, StructuredResult, TaskContract, WorkflowStep


class ClientAdapter(ABC):
    """Canonical adapter interface translating Orchestra workflows to specific agent hosts."""

    @abstractmethod
    def get_name(self) -> str:
        """Returns the unique identifier of the adapter."""
        pass

    @abstractmethod
    def get_capabilities(self) -> Dict[str, bool]:
        """Returns declared capabilities (e.g. supports_subagents, supports_permissions)."""
        pass

    @abstractmethod
    def validate_environment(self) -> Tuple[bool, List[str]]:
        """Checks if client CLI tools and required directories exist on disk."""
        pass

    @abstractmethod
    def install_skills(self, skills: List[SkillManifest], target_dir: str) -> List[str]:
        """Packages and deploys skills in the client's native format."""
        pass

    @abstractmethod
    def invoke_step(
        self,
        step: WorkflowStep,
        contract: TaskContract,
        context: Dict[str, str],
    ) -> StructuredResult:
        """Executes a workflow step using the client runtime."""
        pass

    @abstractmethod
    def cancel(self, run_id: str) -> None:
        """Cancels an active execution run."""
        pass

    # --- Shared live-invoke helpers (real adapters) ---

    _SNAPSHOT_SKIP = {".git", ".orchestra", ".opencode", "__pycache__", "node_modules"}

    def _scope_roots(self, step: WorkflowStep) -> List[Path]:
        targets = step.target_files or ["."]
        return [(self.workspace_root / t) for t in targets]

    def _snapshot(self, step: WorkflowStep) -> Dict[str, str]:
        snap: Dict[str, str] = {}
        for root in self._scope_roots(step):
            if root.is_file():
                files = [root]
            elif root.is_dir():
                files = sorted(
                    p for p in root.rglob("*") if p.is_file()
                    and not any(part in self._SNAPSHOT_SKIP for part in p.relative_to(self.workspace_root).parts)
                )
            else:
                files = []
            for f in files:
                rel = str(f.relative_to(self.workspace_root))
                snap[rel] = hashlib.sha256(f.read_bytes()).hexdigest()
        return snap

    def _changed_since(self, step: WorkflowStep, before: Dict[str, str]) -> List[str]:
        after = self._snapshot(step)
        return [
            rel for rel in sorted(set(before) | set(after))
            if before.get(rel) != after.get(rel)
        ]

    def _build_prompt(self, step: WorkflowStep, contract: TaskContract, context: Dict[str, str]) -> str:
        lines = [
            f"Task: {step.description or step.name}",
            f"Step: {step.id} (role: {step.agent_role})",
        ]
        if step.target_files:
            lines.append(f"Modify only these files: {', '.join(step.target_files)}")
        if contract.verification_command and contract.verification_command != "true":
            lines.append(f"Verification command: {contract.verification_command} — run it and fix failures before finishing.")
        if step.required_skills:
            lines.append(f"Use skills if relevant: {', '.join(step.required_skills)}")
        choice = contract.input_artifacts.get("selected_choice")
        if choice:
            lines.append(f"Selected choice for this step: {choice}")
        for key, value in (context or {}).items():
            if value:
                lines.append(f"{key}: {value}")
        lines.append("Reply with a concise summary of what you changed and the verification result.")
        return "\n".join(lines)

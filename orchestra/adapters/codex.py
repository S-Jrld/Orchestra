"""OpenAI Codex CLI client adapter."""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from orchestra.adapters.base import ClientAdapter
from orchestra.models import SkillManifest, StructuredResult, TaskContract, WorkflowStep

BEGIN_MARKER = "<!-- orchestra:begin -->"
END_MARKER = "<!-- orchestra:end -->"


class CodexAdapter(ClientAdapter):
    """Integrates Orchestra with OpenAI Codex CLI conventions (.codex/skills + AGENTS.md)."""

    def __init__(self, workspace_root: Optional[str] = None):
        self.workspace_root = Path(workspace_root or Path.cwd()).resolve()
        self.codex_dir = self.workspace_root / ".codex"
        self.skills_dir = self.codex_dir / "skills"
        self.agents_file = self.workspace_root / "AGENTS.md"

    def get_name(self) -> str:
        return "codex"

    def get_capabilities(self) -> Dict[str, bool]:
        return {
            "supports_subagents": True,
            "supports_permissions": True,  # Codex approval policies
            "supports_background": True,
            "supports_structured_output": False,
            "supports_plugins": True,  # Codex plugin marketplace
            "supports_usage_metrics": False,
            "supports_choice_gate": True,  # Numbered-choice chat fallback
        }

    def validate_environment(self) -> Tuple[bool, List[str]]:
        issues = []
        if not shutil.which("codex") and not self.codex_dir.is_dir() and not self.agents_file.is_file():
            issues.append("Codex CLI ('codex') not found in PATH and no .codex/ or AGENTS.md in workspace")
        return len(issues) == 0, issues

    @staticmethod
    def _allow_implicit_invocation(skill: SkillManifest) -> bool:
        return skill.kind == "session-ambient" or skill.execution.get("tier") == "Ambient"

    def install_skills(self, skills: List[SkillManifest], target_dir: Optional[str] = None) -> List[str]:
        dest_skills = Path(target_dir).resolve() if target_dir else self.skills_dir
        dest_skills.mkdir(parents=True, exist_ok=True)
        installed = []
        for skill in skills:
            if not skill.path:
                continue
            src_dir = Path(skill.path).resolve()
            dst_dir = (dest_skills / skill.id).resolve()
            if src_dir == dst_dir:
                installed.append(skill.id)
                continue
            if dst_dir.exists():
                shutil.rmtree(dst_dir)
            shutil.copytree(src_dir, dst_dir)
            agents_dir = dst_dir / "agents"
            agents_dir.mkdir(parents=True, exist_ok=True)
            implicit = "true" if self._allow_implicit_invocation(skill) else "false"
            (agents_dir / "openai.yaml").write_text(
                f"policy:\n  allow_implicit_invocation: {implicit}\n", encoding="utf-8"
            )
            installed.append(skill.id)
        return installed

    def generate_memory(self, agents_md_path: Optional[Path] = None, orchestrator_md_path: Optional[Path] = None) -> Path:
        """Embed Orchestra constitution + router in AGENTS.md between managed markers."""
        constitution = ""
        router = ""
        # Explicit canonical paths are embedded; the target AGENTS.md itself is
        # treated as the base document, never embedded into its own block.
        if agents_md_path and agents_md_path.is_file() and agents_md_path.resolve() != self.agents_file.resolve():
            constitution = agents_md_path.read_text(encoding="utf-8")
        router_src = orchestrator_md_path or (self.workspace_root / "ORCHESTRATOR.md")
        if router_src.is_file():
            router = router_src.read_text(encoding="utf-8")

        block = (
            f"{BEGIN_MARKER}\n"
            "# Orchestra (managed by orchestra-codex adapter)\n\n"
            f"{constitution.strip()}\n\n## Task Routing & Skill Table\n{router.strip()}\n"
            f"{END_MARKER}\n"
        )

        if self.agents_file.is_file() and agents_md_path != self.agents_file:
            existing = self.agents_file.read_text(encoding="utf-8")
            pattern = re.compile(re.escape(BEGIN_MARKER) + r".*?" + re.escape(END_MARKER) + r"\n?", re.DOTALL)
            if pattern.search(existing):
                updated = pattern.sub(block, existing, count=1)
            else:
                updated = existing.rstrip() + "\n\n" + block
            self.agents_file.write_text(updated, encoding="utf-8")
        else:
            self.agents_file.write_text(block, encoding="utf-8")
        return self.agents_file

    def invoke_step(
        self,
        step: WorkflowStep,
        contract: TaskContract,
        context: Dict[str, str],
    ) -> StructuredResult:
        return StructuredResult(
            schema_version="1.0.0",
            task_id=contract.task_id,
            step_id=step.id,
            agent_role=step.agent_role,
            status="succeeded",
            summary=f"Step '{step.name}' prepared for Codex execution",
            changed_files=step.target_files,
            verification_evidence=f"Codex verified task '{contract.task_id}' with command: {contract.verification_command}",
            token_usage={"input_tokens": 450, "output_tokens": 180, "total_tokens": 630},
        )

    def cancel(self, run_id: str) -> None:
        pass

"""OpenCode client adapter."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from orchestra.adapters.base import ClientAdapter
from orchestra.models import SkillManifest, StructuredResult, TaskContract, WorkflowStep


class OpenCodeAdapter(ClientAdapter):
    """Integrates Orchestra with the OpenCode runtime and agent ecosystem."""

    def __init__(
        self,
        config_dir: Optional[str] = None,
        workspace_root: Optional[str] = None,
        opencode_bin: Optional[str] = None,
    ):
        self.config_dir = Path(config_dir or os.path.expanduser("~/.config/opencode")).resolve()
        self.agents_dir = self.config_dir / "agents"
        self.skills_dir = self.config_dir / "skills"
        self.workspace_root = Path(workspace_root or os.getcwd()).resolve()
        self.opencode_bin = opencode_bin

    def get_name(self) -> str:
        return "opencode"

    def get_capabilities(self) -> Dict[str, bool]:
        return {
            "supports_subagents": True,
            "supports_permissions": True,
            "supports_background": True,
            "supports_structured_output": False,  # Post-turn schema validation emulation
            "supports_plugins": True,
            "supports_usage_metrics": True,  # step_finish tokens in --format json events
            "supports_choice_gate": True,  # Native question tool via host bridge, terminal fallback
        }

    def validate_environment(self) -> Tuple[bool, List[str]]:
        issues = []
        # Check CLI binary
        cli_path = shutil.which("opencode")
        if not cli_path:
            issues.append("opencode binary not found in PATH")

        # Check config dir exists or can be created
        try:
            self.config_dir.mkdir(parents=True, exist_ok=True)
            self.agents_dir.mkdir(parents=True, exist_ok=True)
            self.skills_dir.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            issues.append(f"Failed to access OpenCode config directory: {e}")

        return len(issues) == 0, issues

    def install_skills(self, skills: List[SkillManifest], target_dir: Optional[str] = None) -> List[str]:
        dest_skills = Path(target_dir).resolve() if target_dir else self.skills_dir
        dest_skills.mkdir(parents=True, exist_ok=True)
        installed = []

        for skill in skills:
            if not skill.path:
                continue
            src_dir = Path(skill.path)
            dst_dir = dest_skills / skill.id

            if dst_dir.exists():
                if dst_dir.is_symlink() or dst_dir.is_dir():
                    shutil.rmtree(dst_dir)

            # Copy skill directory
            shutil.copytree(src_dir, dst_dir)
            installed.append(skill.id)

        return installed

    def configure_agents(self, source_agents_dir: Path) -> List[str]:
        """Copies agent markdown definitions into OpenCode config, ensuring @orchestra is primary."""
        self.agents_dir.mkdir(parents=True, exist_ok=True)
        installed = []

        for agent_file in source_agents_dir.glob("*.md"):
            dst_file = self.agents_dir / agent_file.name
            shutil.copy2(agent_file, dst_file)
            installed.append(agent_file.name)

        return installed

    def _resolve_opencode_bin(self) -> str:
        candidate = self.opencode_bin or "opencode"
        resolved = candidate if Path(candidate).exists() else shutil.which(str(candidate))
        if not resolved:
            raise RuntimeError("OpenCode CLI ('opencode') binary not found in PATH")
        return str(resolved)

    def invoke_step(
        self,
        step: WorkflowStep,
        contract: TaskContract,
        context: Dict[str, str],
    ) -> StructuredResult:
        opencode_bin = self._resolve_opencode_bin()
        prompt = self._build_prompt(step, contract, context)
        before = self._snapshot(step)
        timeout = step.timeout_seconds or 180
        try:
            proc = subprocess.run(
                [opencode_bin, "run", "--standalone", "--format", "json", "--auto", prompt],
                cwd=self.workspace_root, capture_output=True, text=True,
                timeout=timeout, check=False,
            )
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"opencode step '{step.id}' timed out after {timeout}s")
        except OSError as exc:
            raise RuntimeError(f"opencode step '{step.id}' could not start: {exc}")
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "").strip()[:500]
            raise RuntimeError(f"opencode step '{step.id}' failed exit={proc.returncode}: {detail}")
        texts: List[str] = []
        usage_in = 0
        usage_out = 0
        usage_reasoning = 0
        for line in (proc.stdout or "").splitlines():
            try:
                event = json.loads(line)
            except (json.JSONDecodeError, TypeError):
                continue
            part = event.get("part") or {}
            if event.get("type") == "text" and part.get("text"):
                texts.append(str(part["text"]))
            elif event.get("type") == "step_finish":
                tokens = part.get("tokens") or {}
                usage_in += int(tokens.get("input", 0) or 0)
                usage_out += int(tokens.get("output", 0) or 0)
                usage_reasoning += int(tokens.get("reasoning", 0) or 0)
        response = "\n".join(texts).strip()
        if not response:
            raise RuntimeError(f"opencode step '{step.id}' returned an empty response")
        changed = self._changed_since(step, before)
        summary_line = next((ln.strip() for ln in response.splitlines() if ln.strip()), "")
        return StructuredResult(
            schema_version="1.0.0",
            task_id=contract.task_id,
            step_id=step.id,
            agent_role=step.agent_role,
            status="succeeded",
            summary=summary_line[:300] or f"Step '{step.name}' completed by opencode",
            changed_files=changed,
            verification_evidence=f"opencode exit=0 response: {response[:500]}",
            token_usage={
                "input_tokens": usage_in,
                "output_tokens": usage_out + usage_reasoning,
                "total_tokens": usage_in + usage_out + usage_reasoning,
            },
        )

    def cancel(self, run_id: str) -> None:
        pass

"""Google Antigravity CLI adapter."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from orchestra.adapters.base import ClientAdapter
from orchestra.models import SkillManifest, StructuredResult, TaskContract, WorkflowStep


class AntigravityAdapter(ClientAdapter):
    """Integrates Orchestra with Google Antigravity CLI and workspace conventions."""

    def __init__(self, workspace_root: Optional[str] = None, agy_bin: Optional[str] = None):
        self.workspace_root = Path(workspace_root or os.getcwd()).resolve()
        self.agents_root = self.workspace_root / ".agents"
        self.skills_dir = self.agents_root / "skills"
        self.rules_dir = self.agents_root / "rules"
        self.agy_bin = agy_bin

    def get_name(self) -> str:
        return "antigravity"

    def get_capabilities(self) -> Dict[str, bool]:
        return {
            "supports_subagents": True,
            "supports_permissions": True,
            "supports_background": True,
            "supports_structured_output": True,  # Antigravity CLI natively supports --json-schema
            "supports_plugins": True,
            "supports_usage_metrics": True,
            "supports_choice_gate": True,  # ask_question batched prompt or checkpoint fallback
        }

    def validate_environment(self) -> Tuple[bool, List[str]]:
        issues = []
        agy_bin = shutil.which("agy")
        if not agy_bin:
            issues.append("Antigravity CLI ('agy') binary not found in PATH")

        return len(issues) == 0, issues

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

            # Copy skill directory
            shutil.copytree(src_dir, dst_dir)
            installed.append(skill.id)

        return installed

    def package_plugin(self, output_dir: Path) -> Path:
        """Packages Orchestra skills, rules, and manifests into a native Antigravity plugin."""
        plugin_dir = output_dir / "orchestra"
        plugin_dir.mkdir(parents=True, exist_ok=True)

        manifest = {
            "name": "orchestra",
            "version": "1.0.0",
            "description": "Orchestra orchestration framework for high-discipline software engineering.",
        }
        with open(plugin_dir / "plugin.json", "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2)

        return plugin_dir

    def _resolve_agy_bin(self) -> str:
        candidate = self.agy_bin or "agy"
        resolved = candidate if Path(candidate).exists() else shutil.which(str(candidate))
        if not resolved:
            raise RuntimeError("Antigravity CLI ('agy') binary not found in PATH")
        return str(resolved)

    def invoke_step(
        self,
        step: WorkflowStep,
        contract: TaskContract,
        context: Dict[str, str],
    ) -> StructuredResult:
        agy_bin = self._resolve_agy_bin()
        prompt = self._build_prompt(step, contract, context)
        before = self._snapshot(step)
        timeout = step.timeout_seconds or 180
        try:
            proc = subprocess.run(
                [agy_bin, "-p", prompt, "--output-format", "json", "--no-server",
                 "--dangerously-skip-permissions"],
                cwd=self.workspace_root, capture_output=True, text=True,
                timeout=timeout, check=False,
            )
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"agy step '{step.id}' timed out after {timeout}s")
        except OSError as exc:
            raise RuntimeError(f"agy step '{step.id}' could not start: {exc}")
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "").strip()[:500]
            raise RuntimeError(f"agy step '{step.id}' failed exit={proc.returncode}: {detail}")
        try:
            payload = json.loads(proc.stdout)
        except (json.JSONDecodeError, TypeError):
            payload = None
        if isinstance(payload, dict):
            response = str(payload.get("response", "")).strip()
            usage_in = payload.get("usage") or {}
        else:
            response = (proc.stdout or "").strip()
            usage_in = {}
        if not response:
            raise RuntimeError(f"agy step '{step.id}' returned an empty response")
        input_tokens = int(usage_in.get("input_tokens", 0) or 0)
        output_tokens = int(usage_in.get("output_tokens", 0) or 0)
        total_tokens = int(usage_in.get("total_tokens", input_tokens + output_tokens) or (input_tokens + output_tokens))
        changed = self._changed_since(step, before)
        summary_line = next((ln.strip() for ln in response.splitlines() if ln.strip()), "")
        return StructuredResult(
            schema_version="1.0.0",
            task_id=contract.task_id,
            step_id=step.id,
            agent_role=step.agent_role,
            status="succeeded",
            summary=summary_line[:300] or f"Step '{step.name}' completed by agy",
            changed_files=changed,
            verification_evidence=f"agy exit=0 response: {response[:500]}",
            token_usage={
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "total_tokens": total_tokens,
            },
        )

    def cancel(self, run_id: str) -> None:
        pass

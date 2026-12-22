"""Execution policy engine enforcing least-privilege security boundaries and Ring 0/1/2 permissions."""

from __future__ import annotations

from enum import Enum
import fnmatch
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Union

from orchestra.models import AgentProfile
from orchestra.security.sandbox import PathSandbox, SecretRedactor


class SecurityViolationError(Exception):
    pass


class PermissionRing(str, Enum):
    RING_0_AUTONOMOUS_READ = "ring_0_autonomous_read"
    RING_1_BOUNDED_WRITE = "ring_1_bounded_write"
    RING_2_APPROVAL_REQUIRED = "ring_2_approval_required"


class SecurityPolicyEngine:
    """Evaluates agent actions, tools, commands, and file paths against security rings."""

    FORBIDDEN_FILE_PATTERNS = [
        "**/.git/**",
        "**/.env*",
        "**/id_rsa*",
        "**/id_ed25519*",
        "**/credentials*",
        "/etc/**",
        "/root/**",
        "~/.ssh/**",
    ]

    DESTRUCTIVE_COMMAND_PATTERNS = [
        r"\brm\s+.*(-[a-zA-Z]*r|--recursive)",  # rm -rf, rm -r, rm --recursive
        r"\brm\s+.*(-[a-zA-Z]*f|--force)",      # rm -f, rm --force
        r"\b(mkfs|dd|fdisk|parted|shred|wipe|truncate)\b",
        r"\bgit\s+reset\s+--hard\b",
        r"\bgit\s+clean\s+.*-[a-zA-Z]*f\b",
        r"\bgit\s+push\s+.*--force\b",
        r"\bgit\s+checkout\s+--\b",
        r"\bgit\s+restore\b.*(--staged|--source)",
        r"\b(chmod|chown)\b",
        r"\b(python[0-9.]*\s+(-m\s+)?pip|pip|pip3|npm|yarn|pnpm|cargo|go)\s+install\b",
        r"\b(curl|wget|nc|ncat|netcat|ssh|scp|socat|telnet|ftp)\b",
        r"\|\s*(ba|z)?sh\b",
        r">\s*/",
        # Windows destructive commands (gstack guard parity)
        r"remove-item\b.*(-recurse|-force)",
        r"\bdel\s+/",
        r"\brmdir\s+/s\b",
        r"\berase\s+/",
    ]

    # Irreversible disk/database destruction: hard-blocked by guard, never ask-only.
    HARD_BLOCK_PATTERNS = [
        r"\bmkfs\b",
        r"\bdd\b\s",
        r"\bshred\b",
        r"\bwipefs\b",
        r"\bblkdiscard\b",
        r"^\s*format\s+[a-z]:",
        r"\bdiskpart\b",
        r"drop\s+(database|table|schema)\b",
        r"\btruncate\s+table\b",
    ]

    SAFE_COMMAND_PREFIXES = (
        "pytest",
        "python -m unittest",
        "python3 -m unittest",
        "unittest",
        "cargo test",
        "go test",
        "npm test",
        "npm run test",
        "yarn test",
        "pnpm test",
        "git status",
        "git diff",
        "git log",
        "git branch",
        "git rev-parse",
        "ls",
        "cat",
        "head",
        "tail",
        "grep",
        "find",
        "true",
        "echo",
        "diff",
        "mypy",
        "ruff",
        "flake8",
        "eslint",
        "bash scripts/validate.sh",
        "./scripts/validate.sh",
        "orch",
        "./bin/orch",
        "bin/orch",
        "python",
        "python3",
    )

    def __init__(self, workspace_root: Union[str, Path], allowed_vaults: Optional[List[Union[str, Path]]] = None):
        self.workspace_root = Path(workspace_root).resolve()
        allowed_roots = [self.workspace_root]
        if allowed_vaults:
            allowed_roots.extend([Path(v).resolve() for v in allowed_vaults])
        self.sandbox = PathSandbox(allowed_roots)

    def classify_action(self, action: str, target_path: Optional[str] = None) -> PermissionRing:
        act = action.lower()
        if act in ("read", "view", "inspect", "list"):
            return PermissionRing.RING_0_AUTONOMOUS_READ
        elif act in ("write", "modify", "edit", "create"):
            return PermissionRing.RING_1_BOUNDED_WRITE
        elif act in ("delete", "remove", "drop", "destroy", "execute_command"):
            return PermissionRing.RING_2_APPROVAL_REQUIRED
        return PermissionRing.RING_2_APPROVAL_REQUIRED

    def guard_decision(self, command: str) -> tuple[str, str]:
        """gstack-style verdict: allow | ask (Ring 2 approval) | block (hard-blocked)."""
        cmd_clean = command.strip()
        for pattern in self.HARD_BLOCK_PATTERNS:
            if re.search(pattern, cmd_clean, re.IGNORECASE):
                return ("block", f"hard-blocked destructive pattern: {pattern}")
        for pattern in self.DESTRUCTIVE_COMMAND_PATTERNS:
            if re.search(pattern, cmd_clean, re.IGNORECASE):
                return ("ask", f"destructive pattern requires approval: {pattern}")
        for prefix in self.SAFE_COMMAND_PREFIXES:
            if cmd_clean == prefix or cmd_clean.startswith(prefix + " ") or cmd_clean.startswith(prefix + "/"):
                return ("allow", f"safe prefix: {prefix}")
        return ("ask", "command not on safe allowlist")

    def classify_command(self, command: str) -> PermissionRing:
        cmd_clean = command.strip()
        for pattern in self.HARD_BLOCK_PATTERNS + self.DESTRUCTIVE_COMMAND_PATTERNS:
            if re.search(pattern, cmd_clean, re.IGNORECASE):
                return PermissionRing.RING_2_APPROVAL_REQUIRED

        # Allowlist matching for autonomous execution
        for prefix in self.SAFE_COMMAND_PREFIXES:
            if cmd_clean == prefix or cmd_clean.startswith(prefix + " ") or cmd_clean.startswith(prefix + "/"):
                return PermissionRing.RING_0_AUTONOMOUS_READ

        return PermissionRing.RING_2_APPROVAL_REQUIRED

    def validate_action(
        self,
        ring: PermissionRing,
        target_path: Optional[str] = None,
        allowed_targets: Optional[List[str]] = None,
        approved: bool = False,
    ) -> None:
        if ring == PermissionRing.RING_0_AUTONOMOUS_READ:
            if target_path:
                self.validate_file_access(target_path, action="read")
            return

        if ring == PermissionRing.RING_1_BOUNDED_WRITE:
            if not target_path:
                raise SecurityViolationError("Ring 1 bounded write requires a specified target path")
            self.validate_file_access(target_path, action="write")

            if allowed_targets is not None:
                norm_target = str(Path(target_path))
                norm_allowed = {str(Path(t)) for t in allowed_targets}
                if norm_target not in norm_allowed:
                    raise SecurityViolationError(
                        f"Ring 1 violation: target '{target_path}' is not in approved targets {allowed_targets}"
                    )
            return

        if ring == PermissionRing.RING_2_APPROVAL_REQUIRED:
            if not approved:
                raise SecurityViolationError(
                    f"Ring 2 operation on '{target_path or 'system'}' requires explicit human approval"
                )

    def validate_file_access(self, target_path: str, action: str = "read") -> None:
        """Validates that a file target is safe to read/write."""
        # 1. Sandbox boundary check (resolves symlinks)
        target = self.workspace_root / target_path if not Path(target_path).is_absolute() else Path(target_path)
        self.sandbox.assert_safe_path(target)

        # 2. Forbidden pattern checks
        normalized = str(Path(target_path)).replace("\\", "/")
        for pattern in self.FORBIDDEN_FILE_PATTERNS:
            if fnmatch.fnmatch(normalized, pattern) or fnmatch.fnmatch(f"/{normalized}", pattern):
                raise SecurityViolationError(
                    f"Access denied: file '{target_path}' matches protected security pattern '{pattern}'"
                )

    def validate_agent_action(self, agent: AgentProfile, action: str, resource: str) -> None:
        """Validates if agent permissions allow the requested action."""
        allowed = False
        denied = False

        for perm in agent.permissions:
            if perm.action == action or perm.action == "*":
                if fnmatch.fnmatch(resource, perm.resource):
                    if perm.effect == "deny":
                        denied = True
                        break
                    elif perm.effect == "allow":
                        allowed = True

        if denied or not allowed:
            raise SecurityViolationError(
                f"Agent '{agent.id}' is denied permission for action '{action}' on resource '{resource}'"
            )

    def redact_text(self, text: str) -> str:
        return SecretRedactor.redact(text)

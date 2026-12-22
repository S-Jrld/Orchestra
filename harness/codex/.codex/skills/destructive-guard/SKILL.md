---
name: destructive-guard
description: "Block or ask before destructive shell commands run. Three verdicts: hard-block disk/database destruction, ask (Ring 2 approval) for destructive-but-recoverable commands, allow safe allowlisted commands. Use before executing any shell command."
disable-model-invocation: true
---

# Destructive Guard

Mechanism adapted from gstack's destructive-command guard (`garrytan/gstack`, MIT, pinned `fab7520ebf22c2d5fac7dbe51363b72f4098b49c`): replay-measured guard that catches destructive commands before execution — ask on destructive, hard-block catastrophic, allow safe.

## Verdicts (single source: `SecurityPolicyEngine.guard_decision` in `orchestra/security/policy.py`)

| Verdict | Meaning | Examples |
|---|---|---|
| `block` | Never run, even with approval. Disk formatting, raw disk writes, `DROP DATABASE/TABLE`, `shred`, `diskpart`, `format C:` | `mkfs`, `dd`, `DROP DATABASE` |
| `ask` | Ring 2: needs explicit human approval (choice gate). | `rm -rf`, `git reset --hard`, `git push --force`, `git checkout -- .`, `Remove-Item -Recurse -Force`, `del /s`, `curl … \| bash`, `chmod -R`, package installs, non-allowlisted commands (fail-closed default) |
| `allow` | Safe prefix allowlist. | `git status`, `git diff`, `python -m unittest`, `ls`, `grep`, `orch …` |

## Wiring per host

- **Engine (all hosts):** verification commands pass guard before execution; `block` fails the step immediately with no retry loop.
- **Host pre-tool hooks** (where supported): Claude Code/Codex destructive-guard hooks, OpenCode permission rules, Cursor/Antigravity chat approval — map host ask/block prompts to the same three verdicts; headless runs degrade `ask` to warning only for non-block verdicts, `block` always stops.
- **Manual verification:** an `ask` verdict inside a workflow step with a `choice_gate` pauses mid-task with numbered options instead of failing the step.

## Rules

1. Never bypass `block` with approval flags, aliases, or encoded equivalents (`sudo`, `bash -c`, PowerShell equivalents are matched after normalization).
2. Unknown commands default to `ask`, not `allow`. Extend `SAFE_COMMAND_PREFIXES` only with read-only/test commands.
3. Replay-eval guard changes against captured command logs before shipping pattern changes (gstack method): measure destructive catch rate and harmless ask rate; a pattern change that raises harmless asks without catching more destructive commands is reverted.

# ADR-0003: Token-Efficient Always-Loaded Surface (Phase 1+2)

## Status
Accepted (user approval, 2026-12-23)

## Date
2026-12-23

## Context & Problem Statement
Measured 2026-12-23 (chars/4, repo estimator): always-loaded surface in OpenCode ≈7,300t/session before project files — L0 `AGENTS.md` 1,493t + L1 `ORCHESTRATOR.md` 1,527t (via `instructions`) + primary agent 805t + 76-skill catalog ≈3,450t. Every turn pays this even for Tiny tasks. Lazy bodies are fine (median skill 512t); the fixed tax + catalog growth is the defect. Full audit: benchmark claims (−87.7% vs 26,903t monolith) are circular and stale; Phase 3 replaces measurement.

## Decision
Pay per use, not per session. Always-loaded budget **≤1,800t**: slim L0 (≤750t), slim L1 stub (≤400t), slim primary (≤550t), core-skill catalog allowance 35t/skill. Full detail moves to lazy leaves without capability loss: routing table → `skills/orchestra-router/SKILL.md`; kernel contracts detail → `protocols/KERNEL_REFERENCE.md`. OpenCode installer copies a **core allowlist** (14 skills) instead of all 76; non-core skills stay in repo, install on demand via `scripts/install.sh skill <id>`. Installer prunes repo-shipped non-core skills from the target, dedupe warns via validate budget, and registers the handoff plugin in `opencode.jsonc` (backup first; manual instruction if python3 unavailable). `validate.sh` fails on budget/cap/description regressions: core `SKILL.md` >2,500t fails (>1,000t warns, split later), core description >40 words fails.

## Consequences
- Positive: fixed tax ≈7,300t → ≈1,700t (−77%); Tiny tasks stop subsidizing unused skills; growth of repo skill corpus no longer inflates every session; caps prevent silent regression.
- Negative / Risks: slim router may misroute ambiguous intents (mitigation: load full router leaf when ambiguous or tier ≥Complex); non-core skill needed → one on-demand install command; other harness snapshots (claude/codex/cursor/antigravity) not regenerated in this phase; `humanizer` (8,533t) and `diagnosing-bugs` (2,200t) bodies await Phase 4 split (warn/fail thresholds accommodate).
- Project-target installs unchanged (explicit per-project copy); slimming applies to global OpenCode target this phase.

## Alternatives Considered
1. Keep all-loaded kernel, rely on provider prompt caching: rejected — cache discounts billing, not attention dilution or catalog growth.
2. Delete skills outright: rejected — capability retained in repo, install on demand.
3. Pack everything into router leaf only: rejected — conventions (TDD, verification, security) must stay in slim L0, non-negotiable per Ponytail floor.

## Evidence (2026-12-23, local Windows install)
- `bash scripts/validate.sh` exit 0. Budget section: AGENTS.md ~693t + ORCHESTRATOR.md stub ~309t + agents/orchestra.md ~305t + catalog (14 core × 35t) ~490t = **~1,797t ≤ 1,800t** (was ~7,300t fixed surface). Warnings only: `orchestra-router` ~1,613t, `prompt-translator` ~1,481t, `diagnosing-bugs` ~2,200t bodies >1,000t soft cap.
- `bash scripts/install.sh opencode` exit 0: core 14 skills installed, 63 non-core repo skills pruned from `~/.config/opencode/skills`, `skills/orchestra-router/` added, handoff plugin registered in `opencode.jsonc` (`"./plugins/handoff"`, backup saved; JSON re-parsed OK). `install.sh skill humanizer --dry-run` exit 0.
- `node --test plugins/handoff/plugin.test.mjs`: 9/9 pass.
- Installed files SHA256-match repo for AGENTS.md, ORCHESTRATOR.md, agents/orchestra.md, protocols/KERNEL_REFERENCE.md, skills/orchestra-router/SKILL.md. New session confirmed slim catalog (14 skills).
- Not run: Python unittest suite (no real python3 on this machine; validate.sh JSON check falls back to node). Phase 3 (real A/B measurement) still pending; README −87.7% claim untouched until then.
- Follow-up (agy path fix, same day): official global standalone rules path is `~/.gemini/AGENTS.md` (antigravity.google/docs/rules); installer previously wrote frontmatter-less `~/.gemini/antigravity-cli/rules/ORCHESTRA_AGENTS.md`, measured **+0t (ignored by agy 1.6.2)**. Fixed installer + CLI uninstall + docs; validate.sh now guards the path. Verified: bare agy trivial prompt 12,643t → with fixed global rules 13,476t (**+833t**), matching project-AGENTS measurement (+872t).

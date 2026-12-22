# ADR-0002: Token-Budgeted Context Handoff with Manual Word Override

## Status
Accepted

## Date
2026-12-22

## Context & Problem Statement
Interactive OpenCode sessions lose memory and reasoning quality when vendor auto-compaction fires at the context wall: the summary is lossy, exact evidence (commands, exit codes, rejected alternatives) is dropped, and no budget remains to finish the step in flight or write a good transfer. Orchestra externalized state for CLI workflows (`ACTIVE_TASK.md`, `decisions.tsv`, run checkpoints) but had no deterministic trigger, artifact schema, or verified-resume procedure for interactive sessions. Design and phases: [`context-handoff-plan.md`](context-handoff-plan.md); trigger-input evidence: [`context-handoff-spike.md`](context-handoff-spike.md).

## Decision
Adopt a three-artifact transfer process ([`../protocols/CONTEXT_HANDOFF.md`](../protocols/CONTEXT_HANDOFF.md)): cheap checkpoints, full schema-validated handoffs ([`../templates/HANDOFF.md`](../templates/HANDOFF.md), [`../schemas/handoff-record.json`](../schemas/handoff-record.json)), and vendor compaction as last resort only. Automatic tiers fire at 55%/70%/82% of model-window occupancy (83% hard tier reserves budget to write the handoff itself), each additionally capped in absolute tokens (300k/450k/600k) so large windows trigger before accumulated-token degradation dominates. A standalone user message `handoff` (or `/handoff`) forces a full handoff at any occupancy, deferred to the next safe point. Enforcement is an OpenCode plugin (`plugins/handoff/`) reading per-step token fields; resume (`orchestra resume`) is disk-verified (branch/HEAD/filtered dirty snapshot + last verification re-run) before continuing. A JSONL token ledger (`.orchestra/handoffs/ledger.jsonl`) records crossings per model for ongoing calibration (`ledger_summary` in `orchestra/context/handoff.py`).

## Consequences
- **Positive**: Sessions transfer before the wall with evidence intact; the manual word gives users an unconditional escape hatch; verified resume converts stale-handoff drift (including the pilot's caught head/dirty mismatch) into an explicit stop instead of silent corruption; tier caps keep 1M-window sessions ahead of context rot.
- **Negative / Risks**: `experimental.*` compaction hooks may churn (isolated in one plugin file; Phase 0 protocol works without them); occupancy-vs-UI-meter equality is verified on disk types + simulated-live drives, not yet over a real multi-hour live session (ledger keeps accumulating that evidence); snapshot excludes `ACTIVE_TASK.md` pointer churn by design (checklist drift is caught by head/branch checks and re-verification, not the dirty hash).

## Alternatives Considered
1. **Vendor compaction only**: rejected — lossy, fires at the wall with no budget to write a transfer, drops exit codes and rejected alternatives.
2. **Protocol-only self-monitoring**: rejected as the sole mechanism — agents cannot reliably know their own occupancy; retained as fallback and for non-plugin hosts.
3. **Absolute-token thresholds only**: rejected — windows range 128k–1M; percentage tiers with absolute caps (adopted) track both window-relative pressure and accumulated-token rot.
4. **95% hard tier**: rejected — writing the handoff itself costs tokens; 82% reserves that budget.

## Evidence (2026-12-22)
- Plugin tests: 9/9 (`node --test plugins/handoff/plugin.test.mjs`) — tier crossings, 120k fallback, caps at 320k/500k/650k on a simulated 1M window, manual word (standalone vs embedded, deferred during running tool), compaction injection + one-shot auto-continue block.
- Python tests: 13 handoff tests in `tests/unit/test_handoff.py` (write/load/validate/chain/cycle/verify/resume-context/CLI round-trip/ledger); full unittest suite green; `scripts/validate.sh` section 5 lints handoff artifacts.
- Pilot (T11): three chained CLI handoffs (depths 0/1/2, chain length 3) each verified-resumed; injected drift correctly rejected with exit 1 then recovered; plugin drive produced 3 tier-crossing ledger rows; ledger total 6 rows (3 crossings + 3 handoffs). Thresholds verdict: **confirmed provisionally** — live-session ledger accumulation continues per-model tuning.

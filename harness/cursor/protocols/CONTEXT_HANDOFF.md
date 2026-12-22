# PROTOCOL: CONTEXT HANDOFF & VERIFIED RESUME

> Session-boundary transfer. Sessions end by handoff, never by hitting the
> context wall. Plan: [`docs/context-handoff-plan.md`](../docs/context-handoff-plan.md).
> Spike evidence: [`docs/context-handoff-spike.md`](../docs/context-handoff-spike.md).
> Trigger inputs are measured from OpenCode `message.updated` step-finish
> token fields (see spike). Full plugin enforcement is Phase 1; this
> protocol is effective immediately as agent procedure.

## 1. Artifacts (three, distinct jobs)

- **Checkpoint** — cheap progress note at phase boundaries / advisory tier.
- **Handoff** — full transfer artifact from [`templates/HANDOFF.md`](../templates/HANDOFF.md)
  + JSON sidecar validated by [`schemas/handoff-record.json`](../schemas/handoff-record.json),
  stored at `.orchestra/handoffs/<timestamp>-<task-slug>.md` (gitignored).
- **Compaction** — vendor summary. Last resort; never the memory of record.

`ACTIVE_TASK.md` stays <30 lines and becomes the pointer: goal (1 line),
tier, latest-handoff path, status. Narrative depth lives in the handoff
chain; durable decisions stay in `decisions.tsv` / ADRs (link, never copy).

## 2. Automatic trigger tiers (occupancy = % of model window)

Occupancy = latest step's `input + cache.read + output + reasoning` tokens
÷ `model.limit.context`. Cumulative tokens are cost accounting only.

| Tier | Occupancy | Action |
|---|---|---|
| Advisory | 55% | Write/refresh checkpoint; update `ACTIVE_TASK.md` pointer |
| Soft | 70% | Draft handoff; start no new phase, finish only atomic steps |
| Hard | 82% | Finish-or-rollback current atomic step, finalize handoff, stop new work/subagent dispatch |
| Emergency | Compaction imminent | Write handoff before compaction completes; block auto-continue until handoff exists |

Defaults (accepted 2026-12-22): hard tier 82% (reserves budget to write the
handoff itself), absolute fallback 120k when window unknown, chain cap 5.
Large windows: each tier also fires at an absolute token cap (advisory
300k, soft 450k, hard 600k) — whichever threshold is lower — because quality
degrades with total tokens seen long before a 1M window fills (Phase 3
calibration, [`../docs/adr-0002-context-handoff.md`](../docs/adr-0002-context-handoff.md)).
Every crossing/manual trigger appends a row to `.orchestra/handoffs/ledger.jsonl`
for per-model tuning.
Non-token triggers also fire a handoff: repeated-failure plateau, turn
count on small windows, user pause.

## 3. Manual override: one word

Typing `handoff` as the entire message (or `/handoff`) forces a full
handoff at any occupancy, including 5%. Whole-message match only
(trimmed, case-insensitive); embedded in longer text/code it never fires.
Execution waits for the next safe point: current tool call and atomic step
finish first; never mid-turn; never while a subagent runs. Disabled inside
subagents. Repeating the word updates the pending handoff (supersede, not
duplicate). Still write the full schema artifact + pointer update — manual
does not mean sloppy.

## 4. Atomic-step rule

Never transfer mid-step. Finish the step, or roll it back and record the
rollback in *In Flight*. Half-done work without finish/undo instructions is
the main resume-corruption source.

## 5. Handoff contents (hard cap 3,000 tokens; target ≤1,500)

Goal + exit predicate · Done with command+exit-code evidence · In Flight
(exact step state) · Next Step (one, falsifiable) · Decisions & rejected
alternatives · Files touched (`path:line`) · Blockers · Do-not-redo ·
branch/HEAD + dirty-tree snapshot hash · occupancy/model/chain metadata ·
links to `decisions.tsv`/ADR evidence. No secrets, tokens, or PII —
redact at write time; handoffs are local gitignored state.

## 6. Verified resume (fresh session bootstrap)

1. Read latest handoff (follow `parent_handoff` only as needed).
2. Verify disk truth before acting: branch, HEAD, dirty-tree vs
   `dirty_snapshot_sha`, and re-run the handoff's last verification
   command. Mismatch → stop and report. Handoff is cache; disk is truth.
3. Rebuild L0→L1→handoff-as-L3 context via `ContextBuilder`; continue from
   the single Next Step. No new subagent dispatch until bootstrap passes.
4. `chain_depth` ≥ 5 → escalate to user for re-planning; do not write a
   sixth handoff silently.

## 7. Host coverage (all coding agents)

Same artifact, schema, ledger, and CLI everywhere; only enforcement differs.
Details/install snippets: [`plugins/handoff/README.md`](../plugins/handoff/README.md).

| Host | Enforcement |
|---|---|
| OpenCode | Plugin (`plugins/handoff/plugin.js`): token-accurate 55/70/82% + caps, exact word trigger, compaction hook |
| Claude Code | Shared hook (`plugins/handoff/hook.py` via `.claude/settings.json`): exact word via UserPromptSubmit context injection; PreCompact steers summary to handoff schema (last-chance tier) |
| Codex | Shared hook via `.codex/hooks.json` (same events/payloads as Claude) |
| Cursor / Antigravity / generic AGENTS.md agents | Protocol + `orchestra handoff`/`resume` CLI: word trigger and tiers by instruction-following; rule files carry the stop-rule pointer |

Hook layers write the same ledger rows and checkpoint stubs as the plugin,
so calibration data mixes across hosts. Hook scripts always exit 0 and
never block prompts or compaction.

## 8. Compaction interplay

When vendor compaction fires anyway: its summary must follow the handoff
schema (plugin injects this via `experimental.session.compacting`), and
auto-continue stays off until a valid handoff exists
(`experimental.compaction.autocontinue`). A compacted session without a
handoff is treated as crashed, not resumed.

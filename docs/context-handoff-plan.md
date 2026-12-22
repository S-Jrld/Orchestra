# Implementation Plan: Token-Budgeted Context Handoff

## Requirement (restated)

Add a handoff process to Orchestra: when a conversation approaches its model's
context limit (a defined token threshold), the agent writes a structured
handoff artifact and transfers work to a fresh session. The goal is that no
session ever runs into the context wall, so agents do not lose memory,
decisions, or reasoning quality mid-task. This plan specifies the process,
the artifact, the triggers, the resume protocol, and improvements over a
naive "summarize when full" approach.

## Problem

1. OpenCode (like most harnesses) auto-compacts when context fills. Vendor
   compaction is a lossy, generic summary: it keeps prose, drops exact
   commands, exit codes, rejected alternatives, and file:line references.
   That is where memory and intelligence are lost.
2. Compaction triggers at the wall. At that point there is no budget left to
   write a good handoff *or* to finish the atomic step in flight.
3. Orchestra already externalizes state (`ACTIVE_TASK.md`, `decisions.tsv`,
   workflow checkpoints under `.orchestra/runs/<id>/checkpoints/`), but only
   for the CLI workflow engine. Interactive OpenCode sessions — the main way
   Orchestra is used — have protocol text ("write a resumable checkpoint on
   pause") without a deterministic trigger, an artifact schema, or a resume
   gate.

## Existing Machinery (reuse, do not reinvent)

| Asset | Location | Reuse |
|---|---|---|
| Live task pointer, <30 lines, overwrite | `templates/ACTIVE_TASK.md` | Becomes the pointer to the latest handoff |
| Append-only decision trail | `protocols/TOKEN_ECONOMY.md` §4 (`decisions.tsv`) | durable decisions stay; handoff links, never copies |
| CLI engine checkpoints + pause/resume | `orchestra/workflow/engine.py`, `orchestra/cli.py:627` | storage layout + resume precedent |
| Context assembly L0–L3 | `orchestra/context/builder.py` (`ContextBuilder.build_context`) | resume injects handoff as L3 artifact |
| Budget tiers per task class | `docs/budget-management.md` | extend with a session-occupancy profile |
| Record schemas | `schemas/*.json` (`run-record.json`, `task-contract.json`) | add `handoff-record.json` following the same pattern |
| Structure/link validation | `scripts/validate.sh` | add handoff lint step |
| Installer targets (`opencode`, `project`) | `scripts/install.sh` | distribute protocol, template, plugin |
| Per-step token accounting | OpenCode `message.updated` events carry `tokens{input,output,reasoning,cache{read,write}}` and `cost` (verified in installed SDK types) | deterministic occupancy measurement for the plugin |
| Compaction hooks | `experimental.session.compacting` (inject context / replace prompt), `experimental.compaction.autocontinue` (disable auto-continue) in installed plugin types | last-chance handoff enforcement |

## Design

### Concepts: three artifacts, not one

- **Checkpoint** — cheap, frequent, append-only progress note (what just
  finished, with evidence). Written at phase boundaries and at the advisory
  threshold. Cost: a few hundred tokens.
- **Handoff** — full transfer artifact written at threshold: goal, exit
  predicate, done-with-evidence, in-flight atomic step, single next step,
  decisions + rejected alternatives, files touched, blockers, do-not-redo
  list, branch/HEAD, dirty-tree snapshot, budget snapshot, parent-handoff
  link. Hard cap ~3,000 tokens; target ≤1,500.
- **Compaction** — vendor summary. Last resort only. The handoff process
  exists so compaction never becomes the memory system of record.

### Threshold model (percent of window, tiered)

Absolute token numbers break across models (128k–1M windows). Thresholds are
percentages of the *current model's* context limit, measured as context
**occupancy**: the latest step-finish event's
`input + cache.read + output + reasoning` (that approximates what the next
request will contain). Cumulative sums are for cost accounting only — they
double-count context resent every turn and must not drive the trigger.

| Tier | Occupancy | Action |
|---|---|---|
| Advisory | 55% | Write/refresh checkpoint; update `ACTIVE_TASK.md` pointer |
| Soft | 70% | Draft handoff from checkpoint; continue only atomic steps |
| Hard | 82% | Finish-or-rollback current atomic step, finalize handoff, stop dispatching new work/subagents |
| Emergency | compaction imminent (`experimental.session.compacting` fires) | Inject "write handoff per schema first" into compaction context; disable auto-continue until handoff exists |

The 82% hard tier, not 95%, exists because **writing the handoff itself
costs tokens**. A handoff triggered at the wall cannot be afforded.

**Manual override (unconditional).** Typing the single word `handoff` as
the entire message — or issuing `/handoff` — creates a full handoff at any
occupancy, including 5%. All tiers are bypassed; user judgment overrides
telemetry (the user often senses context rot before percentages show it).
Two invariants still hold: the trigger fires at the next safe point (after
the current tool call / atomic step finishes, never mid-turn, never while a
subagent is running), and the artifact is the full schema handoff with
pointer update, not a stub. Matching is whole-message only (trimmed,
case-insensitive): the word embedded in a longer message, code block, or
file content never triggers. Disabled inside subagents. Repeating the word
updates the pending handoff instead of duplicating it.

Fallbacks when the model window is unknown: absolute 120k occupancy, plus
non-token triggers — turn count, repeated-failure plateau (per the
constitution's stop rule), and a manual `/handoff` command.

### Handoff artifact

- Location: `.orchestra/handoffs/<YYYYMMDD-HHMMSS>-<task-slug>.md` with a
  JSON sidecar `.json` validated against new `schemas/handoff-record.json`.
- Frontmatter: `task`, `parent_handoff`, `chain_depth`, `branch`, `head`,
  `tier`, `model`, `occupancy_pct`, `dirty_snapshot_sha`, `created_at`,
  `supersedes`.
- Body (fixed sections, capped): Goal + exit predicate · Done (command +
  exit code evidence) · In flight (atomic step state) · Next step (one,
  falsifiable) · Decisions & rejected alternatives · Files touched
  (`path:line`) · Blockers/open questions · Do-not-redo · Pointer to
  `decisions.tsv` rows and ADRs (links, not copies).
- `ACTIVE_TASK.md` shrinks to its pointer role: goal (1 line), tier,
  latest-handoff path, status. It stays <30 lines by construction;
  narrative depth lives in the handoff chain.
- Retention: chain via `parent_handoff`; keep last 3 active, archive the
  rest; lint rejects a pointer to a missing/superseded handoff.
- `.orchestra/handoffs/` added to `.gitignore` by default (runtime state,
  may contain sensitive context); overnight runs may opt into committing.

### Resume protocol (verified bootstrap, never blind trust)

1. Read latest handoff + follow `parent_handoff` only as needed.
2. Verify disk truth before acting: branch, HEAD, `git status`, dirty-tree
   diff vs `dirty_snapshot_sha`, and re-run the handoff's last verification
   command. Any mismatch → stop and report; the handoff is a cache, disk is
   truth.
3. Rebuild context via `ContextBuilder` (L0 kernel → L1 router → handoff as
   L3 evidence). Continue from the single Next step. No new subagent
   dispatch until the bootstrap check passes.
4. Chain budget: at `chain_depth` ≥ 5, escalate to the user — the task is
   too large and needs re-planning, not a sixth handoff.

### Compaction interplay

- `experimental.session.compacting`: append checklist context requiring
  handoff-schema output and pointer update before the vendor summary runs.
- `experimental.compaction.autocontinue`: set `enabled=false` when an
  emergency handoff was just written, so the *new* session resumes
  deliberately instead of a compacted zombie session continuing.

### Security

Same floor as the constitution: no secrets, tokens, or PII in handoffs
(redaction rule stated in the template); handoffs are local runtime state
(gitignored by default); resume verification is a trust-boundary check —
untrusted handoff content never overrides disk state or user instruction.

## Improvements over a naive design

1. **Three artifacts, three jobs.** Most systems have only lossy compaction.
   Checkpoint (cheap/frequent) + handoff (complete/rare) +
   compaction (last resort) keeps overhead near zero until it matters.
2. **Verified resume.** Handoffs rot. Re-checking branch/HEAD/dirty-tree and
   re-running the last verification command converts silent drift into an
   explicit stop.
3. **Affordability reserve.** Hard tier at 82% guarantees budget to *write*
   the handoff and finish the atomic step. Triggering at 95%+ is the common
   failure mode.
4. **Occupancy, not cumulative tokens.** Per-step token fields measure what
   the next request actually contains; cumulative accounting would trigger
   far too early on cache-heavy sessions.
5. **Atomic-step boundary rule.** Never transfer mid-step. Finish it, or
   roll back and record the rollback. Half-done work is the main source of
   resume corruption.
6. **Rationale capture.** Decisions *and rejected alternatives* are stored,
   not just facts — this is what preserves reasoning quality ("intelligence")
   across sessions, not prose summaries.
7. **Dirty-snapshot diff.** A snapshot hash of the working tree at handoff
   time makes external drift (user edits, parallel agents) detectable on
   resume.
8. **Caps + lint.** Handoff token cap, chain-depth cap, schema validation in
   `validate.sh`. An unbounded handoff eats the new session it was meant to
   save.
9. **Dual triggers.** Token occupancy is primary; plateau/repeated-failure
   and manual triggers cover small-window models and huge-window models
   alike (a 1M window may never hit 82% before the task rots).
10. **Compaction-hook piggyback.** Phase 0 works with zero new token
    accounting: the compacting hook alone can force handoff-shaped output
    out of vendor compaction.
11. **One-word manual override.** `handoff` typed alone forces a full
    handoff at any occupancy. Human intent is a first-class trigger signal,
    equal to the telemetry tiers — users abandon rotting sessions by feel
    long before numbers justify it.

## Options Considered

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| A. Protocol only (agent self-monitors) | Zero code; ships today | Agent cannot reliably know its own occupancy; missed triggers | Phase 0 only, as fallback |
| B. OpenCode plugin (token counter + hooks) | Deterministic triggers via `message.updated`; compaction-hook control | Plugin API is partly `experimental.*`; per-harness ports needed later | **Phase 1 (recommended core)** |
| C. CLI engine extension | Reuses checkpoints/`ContextBuilder` | Only covers `orchestra run` workflows, not interactive sessions | Phase 2, for resume tooling |

## Task Breakdown

### Phase 0 — Protocol foundation (no runtime code)

- [x] **T1: Spike — verify trigger inputs.** Confirm model context-limit
  source available to plugins (`Model` in hook inputs / config), occupancy
  math against a live long session, and `message.updated` fields.
  Acceptance: spike notes in `docs/` with measured occupancy vs UI context
  meter. Files: `docs/context-handoff-spike.md`. Scope: XS.
- [x] **T2: Handoff template + schema.** `templates/HANDOFF.md` (capped
  sections, redaction rule) and `schemas/handoff-record.json`.
  Acceptance: `scripts/validate.sh` passes; template ≤ ~120 lines.
  Depends: T1. Scope: S.
- [x] **T3: Protocol leaf.** `protocols/CONTEXT_HANDOFF.md`: tiers,
  atomic-step rule, resume verification, chain cap; pointer added from
  `protocols/TOKEN_ECONOMY.md` §4 and the AGENTS.md stop-rule section.
  Acceptance: protocol reachable from router; no other protocol text
  duplicated. Depends: T2. Scope: S.

#### Checkpoint: Protocol foundation
- [x] `bash scripts/validate.sh` exit 0
- [x] A human can execute a manual handoff from T2+T3 alone in a pilot session

### Phase 1 — Plugin enforcement (OpenCode)

- [x] **T4: Occupancy tracker plugin.** `plugins/handoff/` (canonical
  source; `harness/` is generated, so plugin does not live there),
  installing to `~/.config/opencode/plugins/handoff/`: sums
  step-finish tokens into occupancy %, exposes thresholds (55/70/82),
  writes checkpoint stubs at advisory tier, and implements the manual
  override: `chat.message` hook detects a whole-message `handoff` (or
  `/handoff` command), defers to the next safe point (turn end, no running
  tools/subagents), then forces full handoff regardless of occupancy.
  Acceptance: simulated event stream crossing 70% produces a checkpoint
  file; unknown-window fallback exercised; whole-message `handoff` at 5%
  occupancy triggers handoff; `handoff` embedded in a longer message does
  not trigger; trigger during a running tool defers until step completion.
  Depends: T1. Scope: M.
- [x] **T5: Compaction hooks.** `experimental.session.compacting` context
  injection (handoff-schema checklist) + `experimental.compaction.autocontinue`
  guard. Acceptance: forced-compaction test session produces handoff-shaped
  summary and does not auto-continue. Depends: T4. Scope: M.
- [x] **T6: Hard-tier stop.** At 82%: plugin writes "finalize handoff now"
  directive via `chat.message` transform/system injection; protocol text
  (T3) defines agent compliance. Acceptance: simulation shows directive at
  threshold, none at 70%. Depends: T4. Scope: S.

#### Checkpoint: Plugin enforcement
- [x] Plugin tests pass (`node --test` or repo test runner per `package.json`)
- [x] `bash scripts/validate.sh` exit 0

### Phase 2 — Resume tooling + distribution

- [x] **T7: Handoff loader.** `orchestra/context/handoff.py`: parse/validate
  handoff vs schema, resolve chain, compute dirty snapshot, verify against
  disk, emit `ContextBuilder` L3 artifact. Acceptance: unit tests
  (valid chain, broken pointer, drifted tree, oversized handoff). Depends:
  T2, T3. Scope: M.
- [x] **T8: CLI verbs.** `orchestra handoff` (write from current
  `ACTIVE_TASK.md`/`decisions.tsv`) and `orchestra resume <path>` in
  `orchestra/cli.py`, mirroring existing checkpoint verbs. Acceptance:
  round-trip test writes then resumes a fixture handoff. Depends: T7.
  Scope: M.
- [x] **T9: Installer wiring.** `scripts/install.sh`: `opencode` and
  `project` targets copy protocol, template, schema, and plugin (dry-run
  clean). Acceptance: dry-run shows additions; real install into a temp
  `HOME` diffs clean vs source. Depends: T3, T4. Scope: S.

#### Checkpoint: Resume + distribution
- [x] Test suite green (186 unittest via `unittest discover`; pytest not installed on this host) including new handoff tests
- [x] `bash scripts/validate.sh` exit 0 (with new handoff lint step, section 5)

### Phase 3 — Calibration and rollout

- [x] **T10: Token ledger + per-model thresholds.** Record occupancy,
  tier crossings, handoff size/depth per model into `.orchestra/` ledger;
  publish calibrated defaults in `docs/context-economy.md`. Acceptance:
  ledger rows from pilot sessions; defaults updated with evidence.
  Depends: T4–T9. Scope: M.
- [x] **T11: Pilot + ADR.** Dogfood on one long multi-session task
  (e.g. REACH vault work): ≥3 chained handoffs, verified resumes, zero
  compaction-as-memory events. Record ADR in `docs/` (adoption/rejection,
  threshold evidence). Acceptance: pilot retro written; thresholds adjusted
  or confirmed. Depends: T10. Scope: S.

#### Checkpoint: Complete
- [x] Exit predicate below met end-to-end in pilot

## Risks and Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Miscalibrated % per model (reasoning-heavy models burn window on hidden tokens faster) | High | Occupancy includes `reasoning`; Phase 3 ledger calibrates per model |
| `experimental.*` hook API churn | Med | Phase 0 protocol works without hooks; pin + spike (T1); isolate hook use in one plugin file |
| Handoff rot (stale content trusted blindly) | High | Verified-resume gate; dirty-snapshot diff; timestamps + chain supersession |
| Secret/PII leakage into handoffs | High | Redaction rule in template; `.orchestra/handoffs/` gitignored by default |
| Two sessions racing one task | Med | Single-owner pointer in `ACTIVE_TASK.md`; resume refuses if owner session alive |
| Bootstrap cost eats savings on short tasks | Low | Advisory tier only at 55%; Tiny/Normal tasks finish before tiers engage |
| Handoff bloat | Med | Hard token cap + schema lint; pointer-not-copy rule for decisions |

## Open Questions

Resolved 2026-12-22: defaults accepted (82% hard tier, gitignored handoffs, global plugin install, chain cap 5); absolute caps 300k/450k/600k added in Phase 3 (T10).

1. Default hard tier: 82% proposed — confirm or set 80%/85%?
2. Handoffs gitignored by default — confirm, or commit for overnight runs?
3. Install scope: global OpenCode plugin (`~/.config/opencode`) only, or
   also per-project via `install.sh project`?
4. Max chain depth before forced re-plan: 5 proposed — confirm?

## Exit Predicate

Done means: in a simulated or pilot ≥200k-token session, transfer occurs at
≤85% occupancy via a ≤3,000-token schema-valid handoff; a fresh session
resumes from it after passing the disk-verification gate and continues from
the recorded Next step without re-asking completed work; `pytest` and
`scripts/validate.sh` are green. Wall-clock time is not a success criterion.

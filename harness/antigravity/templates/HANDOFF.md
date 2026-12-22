---
task: [slug of the task being transferred]
parent_handoff: null
chain_depth: 0
branch: [git branch at handoff time]
head: [short commit SHA at handoff time]
trigger_tier: manual
model: [providerID/modelID]
occupancy_pct: [0-100, integer]
dirty_snapshot_sha: [hash of `git status --porcelain` output at handoff time]
created_at: [ISO-8601 timestamp]
supersedes: null
---

# HANDOFF: [one-line task title]

> Transfer artifact. Written at token threshold or on manual `handoff`.
> Rules: no secrets/tokens/PII (redact); ≤3,000 tokens total; disk is truth,
> this file is cache. Session transfer procedure:
> [CONTEXT_HANDOFF](../protocols/CONTEXT_HANDOFF.md).

## Goal & Exit Predicate
[1-2 sentences: objective + falsifiable `done means ...`]

## Done (evidence, not claims)
- [completed item] — `command run` → exit 0, [output/behavior observed]

## In Flight
[Current atomic step and its exact state: finished / not started / rolled
back (say why). Never leave a step half-done without stating how to
finish or undo it.]

## Next Step
[Single next action, falsifiable: verb + target file/command + expected
result. Example: `Run pytest tests/unit/test_x.py; green = proceed`.]

## Decisions & Rejected Alternatives
- Decided: [choice] — why: [reason]. Rejected: [alternative] — why: [reason].
- Durable decisions also logged in `decisions.tsv` / ADR (link rows here,
  do not duplicate prose).

## Files Touched
- `path/to/file.ext:line` — [what changed and why]

## Blockers & Open Questions
- [Blocker or question needing user input; "None" if clear]

## Do Not Redo
- [Work already completed/verified so the next session does not repeat it]

## Evidence Links
- Plan/spec: [path]
- Verification report: [path]
- decisions.tsv rows: [phase names or row ids]

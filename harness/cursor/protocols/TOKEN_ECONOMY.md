# PROTOCOL: TOKEN ECONOMY & DENSITY

> Maximizing intelligent output per token while bounding context size and cost.

## 1. Context Hierarchy (The 3-Layer Rule)

Never preload broad documentation, full skill packs, or entire codebases into system prompts.

```text
+-----------------------------------------------------------+
| Layer 0: Constitutional Kernel (AGENTS.md)                |  Baseline / Permanent
+-----------------------------------------------------------+
                             | (on task intake)
+-----------------------------------------------------------+
| Layer 1: Task Router (ORCHESTRATOR.md)                   |  Transient Routing
+-----------------------------------------------------------+
                             | (on classification match)
+-----------------------------------------------------------+
| Layer 2: Single Active Skill / Protocol Leaf              |  On-Demand Only
+-----------------------------------------------------------+
```

- **Rule**: Load only one Layer 2 leaf at a time; finish or unload the active stage before loading the next.

## 2. Ambient Engines: Caveman & Ponytail

1. **Ambient Voice ([caveman](../skills/caveman/SKILL.md))**: Kill ceremony, greetings, hedging, and recaps. Answer first, keep code/paths/commands/numbers verbatim, `< 20` words/sentence.
2. **Ambient Code ([ponytail](../skills/ponytail/SKILL.md))**: Smallest complete diff, zero speculative boilerplate, tag trade-offs (`shortcut: <limit>, <upgrade>`), report skipped checks and ceilings.

## 3. Scoped Context Ingestion

- Never read entire directories blindly; glob/grep tightly before reading.
- Use `StartLine`/`EndLine` slices instead of loading whole large files.
- Stop reading as soon as target diff, contract, and verification test are clear.

## 4. Externalized State & Decision Trails

- **Standard Multi-Turn State ([ACTIVE_TASK.md](../templates/ACTIVE_TASK.md))**: Keep active checklist/state strictly `< 30` lines (overwrite completed items; never accumulate narrative prose).
- **Complex / Overnight Decision Trail (`decisions.tsv`)**: For `Complex`, `Architectural`, or autonomous/overnight runs, log one append-only TSV row per milestone (`ts	phase	decision	why	evidence	result`) in `.audit/<task-slug>.tsv` or `decisions.tsv`. Run a fresh cross-model audit of the trail against real evidence before final handoff. Session-boundary transfer at token thresholds (55/70/82%), on standalone word `handoff`, and verified resume: [CONTEXT_HANDOFF](CONTEXT_HANDOFF.md).

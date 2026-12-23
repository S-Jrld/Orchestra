# ORCHESTRATOR (L1 stub, always loaded)

> Classify, load ONE leaf, bind steps, stop. Full routing table: `skills/orchestra-router/SKILL.md` — load only when ambiguous, >=2 skills plausible, or tier >=Complex.

- **Ambient**: caveman voice + core rules already in L0 `AGENTS.md`. No extra load.
- **Checklist Lock**: copy active steps verbatim to tracker / `ACTIVE_TASK.md` before Step 1; never skip silently. `"new task"` resets L2.
- **Single-Leaf**: one active L2 leaf. Multi-stage: sharpen -> discover -> spec -> ADR -> TDD -> polish -> verify -> deliver.
- **Escalate**: Normal->Complex on public contracts/migrations/security; Complex->Architectural on boundary/tech ambiguity.
- **Subagents**: only if >2x overhead saved or >=3 parallel units. Brief <800t: [protocols/SUBAGENT_DISPATCH.md](protocols/SUBAGENT_DISPATCH.md).
- **Handoff**: [protocols/CONTEXT_HANDOFF.md](protocols/CONTEXT_HANDOFF.md) at 55/70/82% or word `handoff`.
- **Dedupe**: identical cwd + global `AGENTS.md` may double-load; run outside repo or accept.
- Detail: [protocols/TOKEN_ECONOMY.md](protocols/TOKEN_ECONOMY.md) · [templates/EXECUTION_BRIEF.md](templates/EXECUTION_BRIEF.md).

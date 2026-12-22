# ACTIVE TASK

> Current single-task truth. Overwrite when complete; keep under 30 lines.

## Goal
Plan Orchestra rebuild: integrate gstack + pstack (cursor/plugins) + mattpocock/skills + Karpathy LLM Wiki, add mid-task manual choice gates, add Codex + portable any-agent compatibility. Architectural tier, plan approval before code.

## Classification
- **Tier**: Architectural
- **Active Protocols**: protocols/ENGINEERING_STANDARDS.md, protocols/SUBAGENT_DISPATCH.md

## Key Artifacts
- Current HEAD pushed: `f25996b164a9dc8cc9a40658753a502833b3dcca`
- Adapters today: `orchestra/adapters/{opencode,antigravity,cursor,claude,mock}.py`; missing `codex`
- Gate primitives today: `WAITING_APPROVAL`, `approval_gate`, `_save_checkpoint` (crash recovery only)
- Workflows today: `workflows/{feature-tdd,pr-orchestration,spec-driven-development,deep-research,bloat-audit}.json`

## Checklist
- [x] Research 4 repos, verify current adapters/schemas/workflows on disk
- [x] Draft plan: integration mapping, choice-gate design, compatibility tiers, phased DAG
- [x] User approval of plan + ADR-0001 (`docs/adr-0001-rebuild-integration.md`)
- [x] Phase 1: choice-gate contracts + engine pause/resume (5 mock tests green, suite 139 = baseline 134 + 5)
- [x] Phase 2: CLI `run answer` + terminal numbered prompt + OpenCode native provider (7 tests green, suite 146 = baseline 134 + 12 choice tests)
- [x] Phase 3: Codex adapter + generated harness trees (self-contained, sync-checked) + Windows bin fix + full doctor (suite 151 = baseline 134 + 17 Phase 1-3 tests; same 6 pre-existing Windows failures)
- [x] Phase 4: pstack port (31 skills, pinned `0e62c982`, provenance manifests + NOTICE; scripts shortcut)
- [x] Phase 5: gstack mechanisms (destructive guard verdicts, review panel + eval, ship evidence; mechanism ports, pinned `fab7520e`)
- [x] Phase 6: mattpocock port (27 skills, pinned `6634aff3`, provenance + NOTICE; setup as agent skill, CLI wizard deferred)
- [x] Phase 7: ask-vault wiki v2 (raw/wiki/schema layers, ingest/index/log/lint, wiki-first query, validate lint hook)
- [ ] Phase 8: full validation + release (version/docs/push/install)

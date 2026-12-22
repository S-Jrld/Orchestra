# ADR-0001: Rebuild Orchestra by Porting gstack, pstack, mattpocock/skills, and Karpathy LLM Wiki

## Status
Accepted

## Date
2026-12-22

## Context & Problem Statement
Orchestra needs to fully adopt four proven external systems while gaining two missing capabilities: mid-task manual choice gates (structured questions answered during a run, not after it) and compatibility with any coding agent. Wholesale vendoring would import token bloat and duplicate skills (gstack/pstack/superpowers overlap), while inspiration-only would not satisfy the adoption requirement.

## Decision
Keep the Orchestra core (single primary agent, L0/L1/L2 lazy routing, DAG engine, schemas) as the source of truth. Port mechanisms and skills from gstack, pstack (`cursor/plugins`), and mattpocock/skills as Orchestra skills/workflows/adapters with provenance recorded in each manifest (`source.repo`, `source.revision`) and attribution in `NOTICE.md`. Add a `choice_gate` workflow step contract with pause/resume (`waiting_approval`), and generate per-host harness trees from canonical sources with a CI sync check. All upstreams are MIT (Karpathy wiki is a pattern gist); adoption is additive and phase-gated on branch `rebuild/integration`.

## Consequences
- **Positive**: Proven review/QA/guard/ship, principle/playbook, composable-skill, and knowledge-compilation mechanisms become native Orchestra capabilities; one canonical core serves OpenCode, Antigravity, Cursor, Claude Code, Codex, and generic Agent Skills hosts.
- **Negative / Risks**: Token/context bloat if skills load eagerly (mitigated by single-leaf L2 routing and budget caps); duplication across sources (mitigated by the adoption matrix in `docs/rebuild-adoption-matrix.md`); generated-tree drift (mitigated by CI sync check); host capability drift (mitigated by adapter conformance tests).

## Alternatives Considered
1. **Wholesale vendor copy**: rejected — bloat, duplicate skills, unmaintainable drift, bypasses Orchestra contracts.
2. **Inspiration only**: rejected — does not satisfy full-adoption requirement.

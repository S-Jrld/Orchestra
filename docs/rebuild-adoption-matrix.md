# Rebuild Adoption Matrix

Source of truth for Phase 0 dedupe. Dispositions: **port** (adopt as Orchestra skill/workflow/adapter), **replace** (supersedes existing Orchestra piece), **skip** (covered elsewhere / out of scope). Every ported item records upstream repo + revision in its manifest `source` field.

| Upstream | Mechanism / skill | Orchestra home | Disposition |
|---|---|---|---|
| gstack (`garrytan/gstack` MIT) | `/review` panel + planted-bug evals, delete-if-loses | `review-panel` workflow + eval harness | ported Phase 5 (mechanism) |
| gstack | destructive-command guard | `guard_decision` in security policy + engine hard-block | ported Phase 5 (mechanism) |
| gstack | `/qa` browser QA, `/gstack-ship` evidence PR | `chrome_devtools` evidence + `build_evidence_report` | ported Phase 5 (mechanism) |
| gstack | `/office-hours` pushback, plan-*-review roles | advisor/researcher gates | port (as choice-gate triggers) |
| gstack | context-save / context-restore | run checkpoint + session resume | port |
| gstack | ship/train eval methodology | `tests/benchmarks/` extension | port |
| pstack (`cursor/plugins` MIT) | 24 `principle-*` skills | canonical `principle-*` skills | ported Phase 4 (`0e62c982`) |
| pstack | `poteto-mode` playbooks | `skills/poteto-mode/` playbooks + routing row | ported Phase 4 (scripts shortcut, see NOTICE) |
| pstack | verification-skill creators, `statechart`, formal verification | new skills | ported Phase 4 (SKILL.md + references; scripts shortcut) |
| pstack | setup wizard (models/budget) | merged `orch setup` | port |
| pstack | harness generated trees + CI sync | `harness/` generator | port |
| pstack | `/setup-pstack`, multi-model routing | adapter model preferences | port |
| mattpocock/skills (MIT) | `tdd`, `diagnosing-bugs`, `domain-modeling`, `codebase-design` | engineering leaf skills | ported Phase 6 (`6634aff3`) |
| mattpocock/skills | `to-spec`, `to-tickets`, `triage`, `implement-spec`, `handoff` | spec/ticket workflow skills | ported Phase 6 |
| mattpocock/skills | `grill-me`, `grilling`, `teach`, `writing-for-agents` | productivity leaf skills | ported Phase 6 |
| mattpocock/skills | setup wizard (tracker/labels/docs) | `setup-matt-pocock-skills` agent skill (CLI wizard deferred) | ported Phase 6 |
| Karpathy LLM Wiki (gist pattern) | raw/wiki/schema layers, ingest/query/lint, `index.md`/`log.md` | ask-vault v2 over `qa_cache.py` (`wiki_ops.py`, ingest/index/log/lint, wiki-first FTS query, validate hook) | ported Phase 7 |
| Orchestra existing | superpowers TDD, speckit, impeccable, ponytail floors | kept; deduped against ports above | keep |
| gstack host-specific Claude slash commands | n/a | translated to roles via choice gates + workflows | skip (mechanism ported, surface not) |

Notes:
- Skill budget rule: L2 loads exactly one leaf at a time; foreign-skill count must not increase eager context.
- License rule: MIT attribution in `NOTICE.md` + per-manifest `source`; gist pattern credited to Karpathy.

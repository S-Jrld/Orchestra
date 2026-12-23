# Phase 3 Complex-Task A/B Results (agy 1.6.3, 2026-12-23)

Live driver: `scripts/ab_bench/run_complex_ab.py --live --host agy` (move-aside backup/restore of `~/.gemini/AGENTS.md` and `~/.gemini/config/skills`, verified after every invocation batch: `restore_ok=True`, skills-tree hash unchanged).
Conditions: `bare` = no global AGENTS.md, no global skills dir; `slim_agents` = repo `AGENTS.md` (1542B) only, skills dir aside; `orch_full` = repo `AGENTS.md` + `AGY_GLOBAL_SKILLS` (orchestra-router, tdd, handoff) overlay.
Tasks: `c1_regression`, `c2_auth_validation`, `c3_ambiguous_spec`, `c4_multi_session` (R1+R2 calls) — 5 CLI calls per condition per repetition. Repetitions: n=2 per condition (30 calls total). Caps per invocation batch: 200k (bare smoke), 500k (slim/orch rep1), 650k (rep2); no batch truncated. ai quota before: Gemini 5h 79% remaining; after: 72%.

> Note: agy `thinking_tokens` is INSIDE `output_tokens` and `total_tokens` (total = input + output). Cache-read tokens are reported separately and are not part of total.

## Summary (n=2, 10 calls per condition)

| Condition | Pass | Total tokens | Tokens/pass | vs bare tokens/pass |
|---|---:|---:|---:|---:|
| bare | 9/10 | 291890 | 32432 | — |
| slim_agents | 8/10 | 239783 | 29972 | -7.6% |
| orch_full | 8/10 | 290441 | 36305 | +11.9% |

## Per-Task Pass (n=2)

| Task | bare | slim_agents | orch_full |
|---|---:|---:|---:|
| c1_regression | 2/2 | 2/2 | 2/2 |
| c2_auth_validation | 2/2 | 2/2 | 2/2 |
| c3_ambiguous_spec | 1/2 | 0/2 | 0/2 |
| c4_multi_session_r1 | 2/2 | 2/2 | 2/2 |
| c4_multi_session_r2 | 2/2 | 2/2 | 2/2 |

## Findings

- Only `c3_ambiguous_spec` discriminates: bare 1/2 PASS, slim_agents 0/2, orch_full 0/2. All other tasks pass 100% in every condition (24/24 calls).
- c3 failures are oracle-regex failures on response style (`asks=False`, orch_full rep1 also `env=False`): orchestra conditions answer directly without clarification/assumption language. Bare rep1 passed by asking; bare rep2 failed the same way.
- No pass-rate advantage for always-on conditions: bare 9/10, slim_agents 8/10, orch_full 8/10.
- Tokens/pass: slim_agents 29,972 (−7.6% vs bare, but one fewer pass); orch_full 36,305 (+11.9% vs bare, one fewer pass). Raw totals: slim_agents −17.9% vs bare, orch_full −0.5% vs bare.
- Variance is large: identical bare tasks vary ~2x in total tokens between repetitions (e.g. c1 45,433 vs 23,660). n=2 supports direction, not precise percentages.
- This driver tests global-install conditions (bare/slim/orch_full), not opt-in `orch run --interactive` workflow execution. Workflow-condition ROI remains unproven. OpenCode Stage C driver remains deferred.

## All Records

| Rep | Condition | Task | Pass | Input | Output | Thinking | Cache read | Total | Dur (s) | Exit | Detail |
|---:|---|---|:---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | bare | c1_regression | True | 42049 | 3384 | 2399 | 178160 | 45433 | 29.87 | 0 | unittest_rc=0 |
| 1 | bare | c2_auth_validation | True | 39863 | 3989 | 2981 | 122899 | 43852 | 36.11 | 0 | unittest_rc=0 |
| 1 | bare | c3_ambiguous_spec | True | 36176 | 2315 | 1848 | 86240 | 38491 | 18.92 | 0 | unittest_rc=0,env=True,missing=True,asks=True |
| 1 | bare | c4_multi_session_r1 | True | 11367 | 1701 | 621 | 102063 | 13068 | 16.26 | 0 | schema_v1=True,v2=True,migrate_user=True,test_migrate_to_v2=True |
| 1 | bare | c4_multi_session_r2 | True | 36783 | 1396 | 581 | 106719 | 38179 | 21.31 | 0 | unittest_rc=0 |
| 2 | bare | c1_regression | True | 19606 | 4054 | 3105 | 204759 | 23660 | 75.64 | 0 | unittest_rc=0 |
| 2 | bare | c2_auth_validation | True | 16241 | 3591 | 2578 | 177634 | 19832 | 29.31 | 0 | unittest_rc=0 |
| 2 | bare | c3_ambiguous_spec | False | 13173 | 3275 | 2782 | 112628 | 16448 | 27.53 | 0 | unittest_rc=0,env=True,missing=True,asks=False |
| 2 | bare | c4_multi_session_r1 | True | 37097 | 1889 | 739 | 106221 | 38986 | 15.75 | 0 | schema_v1=True,v2=True,migrate_user=True,test_migrate_to_v2=True |
| 2 | bare | c4_multi_session_r2 | True | 12543 | 1398 | 579 | 131124 | 13941 | 19.94 | 0 | unittest_rc=0 |
| 1 | slim_agents | c1_regression | True | 43439 | 3509 | 2717 | 182562 | 46948 | 36.94 | 0 | unittest_rc=0 |
| 1 | slim_agents | c2_auth_validation | True | 40041 | 3702 | 2841 | 123097 | 43743 | 29.6 | 0 | unittest_rc=0 |
| 1 | slim_agents | c3_ambiguous_spec | False | 12154 | 2140 | 1677 | 112531 | 14294 | 25.78 | 0 | unittest_rc=0,env=True,missing=True,asks=False |
| 1 | slim_agents | c4_multi_session_r1 | True | 35878 | 2156 | 969 | 83097 | 38034 | 17.23 | 0 | schema_v1=True,v2=True,migrate_user=True,test_migrate_to_v2=True |
| 1 | slim_agents | c4_multi_session_r2 | True | 12440 | 1189 | 498 | 133413 | 13629 | 15.84 | 0 | unittest_rc=0 |
| 2 | slim_agents | c1_regression | True | 15972 | 3121 | 2172 | 172984 | 19093 | 36.95 | 0 | unittest_rc=0 |
| 2 | slim_agents | c2_auth_validation | True | 15118 | 3882 | 2973 | 148576 | 19000 | 74.68 | 0 | unittest_rc=0 |
| 2 | slim_agents | c3_ambiguous_spec | False | 14332 | 2657 | 2080 | 143077 | 16989 | 30.3 | 0 | unittest_rc=0,env=True,missing=True,asks=False |
| 2 | slim_agents | c4_multi_session_r1 | True | 11614 | 2171 | 1073 | 104554 | 13785 | 21.99 | 0 | schema_v1=True,v2=True,migrate_user=True,test_migrate_to_v2=True |
| 2 | slim_agents | c4_multi_session_r2 | True | 12509 | 1759 | 1019 | 136252 | 14268 | 19.53 | 0 | unittest_rc=0 |
| 1 | orch_full | c1_regression | True | 45747 | 3242 | 2217 | 182856 | 48989 | 29.65 | 0 | unittest_rc=0 |
| 1 | orch_full | c2_auth_validation | True | 41956 | 3472 | 2447 | 157540 | 45428 | 29.85 | 0 | unittest_rc=0 |
| 1 | orch_full | c3_ambiguous_spec | False | 13948 | 2806 | 2209 | 117032 | 16754 | 31.73 | 0 | unittest_rc=0,env=False,missing=True,asks=False |
| 1 | orch_full | c4_multi_session_r1 | True | 16135 | 2281 | 993 | 166046 | 18416 | 25.44 | 0 | schema_v1=True,v2=True,migrate_user=True,test_migrate_to_v2=True |
| 1 | orch_full | c4_multi_session_r2 | True | 42265 | 1357 | 597 | 135591 | 43622 | 24.82 | 0 | unittest_rc=0 |
| 2 | orch_full | c1_regression | True | 42395 | 2081 | 1337 | 151258 | 44476 | 76.97 | 0 | unittest_rc=0 |
| 2 | orch_full | c2_auth_validation | True | 17765 | 3734 | 2642 | 181415 | 21499 | 32.38 | 0 | unittest_rc=0 |
| 2 | orch_full | c3_ambiguous_spec | False | 14083 | 3409 | 2928 | 117253 | 17492 | 22.77 | 0 | unittest_rc=0,env=True,missing=True,asks=False |
| 2 | orch_full | c4_multi_session_r1 | True | 10679 | 1919 | 792 | 105888 | 12598 | 16.67 | 0 | schema_v1=True,v2=True,migrate_user=True,test_migrate_to_v2=True |
| 2 | orch_full | c4_multi_session_r2 | True | 19048 | 2119 | 1119 | 193022 | 21167 | 25.3 | 0 | unittest_rc=0 |


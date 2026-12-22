---
name: review-panel
description: "Run a multi-reviewer panel over a diff: independent correctness, security, and scope reviewers, consensus-only blockers, judge step, and an evidence report. Use for PR review, ship gates, and any change needing more than one reading."
disable-model-invocation: true
---

# Review Panel

Mechanism adapted from gstack's ship review panel (`garrytan/gstack`, MIT, pinned `fab7520ebf22c2d5fac7dbe51363b72f4098b49c`): independent specialist reviewers + second-model judge beat a single plain read (measured: panel caught `78.9%` of planted bugs vs `42.2%` plain read).

## Workflow (`workflows/review-panel.json`)

1. `ingest_context` (researcher): diff, changed files, conventions. No opinions yet.
2. Three parallel reviewers, no shared context between them:
   - correctness (`reviewer`, correctness lens)
   - security (`reviewer`, security/secrets lens)
   - scope (`reviewer`, scope-creep/bloat lens)
3. `panel_judge` (orchestra): merge via `orchestra/pr/panel.py:merge_findings`. Same file+line+category from ≥2 reviewers = consensus.
4. Verdict (`panel_verdict`): **block** only on consensus `bug`/`security` findings; single-reviewer findings are advisory.
5. `synthesize_evidence` (orchestra, **choice gate**): publish evidence report (`build_evidence_report`: verdict, confirmed vs single-reviewer findings, verification evidence, guard decisions) only after user picks publish / request-changes.

## Eval harness (delete-if-loses)

- Plant known bugs across representative PRs, run panel vs one plain read, score deterministic catch rate with `evaluate_panel_runs` (planted, caught, false positives).
- A reviewer lens or skill that does not beat plain reading on the eval set is removed or rewritten — skills earn their place by measurement, at documented ~2.4x cost per panel run.
- Browser QA lens reuses the `chrome_devtools` skill evidence (console clean, DOM snapshot) instead of re-implementing browser checks.

# ACTIVE TASK

> Current single-task truth. Overwrite when complete; keep under 30 lines.

## Goal
Improve Orchestra PR workflow to audit repository structure, monorepo hierarchy, foreign migration frameworks, schema DDL redundancies, and clean code practices.

## Classification
- **Tier**: Normal
- **Active Protocols**: protocols/ENGINEERING_STANDARDS.md, protocols/TOKEN_ECONOMY.md

## Key Artifacts
- Structure Inspector: `orchestra/pr/structure.py`
- PR Evaluator: `orchestra/pr/evaluator.py`
- Workflow Spec: `workflows/pr-orchestration.json`
- Protocols: `protocols/ENGINEERING_STANDARDS.md`
- Tests: `tests/unit/test_pr_structure.py`, `tests/unit/test_pr_evaluator.py`

## Checklist
- [x] Implement `RepositoryStructureInspector` covering 6 structural & architectural gates.
- [x] Wire `RepositoryStructureInspector` into `MultiDimensionalEvaluator.evaluate`.
- [x] Update `workflows/pr-orchestration.json` step description & acceptance criteria.
- [x] Document Section 7 ("Repository Structure & Standard Practice Alignment") in `ENGINEERING_STANDARDS.md`.
- [x] Write comprehensive unit test suite in `tests/unit/test_pr_structure.py` (10 tests).
- [x] Verify complete test suite green (101 unit tests passing, ruff clean).
- [x] Verify live execution against GitHub PR #95 diff detecting all structural anomalies.

# PROTOCOL: ENGINEERING STANDARDS & QUALITY GATES

> Non-negotiable software engineering discipline for autonomous and assisted development.

## 1. Test-Driven Development (TDD) Gate

For all `Normal` and `Complex` code modifications:

```mermaid
flowchart LR
    Red["1. RED: Failing test"] --> Green["2. GREEN: Minimal pass"]
    Green --> Refactor["3. REFACTOR: Clean up"]
    Refactor --> Verify["4. VERIFY: Suite green"]
```

1. **RED**: Write test asserting expected behavior or reproducing the bug; run and confirm expected failure.
2. **GREEN**: Write minimal code to pass without speculative extras.
3. **REFACTOR**: Simplify structure and remove duplication while keeping tests green.
4. **VERIFY**: Run both new tests and existing regression suites.

## 2. Ponytail Minimalist Code Engine

Take the first step on the ladder that fully works:
1. **Does it need to exist?** Skip unasked flexibility, options, and abstractions (YAGNI).
2. **Already in codebase?** Reuse existing helpers, components, services, and idioms.
3. **Stdlib / platform feature?** Use runtime built-ins before custom utilities.
4. **Installed dependency?** Reuse existing dependencies; never add a package for trivial logic.
5. **Clear one-liner?** Keep to one line only if readable at a glance.
6. **Otherwise:** Write the minimum code that passes tests.

**Non-Negotiable Floors:** Never cut trust-boundary validation, crash/data-loss error handling, auth/authz checks, WCAG AA a11y, or automated tests for new non-trivial logic. Resist manufactured urgency (`"just ship it"`) or authority pushback: hold technical soundness, state the concrete failure mode, and if explicitly overridden by the user, record the risk with `shortcut:`.
**Debt Ledger:** Tag intentional trade-offs with `shortcut: <limit>, <upgrade condition>`.
**Sign-Off:** Conclude code edits with what was skipped and known ceilings or risks.

## 3. Verification Before Completion

- **Zero Unrun Claims**: Never claim a pass without running the check on disk after the final edit.
- **Edit/Rebase Invalidates Prior Proof**: Any subsequent code edit, rebase, or conflict resolution voids earlier check outputs; re-run on the final state.
- **Verification Strength Tiers**: Prefer highest real-artifact proof: `runtime / live-UI` > `unit / integration` > `type-check-only`. `type-check-only` never certifies behavioral changes.
- **Evidence Required**: Report exact command, exit code (`0`), and observed summary output (or exact reason/manual command if blocked).
- **UI Verification**: Use Chrome DevTools MCP (`take_snapshot`, `take_screenshot`, console check) or browser verification for frontend/UI changes.

## 4. Contract, Security & Structural Discipline

- **Single Source of Truth**: Match documented contracts (`API_SPEC.md`, `DATABASE_SCHEMA.md`, OpenAPI, migrations); never guess schemas; validate inputs at boundaries (Pydantic, Zod, TypeBox).
- **Security Threat Pass**: Zero committed/logged secrets or PII; sanitize inputs against SQLi/XSS/command injection; enforce server-side auth on every mutation; audit state changes.
- **ADR Gate**: Draft and approve an ADR using [templates/ADR_TEMPLATE.md](../templates/ADR_TEMPLATE.md) before adding dependencies, DB changes, auth schemes, or new subsystems.
- **Encode Lessons in Structure**: When repeating the same correction twice, encode it as a lint rule, schema check, or automated test instead of adding more prose.

## 5. Repository Structure & Hygiene

1. **Monorepo Boundaries**: Place files inside their respective subprojects (`Backend/`, `Frontend/`, `DB/`, `packages/`); keep root clean.
2. **Migrations & DDL**: Use the repo's active migration tool; avoid redundant DDL, match canonical ID/column conventions, keep rollbacks symmetrical.
3. **ORM & Defensive Typing**: Let column defaults manage initial non-terminal states (`pending`/`running`); guard `Iterable[str]` against string iteration; avoid silent fallback defaults; wire all new classes into active code paths.

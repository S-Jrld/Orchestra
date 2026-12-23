# ADR-0004: ROI Tier-Gated Kernel, Byte Caps, and Empirical agy Global Subset

## Status
Accepted (Phase 4, 2026-12-23). Supersedes ADR-0003 budget numbers.

## Date
2026-12-23

## Context & Problem Statement
Measured on `agy 1.6.2` (`--no-server`, 2026-12-23):
- Bare floor: `12,650 / 12,660` input tokens (mean `12,655`); Orchestra global `~/.gemini/AGENTS.md` (`2,774 B`): `13,495 / 13,489` (mean `13,492`, **`+837t`**, `+6.61%`, `3.31 bytes/token`).
- Coding task (`app.js` → `40`): bare `19,164t`, Orchestra `20,267t` (`+1,103t`, `+5.76%`). Both produced identical code and passed. Orchestra added `+146` output tokens from mandatory `Skipped:`/`Ceilings:` boilerplate on a one-line fix.
- `agy` accounting: `thinking_tokens` is **inside** `output_tokens` and `total_tokens` (`total = input + output`). Never add `thinking_tokens` on top for `agy`.
- OpenCode reports reasoning separately; store raw fields per host and compare like-for-like only.
- Installing all 14 ADR-0003 `CORE_SKILLS` into `~/.gemini/config/skills/` would inject `2,122–2,827` frontmatter chars (~`689–883t @3.2`) every turn — colliding with slimming `AGENTS.md` and raising floor cost above today's `+837t`.
- `diagnosing-bugs/SKILL.md` is `~2,750t @3.2`, tripping the `2,500t` cap under an honest divisor.

## Empirical Probe (`0 → 1 → 2` agy Global Skills)
Equal-length fixture path (`%TEMP%\abp\a`), prompt `"Reply with exactly: OK"`, `--no-server`, `n=3` per condition, `~/.gemini/AGENTS.md` unchanged (SHA256 verified before/after):

| Condition | Runs (`input_tokens`) | True Median | Delta vs 0 | Marginal |
|---|---|---:|---:|---:|
| 0 skills | `13480, 13481, 13488` | `13,481` | `0` | — |
| 1 skill (`tdd`, desc `149 B`, FM `173 B`) | `13541, 13550, 13550` | `13,550` | `+69` | `+69` |
| 2 skills (`tdd` + `prompt-translator`, desc `221 B`, FM `259 B`) | `13607, 13609, 13612` | `13,609` | `+128` | `+59` |

- Fixed catalog header overhead: `~0t` (builtin skills already populate the catalog block).
- Marginal per-skill cost: **`~59–69t/skill`** (mean `~64t/skill`, dominated by bullet/path/entry framing + description).
- Catalog budget gate (`≤200t @3.2`): max **3 skills** (`3 × ~64t ≈ 192t`).

## Decisions
1. **Host-agnostic byte caps + dual-divisor reporting (`chars/4` & `chars/3.2`)** in `scripts/validate.sh` and `tests/regression/test_regression.py`:
   - `AGENTS.md`: `2,774 B` → **`1,542 B`** (`≤1,600 B`, `~482t @3.2`).
   - `ORCHESTRATOR.md`: `1,239 B` → **`1,166 B`** (`≤1,200 B`).
   - `agents/orchestra.md`: `1,220 B` → **`1,196 B`** (`≤1,300 B`).
   - Per-host surfaces:
     - `agy`: `AGENTS.md` + `AGY_GLOBAL_SKILLS` `max(desc, whole-FM)` = **`2,075 B ≤ 2,250 B`** (`~649t @3.2`).
     - `OpenCode`: `AGENTS` + `ORCHESTRATOR` + `primary` + `CORE_SKILLS` desc = **`6,026 B ≤ 6,200 B`**.
2. **Tier-gating & conditional reporting**:
   - Caveman stays always-on (terse voice saves output tokens).
   - Tiny tasks behave bare + caveman: fix, verify, terse reply; zero boilerplate/briefs/subagents.
   - `Skipped:`/`Ceilings:`/`shortcut:` emitted **only when non-empty**.
   - Precedence enumeration, Tiers table, vault rules, and detailed prose live in `protocols/KERNEL_REFERENCE.md`.
   - Path-resolution clause points lazy files to local `protocols/`/`templates/`, else global config dir (`~/.gemini/` on agy, `~/.config/opencode/` on OpenCode).
3. **Global skill lists**:
   - `CORE_SKILLS` (OpenCode + workspace staging): **13 skills** — `diagnosing-bugs` demoted to on-demand (not split, avoids upstream sync drift).
   - `AGY_GLOBAL_SKILLS` (`~/.gemini/config/skills/`): **`orchestra-router`, `tdd`, `handoff`** (fills gaps vs agy builtins; `handoff` kept for cross-host checkpoint files).
   - `install.sh antigravity` also copies lazy `ORCHESTRATOR.md`, `protocols/`, and `templates/` into `~/.gemini/` (0 ambient tokens until read) and removes legacy `~/.gemini/antigravity-cli/rules/ORCHESTRA_AGENTS.md`.
   - `install.sh skill <id> [opencode|antigravity]` installs any non-subset skill on demand.
4. **Opt-in A/B harness**: `scripts/ab_bench/` (never called by `validate.sh` or CI).

## Alternatives Considered
- **Install all 14 `CORE_SKILLS` globally on `agy`**: rejected — `+880t` catalog tax pushes total floor to `~1,360t+` (+62% higher than pre-Phase-4 `+837t`).
- **0 global skills on `agy`**: rejected as default — probe proves 3 gap-filling skills fit inside `≤200t`, giving global installs real capability parity without blowing the `≤700t` ceiling.
- **Split `diagnosing-bugs/SKILL.md`**: rejected — upstream-synced skill; splitting causes sync drift and extra read turns.
- **Delete relative links from `AGENTS.md`**: rejected — copying lazy `protocols/`/`templates/` into `~/.gemini/` preserves discoverability at zero ambient cost.

## Rollback
- Baseline commit (Phase 1+2, before Phase 4): **`d213bcbee9c818232a018798c9682b81fe262033`** (`d213bcb`).
- Restore repo: `git reset --hard d213bcb` (or `git revert <phase4-sha>`).
- Restore bare hosts: `bash scripts/install.sh uninstall antigravity` and `bash scripts/install.sh uninstall opencode` (or `orch uninstall antigravity`).

## Consequences
- Positive: `agy` fixed floor drops from `~837t` (constitution only) to target `≤700t` (constitution + 3 skills); empty output boilerplate eliminated on Tiny tasks; honest byte caps prevent silent regression.
- Negative / Deferred:
  - Other-host generated harness snapshots remain stale until Track B adds CI sync check.
  - `README.md` token-saving `%` claims remain untouched until Phase 4 A/B data is finalized.

## Phase 5–6 Roadmap (Approved Priority Order)
1. **Track C — LLM Wiki Wiring (highest daily ROI)**:
   - Global install of `qa_cache.py`, `wiki_ops.py`, and `ask-vault` wrapper (lazy, 0 ambient tokens).
   - Handoff plugin/hook appends one `wiki/log.md` entry per handoff.
   - Seed wiki pages from `docs/adr-0001..0004` + populate `wiki/index.md`.
   - Add wiki link/index-freshness lint to `scripts/validate.sh` (currently absent).
2. **Track A — gstack Artifact Chain**:
   - `templates/DESIGN_DOC.md` + `docs/design/<slug>.md` convention; extend `grilling`, `speckit`, `advisor` (zero new skills).
   - Connect `templates/VERIFICATION_REPORT.md` to ship choice-gate docs.
   - Close `context-save/restore` and eval rows in `docs/rebuild-adoption-matrix.md`.
3. **Track B — pstack Setup + CI Sync**:
   - Merged `orch setup` CLI wizard (models/budget + tracker/labels/docs; zero prompt tax).
   - Add `scripts/generate_harness_trees.py --check` to `.github/workflows/ci.yml` (currently absent).
   - Multi-model routing deferred/skipped (hosts own model selection).

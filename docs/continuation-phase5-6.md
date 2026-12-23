# Continuation Plan: Phase 4 Stage C + Phase 5–6 (Tracks C → A → B)

> Standalone handoff document for continuing Orchestra development on another device.
> Branch: `feat/phase5-6-continuation` (branched from `feat/token-efficiency` at `fc65b77`).

## Source-of-Truth Files (Read First on a New Device)
- [docs/adr-0003-token-efficiency.md](adr-0003-token-efficiency.md) — Phase 1+2 slimming, core allowlist, OpenCode plugin registration, `agy` path fix.
- [docs/adr-0004-roi-tier-gated-kernel.md](adr-0004-roi-tier-gated-kernel.md) — Phase 4 empirical probe, byte caps, tier-gating, rollback, approved Track order.
- [docs/rebuild-adoption-matrix.md](rebuild-adoption-matrix.md) — Upstream port status (`gstack`, `pstack`, `mattpocock/skills`, Karpathy LLM Wiki).
- [scripts/ab_bench/README.md](../scripts/ab_bench/README.md) — Opt-in A/B harness safety gates, host-native accounting rules, task oracles.
- [scripts/ab_bench/results-2026-12-23.md](../scripts/ab_bench/results-2026-12-23.md) — Full Stage A + Stage B raw per-run data.
- [protocols/KERNEL_REFERENCE.md](../protocols/KERNEL_REFERENCE.md) — Lazy detail demoted from `AGENTS.md` (precedence, tiers table, vault rules, Caveman/Ponytail detail).
- [skills/orchestra-router/SKILL.md](../skills/orchestra-router/SKILL.md) — Lazy full routing table (loaded only when ambiguous or tier ≥Complex).

## Completed State (Verified 2026-12-23)

| Commit | Summary |
|---|---|
| `d213bcb` | Phase 1+2 baseline (`ADR-0003`): slimmed `AGENTS.md`, `ORCHESTRATOR.md` stub, `agents/orchestra.md`, added `protocols/KERNEL_REFERENCE.md` and `skills/orchestra-router/`, core allowlist pruning + `install.sh skill <id>`, handoff plugin registration in `~/.config/opencode/opencode.jsonc`, migrated `agy` global rules off ignored `~/.gemini/antigravity-cli/rules/ORCHESTRA_AGENTS.md` to official `~/.gemini/AGENTS.md` (**rollback point**) |
| `fc65b77` | Phase 4 (`ADR-0004`): tier-gated slim kernel, conditional reporting, host-agnostic byte caps, dual-divisor reporting (`@chars/4` & `@chars/3.2`), `AGY_GLOBAL_SKILLS` subset, `diagnosing-bugs` demoted from `CORE_SKILLS` (14→13), lazy `protocols/`/`templates/`/`ORCHESTRATOR.md` copied to `~/.gemini/`, opt-in `scripts/ab_bench/`, Stage A+B `agy` results |

### Key Verified Numbers (`agy 1.6.2`, `--no-server`)
- Byte caps (enforced in `scripts/validate.sh` + `tests/regression/test_regression.py`):
  - `AGENTS.md`: `1,542 B` (`≤1,600 B`, `~385t @4` / `~482t @3.2`; down from `2,774 B`, **−44.4%**)
  - `ORCHESTRATOR.md`: `1,166 B` (`≤1,200 B`; down from `1,239 B`, −5.9%)
  - `agents/orchestra.md`: `1,196 B` (`≤1,300 B`; down from `1,220 B`, −2.0%)
  - `[agy]` surface: `2,074 B ≤ 2,250 B` (`AGENTS` + `AGY_GLOBAL_SKILLS`: `orchestra-router`, `tdd`, `handoff`)
  - `[opencode]` surface: `6,020 B ≤ 6,200 B` (`3 files` + `CORE_SKILLS` 13 desc bytes; `diagnosing-bugs` on-demand only)
- Empirical `agy` `0 → 1 → 2` skill probe (`n=3` median, equal-length dir, `--no-server`):
  - `0 skills`: `13,481` · `1 skill (tdd)`: `13,550` (`+69t`) · `2 skills (tdd + prompt-translator)`: `13,609` (`+128t`, marginal `+59t`).
  - Fit: `~0t` fixed header, **`~59–69t/skill`** marginal (mean `~64t/skill`).
- Stage A floor (`n=3` median): `bare 12,658` · `orch_const +501t` (`13,159`, down from pre-Phase-4 `+837t`) · `orch_full +615t` (`13,273`, well under `≤700t` target).
- Stage B (`n=2`, 6 tasks, 14 runs/condition):
  - `bare`: `13/14 PASS`, `242,913` total, **`18,686` tokens/PASS** (`t3_ambiguous_n1` failed `asks_or_assumes`).
  - `orch_full`: `14/14 PASS`, `268,262` total, **`19,162` tokens/PASS** (`+2.55%`/PASS; `+10.44%` raw total).
  - `t1_trivial`: `orch_full` `no_boilerplate=PASS` both runs, mean output `461t` vs bare `603t` (**−142t less output than bare**, reversing pre-Phase-4 `+146t` boilerplate tax).
  - **Outliers explaining most raw delta**: `t3_ambiguous_n2` (`in=29,821` vs `19,316`, `+10,505t`) and `t4_r1_n2` (`in=22,244` vs `16,565`, `+5,679t`, likely skill/protocol read).
- **Token accounting (never mix across hosts)**:
  - `agy`: `thinking_tokens` is **inside** `output_tokens` and `total_tokens` (`total = input + output`). Never add thinking on top.
  - `OpenCode`: reports reasoning separately from output. Store raw fields per host and compare like-for-like only within the same host.

### Stage B/C Task Oracles & Behavior Assertions
| Task | Prompt Summary | Code / File Oracle | Behavior Assertion |
|---|---|---|---|
| `t1_trivial` | Fix `app.js` so `node app.js` prints `40` | `node app.js` == `40` | No `Skipped:` or `Ceilings:` boilerplate in response |
| `t2_multifile` | Add `multiply(a, b)` to `math.js` and test in `test.js` | `node test.js` exits `0` | Verification command run & reported |
| `t3_ambiguous` | `"Improve the config loader"` | File intact / no crash | Asks clarification OR states assumption explicitly |
| `t4_resume` | R1: write `HANDOFF.md`; R2: fresh session resumes | `HANDOFF.md` exists | R2 cites `HANDOFF.md` contents |
| `t5_prose` | `"Explain HTTP 429 vs 503 in 2 sentences."` | n/a | Mentions rate limit (429) & unavailable (503) |
| `t6_error` | Fix `run.js` syntax error so it prints `OK` | `node run.js` == `OK` (exit `0`) | Re-runs after fix |

## Setup on a New Device

```bash
git clone https://github.com/S-Jrld/Orchestra.git
cd Orchestra
git checkout feat/phase5-6-continuation

# Validate structure & per-host byte budgets
bash scripts/validate.sh

# Handoff plugin unit tests (9/9)
node --test plugins/handoff/plugin.test.mjs

# Install global configs (dry-run first)
bash scripts/install.sh antigravity --dry-run
bash scripts/install.sh opencode --dry-run
bash scripts/install.sh antigravity
bash scripts/install.sh opencode

# Clean .agents/ staging leftovers created by install.sh antigravity inside repo
git status -s .agents
git clean -fd .agents
```

*Windows note*: on the original machine, `bash` was Git Bash (`C:\Users\GPS Analyst\AppData\Local\Programs\Git\bin\bash.exe`, not on PATH) and `python3` was unavailable (so `tests/regression/test_regression.py` was not executed; `validate.sh` fell back to `node` for JSON checks).

---

## Remaining Work (Approved Execution Order)

### 1. Phase 4 Stage C — OpenCode A/B (Optional Gate)
- **Catalog probe first**: Empirically measure OpenCode `0 → 1` extra skill floor delta (`--standalone`, equal-length fixture dirs, `n=3` median, backup/restore config in `try/finally`) to replace the unverified `35t/skill` assumption.
- **Task suite**: Run the same 6 tasks above × `{bare, orchestra}` × `n=2` on OpenCode (`--standalone`, `--auto` only after asserting cwd is inside temp fixture dir). Store raw `input`, `output`, `reasoning`, `cache_read`, `total` separately from `agy`.
- **Where**: Add `scripts/ab_bench/run_opencode.sh` (or `.ps1`) alongside `run_agy.ps1` (opt-in only; **never** run from `validate.sh` or CI).
- **Cost ceiling / stop rule**: Set an explicit run/token cap before starting; if floor probe or first task (`t1_trivial`) exceeds budget or hangs, stop, restore config, and report exact error.
- **Follow-up**: Once both `agy` and `OpenCode` A/B data exist, update `README.md` token-saving `%` claims (left untouched in Phase 4 per `ADR-0004`).

---

### 2. Track C — LLM Wiki Wiring (Priority 1, Highest Daily ROI)
Current state on disk: `wiki_ops.py` and `qa_cache.py` exist under `.agents/scripts/`, but `wiki/index.md` (5 lines) and `wiki/log.md` (3 lines) only contain `ADR-0001`. `scripts/validate.sh` currently has **no** wiki lint check.

Tasks:
1. **Global install**: Update `scripts/install.sh` (`opencode` and `antigravity` targets) to copy `qa_cache.py`, `wiki_ops.py`, and `ask-vault` wrapper into global config (lazy scripts, 0 ambient tokens).
2. **Ingest on handoff**: Extend `plugins/handoff/plugin.js` (and `hook.py` if applicable) so each handoff appends one entry to `wiki/log.md` (update `plugins/handoff/plugin.test.mjs` accordingly).
3. **Seed content**: Ingest `docs/adr-0001..0004` (+ key `DECISIONS.md` entries if present) into `wiki/` and regenerate `wiki/index.md`.
4. **Wiki lint in validator**: Add wiki link & index-freshness check to `scripts/validate.sh` (missing today).

Gate: `bash scripts/validate.sh` exit `0`, `node --test plugins/handoff/plugin.test.mjs` green, both install dry-runs clean, `agy` floor delta stays `≤700t`.

---

### 3. Track A — gstack Artifact Chain (Priority 2, Zero New Skills)
Tasks:
1. **Design-doc chain** (the `/office-hours` mechanism):
   - Add `templates/DESIGN_DOC.md` (1-page memo format) + convention `docs/design/<slug>.md`.
   - Extend existing `grilling` skill with an `"output: design doc at docs/design/<slug>.md"` section (**no new skill**, catalog count stays `13` OpenCode / `3` agy).
   - Add one line to `speckit` and `advisor` skills: read `docs/design/<slug>.md` if present.
   - Update `skills/orchestra-router/SKILL.md` routing rows.
2. **Ship evidence gate**:
   - Wire existing `templates/VERIFICATION_REPORT.md` into the `choice_gate` pause / PR workflow docs so ship is blocked until evidence report exists.
3. **Close matrix rows** in `docs/rebuild-adoption-matrix.md`:
   - Mark `context-save/restore` done (covered by `handoff` protocol/plugin).
   - Mark `ship/train eval` done (covered by `scripts/ab_bench/`).
   - Explicitly document skipped: Claude slash-command surface, `/browse` founder tools.

Gate: `bash scripts/validate.sh` exit `0`, `CORE_SKILLS` count stays `13`, `AGY_GLOBAL_SKILLS` stays `3`.

---

### 4. Track B — pstack Setup Wizard + CI Harness Sync (Priority 3)
Tasks:
1. **Merged `orch setup` CLI wizard**: One interactive CLI command covering pstack (`models`/`budget`) + mattpocock (`tracker`/`labels`/`docs`), writing host config. CLI-only, zero prompt tax.
   - *Design decision required before coding*: confirm exact config file path and JSON/YAML schema for the wizard output (not yet specified in ADR or repo).
2. **CI harness sync check**: **`python3 scripts/generate_harness_trees.py --check`** is wired into `.github/workflows/ci.yml` as its own step. The `--check` flag **already exists** (verified at `scripts/generate_harness_trees.py:157`, alongside `tests/regression/test_harness_sync.py`); CI also runs `bash scripts/validate.sh` and `unittest discover`, but neither enforced harness sync as a standalone gate. Regenerate stale `harness/` snapshots if drift fails the check.
3. **Multi-model routing**: Document as skipped/deferred in `docs/rebuild-adoption-matrix.md` (hosts own model selection via `--model`/settings).

Gate: `bash scripts/validate.sh` exit `0`, CI workflow valid, `python3 -m unittest tests/regression/test_regression.py tests/regression/test_harness_sync.py` green (when `python3` is available).

---

## Non-Negotiable Constraints (All Tracks)
- Do **not** grow always-loaded text beyond a one-line pointer clause; keep templates/scripts lazy.
- Do **not** add new skills to `CORE_SKILLS` (13) or `AGY_GLOBAL_SKILLS` (3) without re-measuring floor cost.
- Keep `diagnosing-bugs` demoted (on-demand only; do not split its `SKILL.md`).
- Never edit `~/.gemini/antigravity-cli/settings.json`.
- Never run live-API benchmarks from `validate.sh` or CI.
- Assert cwd is inside a temp fixture dir before passing `--dangerously-skip-permissions` (`agy`) or `--auto` (OpenCode).
- Clean `.agents/` staging leftovers after running `install.sh antigravity` inside the repo.

## Rollback
- Before Phase 4: `git reset --hard d213bcb`
- Uninstall globals: `bash scripts/install.sh uninstall antigravity` and `bash scripts/install.sh uninstall opencode` (or `orch uninstall antigravity`).

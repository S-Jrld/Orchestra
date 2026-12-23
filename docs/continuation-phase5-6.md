# Continuation Plan: Phase 4 Stage C + Phase 5–6 (Tracks C → A → B)

> Handoff document for continuing Orchestra development on another device.
> Branch: `feat/phase5-6-continuation` (branched from `feat/token-efficiency` at `fc65b77`).

## Completed State (Verified 2026-12-23)

| Commit | Summary |
|---|---|
| `d213bcb` | Phase 1+2 baseline (`ADR-0003`): slim always-loaded surface, core allowlist, honest budgets (**rollback point**) |
| `fc65b77` | Phase 4 (`ADR-0004`): tier-gated slim kernel, byte caps, `agy` global subset, opt-in A/B harness, Stage A+B results |

### Key Verified Numbers (`agy 1.6.2`, `--no-server`)
- Byte caps (enforced in `scripts/validate.sh` + `tests/regression/test_regression.py`):
  - `AGENTS.md`: `1,542 B` (`≤1,600 B`, `~385t @4` / `~482t @3.2`)
  - `ORCHESTRATOR.md`: `1,166 B` (`≤1,200 B`)
  - `agents/orchestra.md`: `1,196 B` (`≤1,300 B`)
  - `[agy]` surface: `2,074 B ≤ 2,250 B` (`AGENTS` + `AGY_GLOBAL_SKILLS`: `orchestra-router`, `tdd`, `handoff`)
  - `[opencode]` surface: `6,020 B ≤ 6,200 B` (`3 files` + `CORE_SKILLS` 13 desc bytes; `diagnosing-bugs` demoted to on-demand)
- Empirical `agy` `0 → 1 → 2` skill probe: `~0t` fixed header, `~59–69t/skill` marginal (`~64t/skill` mean).
- Stage A floor (`n=3` median): `bare 12,658` · `orch_const +501t` (`13,159`) · `orch_full +615t` (`13,273`, target `≤700t`).
- Stage B (`n=2`, 6 tasks): `bare 13/14 PASS` (`18,686` tok/PASS) · `orch_full 14/14 PASS` (`19,162` tok/PASS, `+2.55%`/PASS). `t1_trivial` output flipped from `+146t` boilerplate tax to **`−142t` less output than bare** (`no_boilerplate=PASS`).
- Token accounting note: on `agy`, `thinking_tokens` is **inside** `output_tokens` and `total_tokens` (`total = input + output`). On `OpenCode`, reasoning is reported separately. Never mix definitions across hosts.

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
```

---

## Remaining Work (Approved Execution Order)

### 1. Phase 4 Stage C — OpenCode A/B (Optional Gate)
- **What**: Run the same 6 tasks × `{bare, orchestra}` × `n=2` on OpenCode (`--standalone`), storing raw `input`, `output`, `reasoning`, `cache_read`, `total` separately from `agy`.
- **Where**: Extend `scripts/ab_bench/` (opt-in only; **never** run from `validate.sh` or CI).
- **Also verify**: Empirically probe OpenCode catalog cost (`0 → 1` extra skill) to replace the unverified `35t/skill` assumption.
- **Follow-up**: Once both `agy` and `OpenCode` A/B data exist, update `README.md` token-saving `%` claims (currently left untouched per `ADR-0004`).

---

### 2. Track C — LLM Wiki Wiring (Priority 1, Highest Daily ROI)
Current state on disk: `wiki_ops.py` and `qa_cache.py` exist under `.agents/scripts/`, but `wiki/index.md` (5 lines) and `wiki/log.md` (3 lines) only contain `ADR-0001`. `scripts/validate.sh` currently has **no** wiki lint check.

Tasks:
1. **Global install**: Update `scripts/install.sh` (`opencode` and `antigravity` targets) to copy `qa_cache.py`, `wiki_ops.py`, and `ask-vault` wrapper into global config (lazy scripts, 0 ambient tokens).
2. **Ingest on handoff**: Extend `plugins/handoff/plugin.js` (and `hook.py` if applicable) so each handoff appends one entry to `wiki/log.md` (update `plugins/handoff/plugin.test.mjs` accordingly).
3. **Seed content**: Ingest `docs/adr-0001..0004` (+ key `DECISIONS.md` entries if present) into `wiki/` and regenerate `wiki/index.md`.
4. **Wiki lint in validator**: Add wiki link & index-freshness check to `scripts/validate.sh`.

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
1. **Merged `orch setup` CLI wizard**: One interactive CLI command covering pstack (models/budget) + mattpocock (tracker/labels/docs), writing host config. CLI-only, zero prompt tax.
2. **CI harness sync check**: Add `python3 scripts/generate_harness_trees.py --check` (or equivalent flag check) to `.github/workflows/ci.yml` — currently missing (CI only runs `bash scripts/validate.sh`). Regenerate stale harness snapshots if needed.
3. **Multi-model routing**: Document as skipped/deferred in `docs/rebuild-adoption-matrix.md` (hosts own model selection via `--model`/settings).

Gate: `bash scripts/validate.sh` exit `0`, CI workflow valid, `tests/regression/test_regression.py` passes (when `python3` is available).

---

## Non-Negotiable Constraints (All Tracks)
- Do **not** grow always-loaded text beyond a one-line pointer clause; keep templates/scripts lazy.
- Do **not** add new skills to `CORE_SKILLS` (13) or `AGY_GLOBAL_SKILLS` (3) without re-measuring floor cost.
- Keep `diagnosing-bugs` demoted (on-demand only; do not split its `SKILL.md`).
- Never edit `~/.gemini/antigravity-cli/settings.json`.
- Never run live-API benchmarks from `validate.sh` or CI.
- Clean `.agents/` staging leftovers after running `install.sh antigravity` inside the repo.

## Rollback
- Before Phase 4: `git reset --hard d213bcb`
- Uninstall globals: `bash scripts/install.sh uninstall antigravity` and `bash scripts/install.sh uninstall opencode`

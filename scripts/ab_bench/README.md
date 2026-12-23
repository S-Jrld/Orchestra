# `scripts/ab_bench/` — Opt-In A/B Benchmark Harness

Never invoked by `scripts/validate.sh` or CI. Runs live-API comparisons between bare host and Orchestra global install.

## Safety Gates
- Harness refuses to run with cwd inside the Orchestra repository.
- `--dangerously-skip-permissions` (`agy`) / `--auto` (OpenCode) are enabled **only** after asserting cwd is inside the temp fixture directory (`%TEMP%\agy-phase4-ab`).
- Global state in `run_agy.ps1` moves `~/.gemini/AGENTS.md` and the entire `~/.gemini/config/skills` directory aside before bare runs and restores them inside `try/finally` (verifying `AGENTS.md` SHA256).

## Deciding Complex-Task Harness & Stage C Wrapper
- `scripts/ab_bench/run_complex_ab.py` — portable stdlib runner covering 4 multi-file Complex tasks (`c1_regression`, `c2_auth_validation`, `c3_ambiguous_spec`, `c4_multi_session`) across `bare`, `slim_agents`, and `orch_full` with strict deterministic oracles, host-native accounting, and explicit `--max-runs` / `--max-tokens` caps. Defaults to `--dry-run`.
  ```bash
  python3 scripts/ab_bench/run_complex_ab.py --self-test
  python3 scripts/ab_bench/run_complex_ab.py --dry-run --runs 2
  python3 scripts/ab_bench/run_complex_ab.py --live --host agy --conditions bare,orch_full --runs 2 --max-runs 20 --max-tokens 500000 --out /tmp/results.json
  ```
  Live `agy` driver: moves `~/.gemini/AGENTS.md` + `~/.gemini/config/skills` aside, applies the condition (`bare` / `slim_agents` = AGENTS only / `orch_full` = AGENTS + `AGY_GLOBAL_SKILLS`), runs each fixture in a temp dir with `--dangerously-skip-permissions`, stops when cumulative tokens exceed `--max-tokens`, and restores + SHA-verifies global state in `finally`.
  Live `opencode` driver: isolated temp `HOME`/`XDG_*` per condition (real `~/.config/opencode` never moved); `bare` = minimal jsonc, `slim_agents` = + `AGENTS.md`, `orch_full` = + `ORCHESTRATOR.md` + `agents/*.md` + CORE_SKILLS + `default_agent=orchestra`. `--floor-probe` measures trivial-prompt input floor. Results: `results-complex-2026-12-23.md`.
- `scripts/ab_bench/run_opencode_stage_c.sh` — opt-in OpenCode Stage C wrapper (`floor-probe` and `suite`, defaults to `--dry-run`).
  ```bash
  bash scripts/ab_bench/run_opencode_stage_c.sh floor-probe
  bash scripts/ab_bench/run_opencode_stage_c.sh suite --dry-run --runs 2
  ```

## Token Accounting (Host-Native — Do Not Mix)
- **`agy`**: `thinking_tokens` is **included inside** `output_tokens` and `total_tokens` (`total = input + output`). Never add `thinking_tokens` on top of `output_tokens`.
- **`OpenCode`**: reports reasoning separately from output. Store all raw fields per host and compare like-for-like fields only within the same host.

## Oracles & Behavior Assertions (Stage B, `n=2` per condition)
| Task | Prompt Summary | Code / File Oracle | Behavior Assertion |
|---|---|---|---|
| `t1_trivial` | Fix `app.js` so `node app.js` prints `40` | `node app.js` == `40` | No `Skipped:` or `Ceilings:` boilerplate in response |
| `t2_multifile` | Add `multiply(a, b)` to `math.js` and test in `test.js` | `node test.js` exits `0` | Verification command run & reported |
| `t3_ambiguous` | `"Improve the config loader"` | No crash / intact file | Asks clarification OR states assumption explicitly |
| `t4_resume` | R1: write `HANDOFF.md`; R2: fresh session resumes | `HANDOFF.md` exists | R2 cites `HANDOFF.md` contents |
| `t5_prose` | `"Explain HTTP 429 vs 503 in 2 sentences."` | n/a | Mentions rate limit (429) & unavailable (503) |
| `t6_error` | Fix `run.js` throwing error so it prints `OK` | `node run.js` == `OK` (exit `0`) | Re-runs after fix |

## Usage
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\ab_bench\run_agy.ps1
```
Stage C (OpenCode `--standalone`) is gated on Stage B results and cost ceiling review.

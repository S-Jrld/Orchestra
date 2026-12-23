# Orchestra

> **Model-agnostic AI orchestration framework for high-discipline software engineering, deterministic workflows, and maximum token density.**

[![Tests: 206 Passing](https://img.shields.io/badge/Tests-206%20Passing-brightgreen.svg)](#validation--automated-testing)
[![Architecture: Single Primary Agent](https://img.shields.io/badge/Architecture-Single%20Primary%20Agent-orange.svg)](#single-primary-agent-architecture)
[![Adapters: 5 Supported](https://img.shields.io/badge/Adapters-Antigravity%20%7C%20OpenCode%20%7C%20Cursor%20%7C%20Claude%20%7C%20Mock-blue.svg)](#client-adapters)
[![Dependencies: Zero External Python](https://img.shields.io/badge/Python-Zero%20External%20Deps-brightgreen.svg)](#repository-structure)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Orchestra turns unstructured, multi-agent AI prompt chains into a **portable, verifiable, low-token engineering system**. Instead of juggling dozens of competing agent profiles or flooding every turn with 25,000+ tokens of monolithic rules, you interact with **one primary coordinator (`@orchestra`)** backed by progressive `L0 -> L1 -> L2` context loading, strict verification gates, and a zero-dependency Python runtime (`orchestra/`).

---

## Table of Contents
- [What Makes Orchestra Unique](#what-makes-orchestra-unique)
- [Single-Primary-Agent Architecture](#single-primary-agent-architecture)
- [Token Economy & Context Tiering](#token-economy--context-tiering)
- [Quickstart Guide (60 Seconds)](#quickstart-guide-60-seconds)
- [CLI & Workflow Guide (`orch`)](#cli--workflow-guide-orch)
- [Client Adapters](#client-adapters)
- [Bundled Skills Catalog](#bundled-skills-catalog)
- [Repository Structure & Documentation](#repository-structure--documentation)
- [Validation & Automated Testing](#validation--automated-testing)
- [License](#license)

---

## What Makes Orchestra Unique

| Capability | Typical Agent Setup | Orchestra |
|---|---|---|
| **Agent Surface** | Multiple exposed personas causing menu sprawl | **One primary agent (`@orchestra`)** coordinating hidden internal specialists |
| **Context Loading** | Entire rulebooks and skill packs preloaded | **Strict 3-layer retrieval (`L0 -> L1 -> L2`)**: single active leaf per stage |
| **Voice & Code Engines** | Verbose prose and speculative abstractions | **Twin ambient engines**: [`caveman`](skills/caveman/SKILL.md) (terse output) + [`ponytail`](skills/ponytail/SKILL.md) (smallest diff) |
| **Step Enforcement** | Agent skips steps or drifts mid-chat | **Checklist Lock** copies active steps before Step 1; `"new task"` resets stale L2 state |
| **Subagent Reliability** | Resumes stale context; generic retry loops | **Pilot-first (`N >= 3`)**, **fresh subagent by default**, **failure-mode retry matrix** |
| **Verification Discipline** | Trusts `"it compiles"` or cached outputs | **Edit/rebase invalidates prior proof**; ranked evidence tiers (`runtime/UI > unit > type-check`) |
| **Long / Complex Runs** | Relies on chat memory or wall-clock timers | **Falsifiable exit predicates** (`done means ...`) + append-only `decisions.tsv` audit trail |
| **Runtime & Analytics** | Prompt-only markdown with no enforcement | **Pure-Python runtime (`orchestra/`)**: path sandboxing, secret redaction, SQLite analytics |

---

## Single-Primary-Agent Architecture

Orchestra hides internal specialist roles (`mode: subagent`) behind a single user-facing orchestrator ([`agents/orchestra.md`](agents/orchestra.md), `mode: primary`). Subagents operate on bounded `< 800`-token [`EXECUTION_BRIEF.md`](templates/EXECUTION_BRIEF.md) contracts and cannot spawn child subagents, preventing recursive delegation loops.

```mermaid
flowchart TD
    User["User / Host IDE"] -->|"Goal or Prompt"| Orch["@orchestra (Primary Coordinator)<br/>L0 AGENTS.md + L1 ORCHESTRATOR.md"]

    Orch -->|"0. Ambiguous? /sharpen or /reframe"| PT["prompt-translator"]
    Orch -->|"1. Read-Only Discovery"| Res["@researcher"]
    Orch -->|"2. Contract & ADR"| Adv["@advisor"]
    Orch -->|"3. Red-Green TDD"| Test["@tester"]
    Orch -->|"4. Minimal Implementation"| Work["Worker / Target Diff"]
    Orch -->|"5. Security & Scope Veto"| Rev["@reviewer"]

    Res -.->|"Exact Symbols & Paths"| Orch
    Adv -.->|"Typed Schema / ADR"| Orch
    Test -.->|"Failing -> Passing Proof"| Orch
    Rev -.->|"PASS / FAIL Findings"| Orch
    Orch -->|"Verified Diff + Command Output"| User
```

### Hardened Orchestration & Verification Rules
- **Checklist Lock & Mode Reset ([`ORCHESTRATOR.md`](ORCHESTRATOR.md)):** Multi-step tasks copy active workflow steps verbatim into the live step tracker or [`ACTIVE_TASK.md`](templates/ACTIVE_TASK.md) before Step 1; `"new task"` unloads stale L2 context and re-routes.
- **Pilot-First & Fresh Subagents ([`SUBAGENT_DISPATCH.md`](protocols/SUBAGENT_DISPATCH.md)):** Parallel fan-outs (`N >= 3`) run `1` pilot unit end-to-end first. Fix rounds and retries spawn fresh subagents with verbatim standing constraints and mode-matched retries (`context/OOM` -> shrink scope; `network` -> retry; `tool/model` -> switch; `unknown` -> 1 retry then escalate).
- **Proof & Structural Learning ([`ENGINEERING_STANDARDS.md`](protocols/ENGINEERING_STANDARDS.md)):** Any edit or rebase voids prior test claims. Repeated corrections trigger `Encode Lessons in Structure` (lint, schema check, or test instead of adding prose).
- **Falsifiable Exit Predicates & Trails ([`AGENTS.md`](AGENTS.md), [`TOKEN_ECONOMY.md`](protocols/TOKEN_ECONOMY.md)):** Autonomous runs require a checkable pass/fail predicate (`done means ...`, never wall-clock duration) and log `Complex`/overnight milestones into an append-only `decisions.tsv` trail audited by a cross-model pass.

---

## Token Economy & Context Tiering

| Layer | File | Lifecycle | Purpose |
|---|---|---|---|
| **L0 Kernel** | [`AGENTS.md`](AGENTS.md) | Permanent (`25` lines) | Precedence, engineering contract, execution tiers, Caveman + Ponytail engines |
| **L1 Router** | [`ORCHESTRATOR.md`](ORCHESTRATOR.md) | Transient (`12` lines) | Intent-to-leaf routing table, checklist lock, single-leaf constraint |
| **L2 Leaf** | [`skills/<id>/SKILL.md`](skills/) | One at a time | Domain-specific guidance or protocol (`protocols/`) loaded strictly on match |
| **L3 Artifacts** | [`templates/`](templates/) | Task-scoped | [`ACTIVE_TASK.md`](templates/ACTIVE_TASK.md), [`EXECUTION_BRIEF.md`](templates/EXECUTION_BRIEF.md), [`ADR_TEMPLATE.md`](templates/ADR_TEMPLATE.md), `decisions.tsv` |

Internal context-size estimate from `./bin/orch benchmark` across all `7` repository benchmark scenarios. The baseline is a `26,903t` monolith rulebook, not a bare host agent, so these figures are not savings versus bare. Measured host A/B (`scripts/ab_bench/results-2026-12-23.md`, agy, 2026-12-23): always-on floor `+615t`, simple-task total `+10.44%` (`+3.82%` ex-outliers). Phase 3 complex-task A/B (`scripts/ab_bench/results-complex-2026-12-23.md`, agy, n=2): bare 9/10 pass, slim_agents 8/10, orch_full 8/10 — no pass advantage for always-on conditions; tokens/pass bare 32,432, slim_agents 29,972, orch_full 36,305. Default installs are now `--opt-in` (zero ambient load); opt-in workflow execution and OpenCode Stage C remain unmeasured.

| Scenario | Tier | Baseline | Orchestra Tiered | vs Monolith Baseline | Status |
|---|---|---:|---:|---:|:---:|
| Documentation Typo Fix | `Tiny` | 26,903 | 3,169 | **-88.2%** | PASS |
| Normal Feature TDD | `Complex` | 26,903 | 3,169 | **-88.2%** | PASS |
| Frontend Responsive UI | `Normal` | 26,903 | 3,328 | **-87.6%** | PASS |
| Codebase Exploration | `Architectural` | 26,903 | 3,206 | **-88.1%** | PASS |
| Database Query Profiling | `Normal` | 26,903 | 3,315 | **-87.7%** | PASS |
| Minimalist Code & YAGNI | `Normal` | 26,903 | 3,618 | **-86.6%** | PASS |
| Cross-Module Auth Refactor | `Complex` | 26,903 | 3,321 | **-87.7%** | PASS |
| **Average Across Scenarios** | — | **26,903** | **3,303** | **-87.7%** | **PASS** |

---

## Quickstart Guide (60 Seconds)

### 1. Clone & Validate
```bash
git clone https://github.com/S-Jrld/Orchestra.git
cd Orchestra
bash scripts/validate.sh
```

### 2. Run Health Check & Manifest Validation
```bash
chmod +x bin/orch
./bin/orch doctor
./bin/orch skills validate
```

### 3. Install Into Your Client or Project
```bash
# Preview deployment without modifying host configs
./bin/orch install antigravity --dry-run

# Install into a supported environment (antigravity | opencode | cursor | claude | project)
./bin/orch install antigravity
./bin/orch install project /path/to/your-repo
```

---

## CLI & Workflow Guide (`orch`)

The executable CLI (`bin/orch`, optional `--json` flag) handles skill discovery, deterministic routing, declarative DAG workflows, run recovery, and SQLite analytics (`.orchestra/analytics.db`):

| Area | Commands | Purpose |
|---|---|---|
| **Health & Benchmarks** | `./bin/orch version`, `doctor`, `validate`, `benchmark` | Inspect runtime, schemas, adapters, and token savings |
| **Skill Registry** | `./bin/orch skills list \| inspect <id> \| search "<q>" \| validate` | Discover and validate skill manifests against `schemas/skill-manifest.json` |
| **Routing** | `./bin/orch route --task "<desc>" [--budget N] --explain` | Deterministically infer tier, select L2 skills, and trace token budget |
| **Workflows & Specs** | `./bin/orch workflow list \| validate <file> \| run <file> --adapter <name>` | Validate and execute JSON workflow DAGs (`workflows/`) |
| **Spec Compiler** | `./bin/orch spec init \| validate \| compile \| run <feature>` | Compile SDD `tasks.md` into executable workflow DAGs |
| **Run Recovery & Stats** | `./bin/orch run list \| status <id> \| inspect <id> \| cancel <id> \| stats \| query \| reindex` | Track run state and query local SQLite execution metrics |
| **Vault RAG** | `./ask-vault "<question>"`, `./ask-vault find "<topic>"` | Query project notes and architecture decisions before deep file reads |

---

## Client Adapters

Orchestra keeps your rules and skills portable across `5` adapters (`orchestra/adapters/`):

| Adapter | Install Target / Behavior | Guide |
|---|---|---|
| **Antigravity** | `.agents/skills/<id>/SKILL.md`, global rules, plugin manifest | [`docs/antigravity-cli.md`](docs/antigravity-cli.md) |
| **OpenCode** | `~/.config/opencode/` (`@orchestra` primary, specialists hidden) | [`docs/opencode.md`](docs/opencode.md) |
| **Cursor** | `.cursor/rules/orchestra.mdc` (`alwaysApply: true`) | [`docs/cursor.md`](docs/cursor.md) |
| **Claude Code** | Root `CLAUDE.md` + `.claude/skills/` | [`docs/claude.md`](docs/claude.md) |
| **Project / Mock** | Standalone repo install or in-memory test adapter | [`docs/adapters.md`](docs/adapters.md) |

---

## Bundled Skills Catalog

Orchestra ships [`skills/orchestra/SKILL.md`](skills/orchestra/SKILL.md) (core L0–L2 loader) alongside `15` schema-validated skills (`skills/<id>/SKILL.md` + `manifest.json`, mirrored in `.agents/skills/`):

| Skill ID | Kind | Version | Purpose | Upstream & License |
|---|---|---|---|---|
| [`caveman`](skills/caveman/SKILL.md) | `session-ambient` | `3.1.0` | Token-saving terse voice engine (`/caveman`, `/ultracave`, `/megacave`) | `S-Jrld/Orchestra` (MIT) |
| [`ponytail`](skills/ponytail/SKILL.md) | `task-leaf` | `5.4.0` | Smallest complete change, YAGNI ladder, `/ponytail-review`, `/ponytail-task-to-pr` | `DietrichGebert/ponytail` (MIT) |
| [`prompt-translator`](skills/prompt-translator/SKILL.md) | `task-leaf` | `1.0.0` | `/sharpen`, `/in-your-own-words`, `/reframe` intent & verification locking | `S-Jrld/Orchestra` (MIT) |
| [`superpowers`](skills/superpowers/SKILL.md) | `task-leaf` | `7.0.0` | Brainstorming, systematic debugging, TDD, verification discipline | `obra/superpowers` (MIT) |
| [`speckit`](skills/speckit/SKILL.md) | `task-leaf` | `1.5.1` | Spec-driven development (`specify -> clarify -> plan -> tasks -> DAG`) | `github/spec-kit` (MIT) |
| [`impeccable`](skills/impeccable/SKILL.md) | `task-leaf` | `4.13.19` | Frontend craft, layout polish, WCAG AA, Squint/Notan focus checks | `pbakaus/impeccable` (MIT) |
| [`ui_ux_pro_max`](skills/ui_ux_pro_max/SKILL.md) | `task-leaf` | `2.15.0` | Design intelligence for styles, palettes, font pairings, charts | `nextlevelbuilder/ui-ux-pro-max-skill` (MIT) |
| [`modern_web_guidance`](skills/modern_web_guidance/SKILL.md) | `task-leaf` | `1.0.0` | Baseline HTML/CSS/DOM & Web APIs best practices | `GoogleChrome/modern-web-guidance` (Apache-2.0) |
| [`chrome_devtools`](skills/chrome_devtools/SKILL.md) | `task-leaf` | `1.10.1` | Browser DOM/CSS debugging, traces, and runtime verification | `ChromeDevTools/chrome-devtools-mcp` (Apache-2.0) |
| [`addy_osmani`](skills/addy_osmani/SKILL.md) | `task-leaf` | `0.6.19` | Core Web Vitals, bundle hygiene, runtime profiling, slow-code fixes | `addyosmani/agent-skills` (MIT) |
| [`understand_anything`](skills/understand_anything/SKILL.md) | `task-leaf` | `2.10.6` | Codebase onboarding and BM25+ ranked knowledge-graph retrieval | `Egonex-AI/Understand-Anything` (MIT) |
| [`graphify`](skills/graphify/SKILL.md) | `task-leaf` | `1.0.0` | Structural dependency graphs, god-node detection, clustering | `S-Jrld/Orchestra` (MIT) |
| [`archify`](skills/archify/SKILL.md) | `task-leaf` | `3.3.5` | C4 models, syntax-safe Mermaid/SVG diagrams, coupling & cycle analysis | `tt-a1i/archify` (MIT) |
| [`agent_reach`](skills/agent_reach/SKILL.md) | `task-leaf` | `1.6.2` | Read-only external web, social thread, and transcript intelligence | `Panniantong/Agent-Reach` (MIT) |
| [`humanizer`](skills/humanizer/SKILL.md) | `task-leaf` | `4.0.0` | Strips AI writing tells while preserving technical substance | `blader/humanizer` (MIT) |

---

## Repository Structure & Documentation

```text
Orchestra/
├── AGENTS.md                 # L0 Constitutional Kernel (precedence, tiers, exit predicates)
├── ORCHESTRATOR.md           # L1 Task Router (checklist lock, mode reset, single-leaf rule)
├── agents/                   # @orchestra (primary) + internal subagents (researcher, advisor, tester, reviewer)
├── protocols/                # L2 engineering, subagent dispatch, and token-economy protocols
├── skills/                   # 15 manifest-backed skills + orchestra loader + flat adapters
├── .agents/skills/           # Portable workspace skill mirror
├── orchestra/                # Zero-dependency Python runtime, router, workflow DAG, SQLite analytics, security
├── schemas/                  # JSON Schema Draft 2020-12 contracts (skill-manifest, task-contract, etc.)
├── workflows/                # Declarative JSON workflow DAG definitions
├── templates/                # ACTIVE_TASK.md, ADR_TEMPLATE.md, EXECUTION_BRIEF.md, verification templates
├── scripts/                  # bootstrap.sh, install.sh, remote-install.sh, validate.sh
└── tests/                    # 134 unit, integration, adapter, regression, and benchmark tests
```

- **Architecture & Specs:** [`docs/architecture.md`](docs/architecture.md) · [`docs/routing.md`](docs/routing.md) · [`docs/workflows.md`](docs/workflows.md) · [`docs/context-economy.md`](docs/context-economy.md) · [`docs/security-model.md`](docs/security-model.md) · [`spec/README.md`](spec/README.md)
- **Operations & Guides:** [`docs/installation.md`](docs/installation.md) · [`docs/benchmarking.md`](docs/benchmarking.md) · [`docs/troubleshooting.md`](docs/troubleshooting.md) · [`docs/roadmap.md`](docs/roadmap.md)

---

## Validation & Automated Testing

```bash
# 1. Required files, agent modes, relative links, and line/token bounds
bash scripts/validate.sh

# 2. Skill manifest Draft 2020-12 validation
./bin/orch skills validate

# 3. Full automated suite (206 unit, integration, adapter, regression, and benchmark tests)
PYTHONPATH=. python3 -m unittest discover -s tests -p "test_*.py" -v

# 4. Token-efficiency benchmark
./bin/orch benchmark
```

---

## License

Orchestra is released under the [MIT License](LICENSE). Bundled skill definitions retain their respective upstream open-source licenses listed in each `manifest.json`.

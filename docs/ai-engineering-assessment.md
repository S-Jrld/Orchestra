# Orchestra AI Engineering Assessment & Evaluation

**Assessment Date:** 2026-12-05  
**Repository:** `/home/lnxjs/Orchestra`  
**Empirical Baseline:**
- `bash scripts/validate.sh`: **PASS** (`AGENTS.md`: 91 lines / ~1049 tokens; `ORCHESTRATOR.md`: 59 lines / ~809 tokens)
- `python3 -m orchestra.cli --help`: **PASS** (16 CLI subcommands active)
- `./ask-vault --stats`: **PASS** (`434` notes, `3633` chunks, `110` sessions, `0` Q&A, `0` glossary, `6548.0 KB`)
- `python3 -m pytest -q`: **NOT RUN** (`pytest` not installed in system Python)

---

## 1. Executive Summary & Maturity Scorecard

Orchestra is a **production-grade, local-first AI orchestration framework** that goes well beyond basic prompt engineering. Its strongest differentiators are **token-economy discipline (L2)**, **deterministic DAG workflows (L5)**, and **local FTS5 RAG (L3)**.

| Level | AI Engineering Domain | Maturity | Key Orchestra Assets |
|---|---|---|---|
| **L1** | Prompting & Personas | **High (4.5/5)** | `AGENTS.md`, `agents/*.md`, `skills/*.md` |
| **L2** | Context Window Engineering | **Very High (5/5)** | `ORCHESTRATOR.md`, `protocols/TOKEN_ECONOMY.md`, `orchestra/context/`, `orchestra/budget/` |
| **L3** | RAG & Episodic Memory | **High (4/5)** | `ask-vault`, `.agents/scripts/qa_cache.py` (SQLite FTS5 + WAL), `ACTIVE_TASK.md` |
| **L4** | Tool Use, Adapters & Security | **High (4/5)** | `orchestra/adapters/`, `orchestra/security/`, `skills/` |
| **L5** | Deterministic Workflows & DAGs | **High (4.5/5)** | `orchestra/workflow/`, `orchestra/spec/`, `workflows/` |
| **L6** | Multi-Agent Orchestration | **High (4/5)** | `protocols/SUBAGENT_DISPATCH.md`, `orchestra/reconciliation/`, `orchestra/pr/` |
| **L7** | Evaluation & Governance | **Medium-High (3.5/5)** | `orchestra/benchmark/`, `orchestra/validator.py`, `scripts/validate.sh`, `tests/` |

---

## 2. Level-by-Level Assessment

### L1: Prompting & Personas — **4.5/5**
- **Implementation:** `AGENTS.md` enforces an L0 Constitution combining **Caveman** (terse output, zero fluff) and **Ponytail** (minimal diff, YAGNI). Role-specific prompts live in `agents/` (`orchestra.md`, `researcher.md`, `advisor.md`, `tester.md`, `reviewer.md`).
- **Strengths:** Clear precedence rules (`USER > CONSTITUTION > PROJECT FACTS > PROTOCOLS > GENERAL`), explicit stop rules, and non-negotiable security/testing gates.
- **Gaps:** `AGENTS.md` is currently **91 lines** (1 line over the 90-line target flagged by `scripts/validate.sh`).

### L2: Context Window Engineering — **5/5**
- **Implementation:** 3-tier lazy retrieval (`L0 AGENTS.md` -> `L1 ORCHESTRATOR.md` -> `L2 skills/`), backed by `orchestra/context/`, `orchestra/budget/`, and `protocols/TOKEN_ECONOMY.md`.
- **Strengths:** Keeps always-loaded context under ~1,860 tokens (`1049 + 809`). Skills and protocols are loaded strictly on demand.
- **Gaps:** None significant; this is Orchestra's most mature layer.

### L3: RAG & Episodic Memory — **4/5**
- **Implementation:** `ask-vault` + `.agents/scripts/qa_cache.py` provides sub-second SQLite FTS5 + WAL search across markdown chunks, note frontmatter, and agent transcripts, with `mtime`-based incremental auto-sync. `ACTIVE_TASK.md` externalizes working state.
- **Strengths:** Zero external vector DB dependencies; respects restricted folder boundaries; integrated into `AGENTS.md` and `scripts/install.sh`.
- **Gaps:** Transcript parser currently shows `Q&A: 0` because Antigravity/Claude transcript JSONL schemas vary by client; glossary is `0` unless `SNUHI_Definition_of_Terms.md` is present.

### L4: Tool Use, Adapters & Security — **4/5**
- **Implementation:** `orchestra/adapters/` targets OpenCode, Antigravity, Claude, and Cursor. `orchestra/security/` enforces least privilege and path/secret boundaries.
- **Strengths:** Model-agnostic and client-agnostic design; `scripts/install.sh` cleanly deploys across environments.
- **Gaps:** Adapter parity depends on each external client's evolving config format.

### L5: Deterministic Workflows & DAGs — **4.5/5**
- **Implementation:** `orchestra/workflow/` and `orchestra/spec/` compile markdown specs into deterministic DAGs (`orch workflow`, `orch spec`).
- **Strengths:** Separates non-deterministic LLM reasoning from deterministic execution order, retries, and state tracking.
- **Gaps:** Requires developer discipline to author specs before execution on complex tasks.

### L6: Multi-Agent Orchestration — **4/5**
- **Implementation:** `protocols/SUBAGENT_DISPATCH.md` defines bounded briefs; `orchestra/reconciliation/` and `orchestra/pr/` handle branch/workspace state and PR review restoration.
- **Strengths:** Single primary entry point (`agents/orchestra.md`) with hidden specialist subagents prevents context bloat.
- **Gaps:** Cross-agent state handoff relies on structured markdown/artifacts rather than a typed message bus when run outside `orch`.

### L7: Evaluation & Governance — **3.5/5**
- **Implementation:** `scripts/validate.sh`, `orchestra/validator.py`, `orchestra/benchmark/`, and `tests/`.
- **Strengths:** Structural validation (`validate.sh`) is fast, automated, and enforces token/line budgets and link integrity.
- **Gaps:** `pytest` is not installed in the default system Python environment, preventing `tests/` from running out-of-the-box without a virtualenv.

---

## 3. Prioritized Recommendations
1. **Trim `AGENTS.md` by 2+ lines** to bring it back under the 90-line budget in `scripts/validate.sh`.
2. **Add a `venv` / `uv` bootstrap step** (or `pytest` check) in `scripts/validate.sh` / `README.md` so `tests/` can run reliably on fresh machines.
3. **Enhance `qa_cache.py` transcript parser** to handle nested Antigravity/Codex JSONL message formats so `Q&A` count populates from local sessions.

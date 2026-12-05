# ORCHESTRATOR

> L1 Router. Classify task type, route to the single appropriate skill/protocol leaf, execute the tier, stop. Zero domain bloat lives here.

## Session vs Task Skills

- **Session-Level (Ambient Engines)**:
  - [skills/caveman.md](skills/caveman.md) — Voice & token saving engine. Active across whole session.
  - [skills/ponytail.md](skills/ponytail.md) — Code minimalism & quality engine. Lazy senior dev ladder active across all tasks.
- **Task-Level (On-Demand)**: Domain skills below. Ingested one at a time, strictly on trigger match.

---

## Task Routing Table

| Task Intent | Primary Skill / Protocol | Tier | Stop Condition |
|---|---|---|---|
| **Terse mode / less tokens** | [skills/caveman.md](skills/caveman.md) | Ambient | Caveman active, zero fluff, verbatim code |
| **Typo, comment, formatting** | [protocols/ENGINEERING_STANDARDS.md](protocols/ENGINEERING_STANDARDS.md) | Tiny | Diff re-read clean, no scope creep |
| **Feature, bugfix, logic change** | [skills/superpowers.md](skills/superpowers.md) | Normal | Red-Green TDD cycle complete, suite green |
| **Spec-driven dev, SDD, spec/plan/tasks** | [skills/speckit.md](skills/speckit.md) | Normal | Spec & plan approved, tasks compiled to DAG |
| **UI component, layout, styling** | [skills/impeccable.md](skills/impeccable.md) | Normal | Visual hierarchy verified, a11y baseline met |
| **Design system, palette, style or font selection** | [skills/ui_ux_pro_max.md](skills/ui_ux_pro_max.md) | Normal | Verified search result: style + palette + font pairing reported |
| **Codebase discovery, onboarding** | [skills/understand_anything.md](skills/understand_anything.md) | Normal | Key modules mapped, guided tour delivered |
| **External research, social/media, web search** | [skills/agent_reach.md](skills/agent_reach.md) | Normal | Findings verified across channels, source attributed |
| **Deep dependency & structure graph**| [skills/graphify.md](skills/graphify.md) | Normal | Knowledge graph built, god-nodes reported |
| **System diagrams & C4 models** | [skills/archify.md](skills/archify.md) | Normal | Mermaid / SVG diagram validated & rendered |
| **Performance, bundle, latency fix**| [skills/addy_osmani.md](skills/addy_osmani.md) | Normal–Complex | Metrics measured before AND after; no speculative cache |
| **Browser automation, DOM/CSS debug, live verification** | [skills/chrome_devtools.md](skills/chrome_devtools.md) | Normal | Clean console, verified DOM snapshot / screenshot |
| **Prose editing, remove AI tells, humanize text** | [skills/humanizer.md](skills/humanizer.md) | Normal | 26 AI patterns stripped, factual substance preserved |
| **Modern web standards, HTML/CSS/DOM, Web APIs** | [skills/modern_web_guidance.md](skills/modern_web_guidance.md) | Normal | Baseline compliance verified, guidance citation reported |
| **Minimal code, anti-bloat, YAGNI** | [skills/ponytail.md](skills/ponytail.md) | Ambient / Normal | Smallest working diff; `/ponytail-review`, `/ponytail-audit`, `/ponytail-debt` |
| **Cross-module refactor, auth, data**| [protocols/SUBAGENT_DISPATCH.md](protocols/SUBAGENT_DISPATCH.md) | Complex | Scoped subagent plan confirmed, threat reviewed |
| **Subsystem, framework, store change**| [protocols/ENGINEERING_STANDARDS.md](protocols/ENGINEERING_STANDARDS.md) | Architectural | ADR approved in `DECISIONS.md` before coding |

---

## Multi-Skill Conflict Resolution

When a task matches multiple domains (e.g. Fullstack Feature = Superpowers + Impeccable + Archify):
1. **Pipeline Order**:
   `Discovery (Understand Anything / Graphify / Agent-Reach) → Specification (Spec Kit) → Design / ADR → Modern Web Standards (Modern Web Guidance) → Minimal Logic TDD (Superpowers / Ponytail) → Design System (UI/UX Pro Max) → UI Polish (Impeccable) → Prose Polish (Humanizer) → Browser Verification (Chrome DevTools) → Diagram (Archify) → Delivery`
2. **Never Parallel-Load Skills**: Load exactly one task skill leaf at a time corresponding to active pipeline stage. Unload / return before advancing.
3. **Ambient Engine Floors**:
   - [skills/caveman.md](skills/caveman.md) permanently active to minimize conversational token overhead.
   - [skills/ponytail.md](skills/ponytail.md) permanently active to enforce minimal diffs, zero bloat, and debt tracking.

---

## Tier Escalation Triggers

Escalate tier immediately when:
- Single-file change touches public contracts or schema migrations (`Normal → Complex`).
- Reversible change becomes irreversible (data destruction, security bypass, production deploy) (`Normal → Complex`).
- Ambiguity impacts architectural boundaries or technology choices (`Complex → Architectural`).

## Router Stop Rule

No task requires loading more than `AGENTS.md` + `ORCHESTRATOR.md` + one active skill or protocol. If you need a third file simultaneously, re-classify and narrow your scope.

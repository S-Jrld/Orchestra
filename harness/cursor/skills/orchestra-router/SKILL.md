---
name: orchestra-router
description: Full Orchestra task routing table. Load when intent ambiguous, tier Complex/Architectural, or multiple skills plausible.
---

# ORCHESTRA ROUTER (full, lazy)

> Loaded from ORCHESTRATOR stub only on ambiguity/complexity. Single active leaf at a time; unload before next stage.

## Session vs Task Skills

- **Ambient (Session)**: [caveman](../../skills/caveman/SKILL.md) (voice/tokens) · [ponytail](../../skills/ponytail/SKILL.md) (minimalism).
- **On-Demand**: Load one leaf strictly on trigger match; unload before next stage.

## Step Binding & Mode Reset

- **Checklist Lock**: Copy active workflow/skill steps verbatim into your task tracker (`update_steps` or `ACTIVE_TASK.md`) before Step 1; never skip steps silently.
- **Mode Reset**: When user pivots (`"new task"`), unload prior L2 context and re-classify from this table.

---

## Task Routing Table

| Task Intent | Primary Skill / Protocol | Tier | Stop Condition |
|---|---|---|---|
| **Terse mode / less tokens** | [caveman](../../skills/caveman/SKILL.md) | Ambient | Caveman active, zero fluff, verbatim code |
| **Translate / sharpen / reframe prompt** | [prompt-translator](../../skills/prompt-translator/SKILL.md) | Normal | Intent restated, ambiguities flagged, sharpened prompt delivered |
| **Clarify, challenge premise, stress-test plan** | [CLARIFY_GATE](../../protocols/CLARIFY_GATE.md) · [grilling](../../skills/grilling/SKILL.md) | Normal–Complex | Root need verified, edge cases & <=2 options weighed, direction confirmed |
| **Typo, comment, formatting** | [ENGINEERING_STANDARDS](../../protocols/ENGINEERING_STANDARDS.md) | Tiny | Diff re-read clean, no scope creep |
| **Feature, bugfix, logic change** | [superpowers](../../skills/superpowers/SKILL.md) | Normal | Red-Green TDD cycle complete, suite green |
| **Rigorous task, deep-first work** | [poteto-mode](../../skills/poteto-mode/SKILL.md) | Normal–Complex | Playbook selected, principles cited, work verified |
| **Engineering principle lookup** | `skills/principle-*/SKILL.md` (24 leaves) | Normal | Single principle leaf loaded on demand |
| **Verification skill / formal state model** | [create-verification-skill](../../skills/create-verification-skill/SKILL.md) · [statechart](../../skills/statechart/SKILL.md) | Normal | Scripted user-level proof or formal model produced |
| **Spec-driven dev, SDD, spec/plan/tasks** | [speckit](../../skills/speckit/SKILL.md) | Normal | Spec & plan approved, tasks compiled to DAG |
| **Real-engineering implementation** | [tdd](../../skills/tdd/SKILL.md) · [diagnosing-bugs](../../skills/diagnosing-bugs/SKILL.md) · [domain-modeling](../../skills/domain-modeling/SKILL.md) | Normal | Red-green proof or root cause identified |
| **Spec to tickets, triage, handoff** | [to-spec](../../skills/to-spec/SKILL.md) · [to-tickets](../../skills/to-tickets/SKILL.md) · [triage](../../skills/triage/SKILL.md) · [handoff](../../skills/handoff/SKILL.md) | Normal | Spec/tickets filed with tracker labels, handoff written |
| **Repo setup wizard** | [setup-matt-pocock-skills](../../skills/setup-matt-pocock-skills/SKILL.md) | Normal | Tracker, triage labels, and docs location configured |
| **UI component, layout, styling** | [UX_PRINCIPLES](../../protocols/UX_PRINCIPLES.md) · [impeccable](../../skills/impeccable/SKILL.md) | Normal | UX laws, edge states, visual hierarchy & a11y baseline met |
| **Design system, palette, style, fonts** | [ui_ux_pro_max](../../skills/ui_ux_pro_max/SKILL.md) | Normal | Verified style, palette, and font pairing reported |
| **Codebase discovery, onboarding** | [understand_anything](../../skills/understand_anything/SKILL.md) | Normal | Key modules mapped, guided tour delivered |
| **External research, social/media, web** | [agent_reach](../../skills/agent_reach/SKILL.md) | Normal | Findings verified across channels, source attributed |
| **Deep dependency & structure graph** | [graphify](../../skills/graphify/SKILL.md) | Normal | Knowledge graph built, god-nodes reported |
| **System diagrams & C4 models** | [archify](../../skills/archify/SKILL.md) | Normal | Mermaid / SVG diagram validated & rendered |
| **Performance, bundle, latency fix** | [addy_osmani](../../skills/addy_osmani/SKILL.md) | Normal–Complex | Metrics measured before AND after; no speculative cache |
| **Browser automation, DOM/CSS debug** | [chrome_devtools](../../skills/chrome_devtools/SKILL.md) | Normal | Clean console, verified DOM snapshot / screenshot |
| **Panel review, ship gate** | [review-panel](../../skills/review-panel/SKILL.md) | Normal–Complex | Consensus verdict, evidence report published via choice gate |
| **Destructive command check** | [destructive-guard](../../skills/destructive-guard/SKILL.md) | Normal | Verdict allow/ask/block issued before execution |
| **Prose editing, remove AI tells** | [humanizer](../../skills/humanizer/SKILL.md) | Normal | AI patterns stripped, factual substance preserved |
| **Modern web standards, HTML/CSS/DOM** | [modern_web_guidance](../../skills/modern_web_guidance/SKILL.md) | Normal | Baseline compliance verified, citation reported |
| **Minimal code, anti-bloat, YAGNI** | [ponytail](../../skills/ponytail/SKILL.md) | Ambient / Normal | Smallest diff; `/ponytail-review`, `/ponytail-audit`, `/ponytail-debt` |
| **Subagents, parallel fan-out, swarms** | [SUBAGENT_DISPATCH](../../protocols/SUBAGENT_DISPATCH.md) | Complex | Pilot verified, scoped briefs confirmed, threat reviewed |
| **Context near limit, handoff, resume session** | [CONTEXT_HANDOFF](../../protocols/CONTEXT_HANDOFF.md) | Normal | Handoff written at/before 82% occupancy or on word `handoff`; resume disk-verified |
| **Subsystem, framework, store change** | [ENGINEERING_STANDARDS](../../protocols/ENGINEERING_STANDARDS.md) | Architectural | ADR approved in `DECISIONS.md` before coding |

---

## Multi-Skill Pipeline & Execution Rules

1. **Pipeline Order**: `Prompt Sharpening → Discovery → Spec → Design/ADR → Web Standards → TDD/Minimalism → Design System → UI Polish → Prose → Browser Check → Diagram → Delivery`.
2. **Single-Leaf Rule**: Never parallel-load L2 skills; finish or unload current stage before loading next.
3. **Host Primitives**: Bind checklists (`update_steps` / `ACTIVE_TASK.md`), delegate via scoped subagents/workflows/swarms, and use native schedules for timed/recurring checks.

---

## Tier Escalation & Stop Rule

- Escalate `Normal → Complex` on public contracts, schema migrations, or irreversible/security-boundary actions; escalate `Complex → Architectural` on boundary/tech-choice ambiguity.
- Never load more than `AGENTS.md` + `ORCHESTRATOR.md` + one active L2 leaf simultaneously; re-classify if wider scope is needed.

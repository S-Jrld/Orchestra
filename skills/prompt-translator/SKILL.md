---
name: prompt-translator
description: >-
  Use when a user provides a rough, vague, or under-specified prompt and wants
  it translated, sharpened, or structured so an AI agent captures their intent
  without guessing requirements or skipping verification.
---

# /prompt-translator (Intent Capture & Prompt Sharpening)

> Modeled on `pstack` (`/sharpen`, `/in-your-own-words`, `/reframe`) and Orchestra's minimalism. Make prompts **deeper, not bigger**: lock intent, surface ambiguities instead of inventing features, and require empirical verification.

## When to Use

- User asks to translate, rewrite, clarify, or sharpen a prompt for an agent.
- A task prompt mixes vague quality adjectives ("better", "faster", "clean", "works good") with missing boundaries or acceptance checks.
- Before dispatching a complex task or subagent when misreading intent would waste an entire run.

**When NOT to Use:**
- Prompt is already concrete, scoped to exact files, and includes pass/fail verification.
- User asks to execute a trivial, unambiguous edit directly ("rename `foo` to `bar` in `a.py`").

## Optional Pre-Step: Reframe Mode

When a user describes symptoms without knowing standard domain terminology (e.g., *"the settings page saves some fields right away and others only on submit"*), prepend a compact **Domain Reframe** (`5–8` ranked terms explaining what each names and changes in implementation) before writing the Translation Contract.

## Translation Contract (Output Shape)

Produce these sections in exact order:

### 1. Intent (In Your Own Words)
Restate the user's literal goal and underlying "why" in 1–2 plain sentences. Include only what the user actually asked for—never smuggle in unrequested features.

### 2. Open Ambiguities *(include when any requirement is underspecified)*
List 1–4 short questions or `[Proposed Default]` options where a word like "better", "faster", or "dark mode" has multiple valid interpretations that would change what gets built. If nothing is ambiguous, omit this section.

### 3. Sharpened Prompt
A self-contained, copy-ready prompt block using this exact schema:

```markdown
**Objective:** [Single measurable outcome preserving user intent]

**Ground First:**
- Inspect [specific area/module type to locate in the repo, e.g. login route, auth handler, theme config] before editing.
- Reuse existing patterns, components, and test setup; do not invent file paths or commands not verified on disk.

**Requirements:**
- [Only confirmed user requirements, stated precisely]
- [Any [Proposed Default] marked explicitly as pending user confirmation if unconfirmed]

**Non-Goals (Do Not Invent):**
- [Explicit boundaries preventing scope creep or unasked features]

**Verification (Pass/Fail):**
- [Measurable before/after check or concrete behavior proof]
- [Automated checks/tests to run and report with observed output]
```

## Core Rules

1. **Deeper, Not Bigger:** Never expand a 1-sentence request into a 15-item feature checklist unless the user asked or confirmed them.
2. **Surface Gaps, Don't Guess Silently:** Turn vague words into explicit choices in **Open Ambiguities** rather than baking guesses into **Requirements**.
3. **Empirical Verification:** Replace "make sure it works" with concrete proof—before/after measurements (for "faster"), state transitions, edge cases, and test/command output.
4. **Zero Fabricated Repo Facts:** Never cite specific filenames, functions, or test commands inside the translated prompt unless directly observed in the workspace.
5. **Preserve User Constraints:** Keep exact paths, symbols, numbers, URLs, and negations verbatim.

## Example

**Raw prompt:**
> "make the login page better and faster and also add dark mode toggle, make sure it works good"

**Translated output:**

### 1. Intent (In Your Own Words)
You want to improve the existing login page's quality and speed, and add a dark mode toggle, with verified working behavior.

### 2. Open Ambiguities
- **"Better":** Visual layout polish, form error UX, or accessibility? *(Proposed default: form error/loading states + a11y basics only.)*
- **"Faster":** Load/bundle size or login submit latency? *(Proposed default: profile both first, optimize the real bottleneck.)*
- **Dark mode scope:** Login-only or app-wide theme/persistence? *(Proposed default: hook into existing theme system if present; otherwise login-scoped toggle.)*

### 3. Sharpened Prompt
```markdown
**Objective:** Improve the login page's UX and performance, and add a dark mode toggle, verified with measurable checks.

**Ground First:**
- Locate the login component, auth submit handler, theme config, and tests.
- Measure baseline load/render performance and current UX issues before editing.

**Requirements:**
- Fix the confirmed UX/performance bottleneck using existing repo patterns.
- Add a dark mode toggle reusing the app's theme mechanism if present; otherwise minimal login-scoped toggle.

**Non-Goals (Do Not Invent):**
- Do not add unrequested auth features (OAuth, remember-me) or rewrite unrelated pages.

**Verification (Pass/Fail):**
- Report before-and-after measurements proving speed improvement.
- Verify valid/invalid login and dark mode toggle with zero console/build errors; run existing tests and paste output.
```

## Common Mistakes

| Mistake | Fix |
|---|---|
| Turning a short prompt into a bloated textbook spec | Keep only user-requested scope; move guesses to **Open Ambiguities** |
| Citing unverified filenames or test commands | Use generic grounding (`locate login component`) unless verified on disk |
| Leaving "works good" or "faster" unmeasured | Require before/after metrics and pass/fail behavioral checks |
| Answering directly instead of translating | Output the translated contract first unless user says "translate and run" |

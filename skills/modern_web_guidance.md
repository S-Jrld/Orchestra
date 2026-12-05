# SKILL ADAPTER: MODERN WEB GUIDANCE

> Standardized modern web best practices, modern HTML/CSS/DOM platform APIs, accessibility, and Core Web Vitals via Google Chrome Modern Web Guidance.

## Overview
- **Trigger**: Implementing or updating web UI, HTML/CSS layout, animations, client-side JS logic (dialogs, popovers, container queries, view transitions, scroll-driven animations, forms, validation, autofill, custom selects, modern date/time APIs, sanitization, WebAssembly, CWV optimization).
- **Pipeline Stage**: `Modern Web Standards & Guidance` (executes before writing ad-hoc UI code or adding third-party dependencies).
- **Scope Restriction**: Never trigger for backend logic (SQL, ORMs, API routes), devOps/infra (Docker, CI/CD, Git), or standard tooling setup (Vite, tsconfig, ESLint).

## Core Interaction Lifecycle
1. **Search**: Run a 2–5 word action-oriented query for a single web capability. Omit framework and app-specific noise:
   ```bash
   npx -y modern-web-guidance@latest search "<query>" --skill-version 2026_11_16-268fb9ea
   ```
2. **Retrieve**: Inspect matching guide IDs:
   ```bash
   npx -y modern-web-guidance@latest retrieve "<id>"
   ```
3. **Apply & Fallback**: Implement the modern platform capability with necessary baseline fallbacks.
4. **Disclose**: Report applied guide ID and specific rule/gotcha in turn conclusion.

## Token Economy Rules
- **Keep queries focused**: Use `<verb> + <UI/platform object>` (e.g. `responsive data table`, `light dismiss dialog`), never compound queries or framework-polluted queries.
- **Direct retrieval**: On match, call `retrieve` directly without running full catalog lists.
- **Offload large outputs**: When guidance exceeds 9.5 KB, read from the temp file path directly.

## Verification Gate
- Confirm zero unneeded dependencies added when modern web platform primitives exist natively.
- Report applied guide ID, specific rule/gotcha verbatim quote, and modern pattern/fallback applied.

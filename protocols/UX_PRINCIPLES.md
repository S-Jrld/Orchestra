# PROTOCOL: UNIVERSAL UI & INTERACTION PRINCIPLES

> Lazy L2 protocol leaf. Load on any UI design, layout, Figma, or frontend revision across projects.

Follow these principles on every UI design, layout, or interface revision. Do not fixate on arbitrary styles—prioritize clarity, speed of use, and structural harmony, and feel free to improve the layout if a cleaner pattern reduces user friction.

## 1. UX Laws & Cognitive Load
- **Hick's Law:** Minimize simultaneous choices. Keep the primary workflow obvious and move infrequent or advanced actions into secondary menus or progressive disclosure.
- **Jakob's Law:** Prefer familiar, predictable mental models and navigation patterns over novel layouts that force users to relearn how to operate the interface.
- **Fitts's Law:** Place high-frequency and primary actions where the user's attention naturally lands, with comfortable click/tap targets. Keep destructive actions visually de-emphasized, separated from primary actions, and protected by confirmation.
- **Law of Proximity (Gestalt):** Express relationships through spacing first. Related elements belong closer together than unrelated ones; reach for whitespace and alignment before adding borders, cards, or heavy dividers.
- **Miller's Law (Chunking):** Break dense forms, tables, and settings into scannable groups rather than long undifferentiated walls of inputs or text.

## 2. Visual Hierarchy & Balance
- **One clear focal point:** Every screen or panel must have an unmistakable primary purpose and at most one visually dominant primary action per viewport.
- **Hierarchy through restraint:** Establish reading order using size, font weight, contrast, and spacing—not loud colors or competing highlights.
- **Consistent rhythm:** Use a harmonious, repeating scale for spacing, type, and elevation so the interface feels intentional rather than eyeballed.
- **Accessibility by default:** Ensure strong text contrast, clear focus states, readable line lengths, and color-independent status indicators (pair color with text or icons).

## 3. Functional Realism & Completeness
- **Real content over placeholders:** Use realistic domain text and account for messy real-world cases—long wrapping titles, missing values, and multi-digit numbers. Never use Lorem Ipsum.
- **Design every state:** Consider how the interface behaves when empty, loading, filtering, succeeding, or failing—not just the ideal populated view.
- **Immediate feedback:** Every user action should produce clear, proportional feedback (inline validation, subtle state transitions, non-blocking notifications).

## 4. Anti-Clutter Guardrails
- **Every element must earn its space:** Cut decorative gradients, vanity charts, redundant icons, and marketing-style fluff inside functional tools.
- **Proactive improvement:** If a requested layout creates unnecessary clicks, hides critical context, or clutters the screen, implement a cleaner alternative and briefly explain the UX reason.

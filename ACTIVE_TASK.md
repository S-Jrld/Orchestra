# ACTIVE TASK

> Current single-task truth. Overwrite when complete; keep under 30 lines.

## Goal
Fix PostgreSQL migration 000037 foreign key constraint failure on empty database and check constraint failure during rollback in PR #70.

## Classification
- **Tier**: Normal
- **Active Skill / Protocol**: [protocols/ENGINEERING_STANDARDS.md](protocols/ENGINEERING_STANDARDS.md), [skills/superpowers.md](skills/superpowers.md)
- **Activated Roles**: Principal Full-Stack Architect

## Key Artifacts & Commits
- PR: [OhMyIUUUUUU/REACH#70](https://github.com/OhMyIUUUUUU/REACH/pull/70)
- Commit: `c1c0b6c` on branch `PMsena`
- Files: [`000037_dynamic_platform_configuration.up.sql`](file:///home/lnxjs/Projects/REACH/DB/migrations/000037_dynamic_platform_configuration.up.sql), [`000037_dynamic_platform_configuration.down.sql`](file:///home/lnxjs/Projects/REACH/DB/migrations/000037_dynamic_platform_configuration.down.sql), [`02_seed_conferences.sql`](file:///home/lnxjs/Projects/REACH/DB/seeds/02_seed_conferences.sql)

## Checklist
- [x] 1. Root Cause ID: Migration 000037 attempted unconditional INSERT referencing unseeded conference FK
- [x] 2. Up Script Fix: Guarded format/slot inserts with `WHERE EXISTS (SELECT 1 FROM conferences...)`
- [x] 3. Down Script Fix: Added `DELETE FROM presentation_formats WHERE duration_minutes <= 0` before restoring `> 0` check
- [x] 4. Seeding: Moved primary conference settings & format/slot seeds into `02_seed_conferences.sql`
- [x] 5. Local Test: Verified `./scripts/reach migrate test`, `./scripts/reach db seed` (idempotent), and `./scripts/reach check`
- [x] 6. CI Delivery: Pushed commit `c1c0b6c` to `origin/PMsena`; CI migration gate passed in 38s

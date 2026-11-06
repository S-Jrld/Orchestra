# ACTIVE TASK

> Current single-task truth. Overwrite when complete; keep under 30 lines.

## Goal
Diagnose and fix account creation, verification email timeout, login token storage, and protected workspace routing on branch `PMsena`.

## Classification
- **Tier**: Normal
- **Active Skill / Protocol**: [protocols/ENGINEERING_STANDARDS.md](protocols/ENGINEERING_STANDARDS.md), [skills/superpowers.md](skills/superpowers.md)
- **Activated Roles**: Principal Full-Stack Architect

## Key Artifacts & Commits
- Git Commits: `c46bba6` (migration constraint), `768257e` (schema sync), `e1150ff` (auth fixes) on branch `PMsena`
- Backend: [`notification_service.py`](file:///home/lnxjs/Projects/REACH/Backend/app/services/notification_service.py)
- Frontend: [`CreateAccountPage.tsx`](file:///home/lnxjs/Projects/REACH/Frontend/src/pages/auth/CreateAccountPage.tsx), [`SignInPage.tsx`](file:///home/lnxjs/Projects/REACH/Frontend/src/pages/auth/SignInPage.tsx), [`reachApi.ts`](file:///home/lnxjs/Projects/REACH/Frontend/src/api/reachApi.ts), [`AppRoutes.tsx`](file:///home/lnxjs/Projects/REACH/Frontend/src/AppRoutes.tsx)
- Stack: [`lifecycle.sh`](file:///home/lnxjs/Projects/REACH/scripts/lib/lifecycle.sh) (mailpit integrated)

## Checklist
- [x] 1. Fix SMTP Hang: Offloaded `send_email` to background daemon thread in `notification_service.py`
- [x] 2. Stack Integration: Added `mailpit` to `scripts/lib/lifecycle.sh` so local SMTP starts with `make start`
- [x] 3. Client Validation: Added live password criteria tracker matching OWASP regex to `CreateAccountPage.tsx`
- [x] 4. Token Storage: Ensured `reachApi.auth.login` calls `setTokens` before resolving
- [x] 5. Flow Routing: Redirected post-registration to `/login` with pre-filled email and banner in `AppRoutes.tsx`
- [x] 6. Container Deploy: Rebuilt `reach_frontend` and restarted `reach_api`
- [x] 7. E2E Verification: HTTP registration + login + `/auth/me` return 200 OK; Mailpit captures token email

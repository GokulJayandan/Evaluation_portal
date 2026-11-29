# Playwright end-to-end testing

The browser suite is in `frontend/e2e/portal.spec.ts`; it exercises real UI and authenticated API behavior using synthetic account/event data. It is configured for one worker because the workflow creates and locks an event.

## Target safety

The suite requires `E2E_BASE_URL` and `E2E_API_URL`. It rejects `4c.in`, subdomains of `4c.in`, and `.invalid` placeholders. HTTPS targets also require `E2E_TARGET_APPROVED=staging`. Local HTTP is allowed only when `E2E_ALLOW_LOCAL=yes`. Never give the suite production accounts or production URLs.

## Private variables

Set these in a private shell or CI secret store, not in Git:

- `E2E_BASE_URL`: actual frontend URL from local server/provider.
- `E2E_API_URL`: actual backend origin.
- `E2E_TARGET_APPROVED=staging` for approved HTTPS staging.
- `E2E_ADMIN_IDENTIFIER`, `E2E_ADMIN_PASSWORD`: synthetic administrator credentials.
- `E2E_ADMIN_TOTP_SECRET`: optional Base32 TOTP seed when admin MFA is enabled; stored only in a private secret manager.

The Playwright test generates unique synthetic evaluator names/passwords and creates its own event/team via the admin UI. Run it against a disposable staging environment because it locks the generated event. A staging admin with MFA must already be enrolled.

## Install and run

From `frontend/`, install locked dependencies and Chromium:

```powershell
npm ci
$env:PLAYWRIGHT_BROWSERS_PATH='..\.tools\playwright-browsers'
npx playwright install chromium
npm run e2e
```

The suite currently covers admin login/event/rubric/team/evaluator setup, evaluator draft/submit/edit, independent evaluator histories, admin endpoint denial, idempotent duplicate submission, leaderboard/results, XLSX download, event locking, post-lock denial, invalid API input, simulated network interruption/recovery, session clearing and mobile overflow. Session clearing simulates expiration; a real timeout-duration test remains unrun.

Artifacts are written under `frontend/playwright-report` and `frontend/test-results`; keep traces/screenshots free of credentials before uploading. The E2E suite has not been run because no approved staging URL or synthetic admin account is connected.

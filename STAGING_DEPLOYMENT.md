# Staging deployment

## Status

No staging provider, hostname, database, Redis instance, or credentials have been connected. Do not use production data or deploy to `4c.in` as part of staging.

## Suggested topology

- Frontend: Vercel preview/staging project.
- API: isolated Render web service using `backend/Dockerfile`.
- Data: separate managed PostgreSQL database; optional separate Redis instance.
- Hosts: choose explicit staging frontend and API hostnames after the provider accounts are connected.

Do not invent DNS targets. Use the exact DNS records shown by the provider after the hostname is assigned.

## Environment separation

Set staging-only values in provider secret settings. The safe placeholders in `render.env.example` are for the long-running Render API only; replace them with the actual database/service values before deploying. Required API settings include `APP_ENVIRONMENT=production`, runtime `APP_DATABASE_URL`, `APP_SESSION_SECRET`, `APP_MFA_ENCRYPTION_SECRET`, `APP_COOKIE_SECURE=true`, `APP_REQUIRE_ADMIN_MFA=true`, and the exact frontend origin in `APP_CORS_ORIGINS`. Leave `APP_COOKIE_DOMAIN` unset for host-only cookies. `APP_REDIS_URL` is optional and unused by the current application request flows. The migration-role URL belongs only in the release workflow/one-off job and is documented separately in `migration.env.example`; do not put it on the always-running API service.

For Vercel, use the same-origin proxy: set `API_PROXY_TARGET` to the exact HTTPS Render API origin, then redeploy. Leave `NEXT_PUBLIC_API_URL` unset; setting it bypasses the proxy and can cause session-cookie failures. The placeholder in `vercel.env.example` must be replaced with the actual Render URL. Keep staging database, signing, MFA, and Redis settings separate from production.

Before deployment, run `python scripts/deploy_preflight.py api` with the Render API environment and `python scripts/deploy_preflight.py vercel` with the Vercel build environment. These checks show variable names and reasons only; they never print credential values. The API also rejects unsafe production database, secret, cookie, MFA, or CORS settings at startup.

Run `python deploy_preflight.py migration` and then `python -m app.migrate` as a one-off release step using the same backend image and `MIGRATION_DATABASE_URL`. Do not start or route API workers until it succeeds. The API `/health/ready` endpoint now stays unhealthy until the database is reachable and its Alembic revision matches the image; `/health/live` only checks process liveness.

## First administrator bootstrap without Render Shell

For an empty staging database, set `APP_BOOTSTRAP_ADMIN_EMAIL`, `APP_BOOTSTRAP_ADMIN_NAME`, and `APP_BOOTSTRAP_ADMIN_PASSWORD` in the Render service environment. Use a unique password of at least 16 characters with uppercase and lowercase letters, a digit, and a symbol. The API creates the first admin during startup only when no admin exists; it never changes an existing admin and never logs the password. After `bootstrap_admin_created` appears in Render logs, remove all three variables and redeploy. If an admin already exists, the bootstrap logs `bootstrap_admin_skipped`; remove the variables without changing the existing account.

With `APP_REQUIRE_ADMIN_MFA=true`, the first successful password check creates an encrypted, pending authenticator secret and returns it once over HTTPS without creating a session. Add that key to an authenticator app, submit its current code with the same admin name and password, and the API enables MFA and creates the session. Do not disable production MFA to complete onboarding. The setup key is sensitive; do not copy it into logs, tickets, or chat.

## Acceptance

After provider access is available, verify HTTPS, health and readiness, secure cookies, CORS, CSRF, admin bootstrap/login/MFA, evaluator login, event membership, scoring and edits, event locking, leaderboard, audit history, export, persistence after restart, and browser behavior. Record the deployed commit, migration revision, test evidence, and rollback image before calling staging verified.

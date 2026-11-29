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

Set staging-only values in provider secret settings. Required API settings include `APP_ENVIRONMENT=production`, `APP_DATABASE_URL`, `APP_SESSION_SECRET`, `APP_MFA_ENCRYPTION_SECRET`, `APP_COOKIE_SECURE=true`, `APP_REQUIRE_ADMIN_MFA=true`, `APP_CORS_ORIGINS`, and the appropriate `APP_COOKIE_DOMAIN` if the frontend and API share a parent domain. Configure `APP_REDIS_URL` only when staging Redis is available. Run migrations with the separate migration role from a one-off release step; do not use the restricted runtime database role for schema changes.

Set the frontend's `NEXT_PUBLIC_API_URL` to the staging API origin at build time. Keep staging database, signing, MFA, and Redis secrets separate from production.

## First administrator bootstrap without Render Shell

For an empty staging database, set `APP_BOOTSTRAP_ADMIN_EMAIL`, `APP_BOOTSTRAP_ADMIN_NAME`, and `APP_BOOTSTRAP_ADMIN_PASSWORD` in the Render service environment. Use a unique password of at least 16 characters with uppercase and lowercase letters, a digit, and a symbol. The API creates the first admin during startup only when no admin exists; it never changes an existing admin and never logs the password. After `bootstrap_admin_created` appears in Render logs, remove all three variables and redeploy. If an admin already exists, the bootstrap logs `bootstrap_admin_skipped`; remove the variables without changing the existing account.

With `APP_REQUIRE_ADMIN_MFA=true`, the first successful password check creates an encrypted, pending authenticator secret and returns it once over HTTPS without creating a session. Add that key to an authenticator app, submit its current code with the same admin name and password, and the API enables MFA and creates the session. Do not disable production MFA to complete onboarding. The setup key is sensitive; do not copy it into logs, tickets, or chat.

## Acceptance

After provider access is available, verify HTTPS, health and readiness, secure cookies, CORS, CSRF, admin bootstrap/login/MFA, evaluator login, event membership, scoring and edits, event locking, leaderboard, audit history, export, persistence after restart, and browser behavior. Record the deployed commit, migration revision, test evidence, and rollback image before calling staging verified.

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

## Acceptance

After provider access is available, verify HTTPS, health and readiness, secure cookies, CORS, CSRF, admin login/MFA, evaluator login, event membership, scoring and edits, event locking, leaderboard, audit history, export, persistence after restart, and browser behavior. Record the deployed commit, migration revision, test evidence, and rollback image before calling staging verified.

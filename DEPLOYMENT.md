# Deployment guide

## Local stack

Use Docker Compose for a local, isolated run. Copy `.env.example` to `.env`, replace all placeholder values with unique random secrets, then run `docker compose up --build`. Provision the first administrator with `docker compose exec api python -m app.provision_admin`. Local API and web ports bind to loopback. Do not reuse local secrets for hosted environments.

## Hosted topology

Use a managed PostgreSQL service with private networking and TLS, a managed Redis instance only if throttling/session support is configured to use it, the API on a container platform, and the Next.js frontend on a static/serverless host that supports standalone Next.js output. Terminate TLS at the platform ingress. The browser must call the API origin configured at build time; configure exact CORS origins and secure, HTTP-only cookies for that topology. Do not use wildcard CORS with credentialed requests.

Before hosting, set independent secrets for the database migration role, restricted runtime role, session signing, and MFA seed encryption. Set `APP_ENVIRONMENT=production`, `APP_COOKIE_SECURE=true`, and `APP_REQUIRE_ADMIN_MFA=true`. Give the migration role schema ownership and use the restricted runtime role for API queries. Permit inbound database connections only from the API and migration runners. Keep `/docs` disabled in production as configured.

For hosts where Shell and one-off jobs are unavailable, a first admin can be created at startup using `APP_BOOTSTRAP_ADMIN_EMAIL`, `APP_BOOTSTRAP_ADMIN_NAME`, and `APP_BOOTSTRAP_ADMIN_PASSWORD`. Set all three together in the host's secret manager. The password must be at least 16 characters and include uppercase and lowercase letters, a digit, and a symbol. Bootstrap is serialized across instances, runs only when no admin exists, and never logs the password. After `bootstrap_admin_created` appears in logs, remove all three variables and redeploy. If an administrator already exists, it logs `bootstrap_admin_skipped` without changing that account.

When admin MFA is required, the first password-verified login returns an authenticator setup flow without creating a session. Finish enrollment by entering the authenticator's current code with the same username and password. Do not turn off production MFA to bootstrap the first account. Protect the setup key as a credential and deliver it only over HTTPS.

## Vercel frontend with a separately hosted API (e.g. Render)

`*.vercel.app` and `*.onrender.com` are different sites, so a session cookie set by the API is treated as a third-party cookie. Browsers do not send `SameSite=Lax` cookies on cross-site requests, and many block third-party cookies entirely. Login can then succeed and the next request still returns 401. Use the built-in same-origin proxy instead:

- In Vercel, set `API_PROXY_TARGET` to the API origin, for example `https://evaluation-portal.onrender.com` (no path, no trailing slash). The browser then calls `/api/*` on the Vercel domain and Next.js forwards it to the API, so the cookie is first-party.
- `NEXT_PUBLIC_API_URL` is ignored while `API_PROXY_TARGET` is set; you can delete it.
- Redeploy the frontend after changing either variable, because both are read at build time.
- On the API, leave `APP_COOKIE_DOMAIN` unset and keep `APP_COOKIE_SECURE=true`. The default `APP_COOKIE_SAMESITE=lax` is correct with the proxy.

## Admin access recovery

Bootstrap never changes an existing admin. To diagnose or recover one existing admin, use the manual **Production admin recovery** workflow (`.github/workflows/production-admin-recovery.yml`). It runs `python -m app.recover_admin` against the database in the `production` environment's `MIGRATION_DATABASE_URL` secret, which must be the same database as the runtime `APP_DATABASE_URL`. Nothing runs at application startup.

Production environment secrets:

- `ADMIN_RECOVERY_EMAIL`: the email of the admin to inspect or recover.
- `ADMIN_RECOVERY_PASSWORD`: for `reset`, the new password (16+ characters with uppercase, lowercase, digit, symbol). For `check`, an optional password to test.

`check` is read-only. It prints only booleans, counts, the schema revision and the time of the latest failed login. It never prints user data or hashes. If `latest_failed_login_at` matches a sign-in you just tried, the workflow and the API are using the same database.

`create` is for when `check` shows `admin_count=0`, which means startup bootstrap never ran. It requires the confirmation input `CREATE FIRST ADMIN` and refuses if any admin exists. It creates the admin from `ADMIN_RECOVERY_EMAIL` and `ADMIN_RECOVERY_PASSWORD` with the `admin_name` input, forces a password change at first sign-in, and writes a `FIRST_ADMIN_CREATED_MANUALLY` audit row. It shares bootstrap's lock, so the two can't both create an admin.

`reset` requires the confirmation input `RESET ONE ADMIN`. It refuses anything except exactly one active admin with that email. In one transaction it sets the new password, forces a password change at the next sign-in, revokes the admin's sessions, and writes an `ADMIN_CREDENTIAL_RECOVERED` audit row tagged with the workflow run ID. MFA enrollment is cleared only when `reset_mfa` is checked; use that only if the authenticator is lost. After you sign in and change the password, delete `ADMIN_RECOVERY_PASSWORD`.

## Release sequence

1. Build immutable API and frontend images from a reviewed commit; scan dependencies and container images.
2. Back up the target database and record the migration version.
3. Run `python deploy_preflight.py migration` and then `python -m app.migrate` as a one-off release job with the dedicated `MIGRATION_DATABASE_URL`. The hosted migration command refuses to run without that credential; direct `APP_DATABASE_URL` migration is retained only for local/CI workflows.
4. Deploy API and frontend, then check `/health/live`, `/health/ready`, login, evaluator submission, admin results, and XLSX export in staging.
5. Observe errors, latency, pool saturation, and lock contention before approving production release.
6. Roll back application images independently. For schema rollback, use a forward corrective migration or a tested restore; do not downgrade data-bearing migrations blindly.

The repository contains local Dockerfiles and Compose only. No hosting provider, DNS, TLS certificate, production secrets, or production deployment is configured here. Confirm the actual provider's health checks, trusted proxy settings, cookie domain, CORS origin, and database TLS parameters before release.

## Portable release checks

- Keep the app provider-neutral: use the same backend container, PostgreSQL schema migrations, runtime/release environment variables, health endpoints, and frontend build across hosts. Provider dashboard steps belong in `STAGING_DEPLOYMENT.md`.
- Run `python scripts/deploy_preflight.py api` before the API release and `python scripts/deploy_preflight.py vercel` before a Vercel build. The preflight validates names, URL formats, security flags, and placeholders without showing secrets.
- For a hosted schema change, provide `MIGRATION_DATABASE_URL` only to a one-off release job and run `python deploy_preflight.py migration`, then `python -m app.migrate` from the backend image. It never falls back to the restricted runtime DB role. Do not put the migration credential in the long-running API service and do not start new API workers until the release job succeeds.
- Configure `/health/ready` as the provider readiness check. It is unhealthy when the database is unavailable or its Alembic revision differs from the application image. `/health/live` only confirms the process is alive.
- For Vercel's same-origin API rewrite, use `API_PROXY_TARGET` with the exact HTTPS API origin and leave `NEXT_PUBLIC_API_URL` unset. For another frontend host, configure equivalent same-origin routing or explicitly configure the API origin, exact CORS origins, and browser cookie behavior.
- `APP_BOOTSTRAP_ADMIN_*` variables are optional and only create an administrator when no admin exists. Set all three together for first setup, then remove them; they never reset an existing admin.

These checks reduce configuration mistakes but do not replace the selected host's availability, backup, scaling, cost, and security review. The safe Render and Vercel env templates contain placeholders only, not deployment-ready values.

## Manual production database migration

For hosts without a pre-deploy command or one-off shell, the repository provides `.github/workflows/production-database-migration.yml`. Before running it:

1. Back up the production database and verify that the backup is usable.
2. In GitHub, create/open the `production` environment under **Settings → Environments** and add `MIGRATION_DATABASE_URL` as an environment secret. Use the database provider's external TLS connection URL because the GitHub runner is outside the provider's private network. Prefer a dedicated migration role; never paste the URL into a commit, issue, or chat.
3. Open **Actions → Production database migration → Run workflow**, select `main`, and check the confirmation box only after verifying the target database and backup.
4. Confirm the run completes and records the expected Alembic head. Then deploy the backend from `main` and verify `/health/ready` and sign-in.

The workflow does not create backups and does not run automatically. Keep the runtime `APP_DATABASE_URL` on a restricted application role; do not use the database owner credential as the web service's runtime credential. Keep migration credentials out of the Vercel project.

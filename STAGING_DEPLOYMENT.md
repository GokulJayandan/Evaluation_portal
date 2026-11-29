# Staging deployment runbook

Status: **prepared; deployment is blocked until the owner connects hosting accounts and provides an approved staging hostname**. No cloud resources, DNS records, production credentials, or deployments have been created. Use synthetic data only. Never attach the live `4c.in` domain to this staging environment.

## Intended topology

- **Frontend:** Vercel project rooted at `frontend/`, using the Next.js framework's native Vercel build output. Use a dedicated staging project or a Preview deployment on a non-production branch. Do not connect staging to the live domain.
- **API:** Render Docker web service from the repository root using `backend/Dockerfile`. The container listens on Render's assigned `PORT` (and defaults to 8000 for local Docker). Configure the HTTP health check as `/health/ready`; use `/health/live` for liveness checks where supported.
- **Database:** A separate managed PostgreSQL staging database, in the same region/private network as the API where available. Create separate schema/migration-owner and restricted runtime roles. Do not give the API the database owner/master URL.
- **Cache:** A separate managed Redis-compatible staging service, same region/private network, with external access disabled where possible. `APP_REDIS_URL` is currently accepted by settings but the application does not currently use Redis for sessions or throttling; treat Redis health/integration as an infrastructure check until a real application call site is implemented.
- **Network:** HTTPS at the platform ingress. Browser API traffic uses a same-origin Vercel rewrite (`/api/*` to the Render API), so session cookies remain first-party and `SameSite=Lax` works. The API still checks the browser `Origin` on state-changing requests; configure the exact Vercel staging origin in its allowlist. Keep the database and cache private.

No staging URL is recorded because no provider has supplied one. Obtain the actual service URLs from the connected provider; do not substitute guessed hostnames.

## Configuration inventory

The safe placeholder template [`render.env.example`](render.env.example) can be imported in Render with **Add from .env**. It contains no real secrets and its deliberate marker values must all be replaced in the Render UI before deployment. Do not commit real credentials to this template or Git. `API_PROXY_URL` is read by Next.js while building the Vercel deployment; it is server-side configuration and must be available in the Vercel Preview build environment. Do not set a browser-visible `NEXT_PUBLIC_API_URL` on Vercel.

| Variable | Service | Staging value/requirement |
| --- | --- | --- |
| `APP_ENVIRONMENT` | Render API | `production` to enable production validation and secure defaults, even though the data is staging data. |
| `PORT` | Render API | Use Render's assigned value. The Docker image reads it at startup; local default is `8000`. |
| `APP_DATABASE_URL` | Render API | TLS-enabled PostgreSQL URL for the restricted runtime role, using SQLAlchemy's `postgresql+asyncpg://` scheme. |
| `MIGRATION_DATABASE_URL` | Render pre-deploy/release job | TLS-enabled PostgreSQL URL for the separate migration role, also using `postgresql+asyncpg://`. Never reuse the runtime URL. |
| `APP_REDIS_URL` | Render API | Private/internal URL for this staging Redis-compatible instance. |
| `APP_SESSION_SECRET` | Render API | Unique, randomly generated, at least 32 bytes. |
| `APP_MFA_ENCRYPTION_SECRET` | Render API | Different unique random secret, at least 32 bytes. |
| `APP_COOKIE_SECURE` | Render API | `true`. |
| `APP_COOKIE_SAMESITE` | Render API | `lax`; browser requests are same-origin through the Vercel rewrite. |
| `APP_COOKIE_DOMAIN` | Render API | Leave unset for host-only cookies unless the owner provides an approved staging domain and browser tests confirm a parent-domain cookie is needed. |
| `APP_CORS_ORIGINS` | Render API | Exact Vercel staging origin used by the browser, e.g. `https://<actual-preview-host>`; no wildcard. Set it to the actual stable staging/Preview hostname and update it if that hostname changes. |
| `APP_REQUIRE_ADMIN_MFA` | Render API | `true`; provision an admin authenticator before testing admin login. |
| `API_PROXY_URL` | Vercel staging build | Actual HTTPS Render API origin supplied by Render (origin only, no path/query/credentials). This value is server-side and routes browser `/api/*` requests through Vercel. |

Review the current settings model before provisioning to ensure no newly introduced required configuration is omitted. Optional session lifetimes, temporary credential duration, login rate limit, and upload limit can use code defaults initially and should be explicitly reviewed for staging.

## Provision and release sequence

1. Connect Vercel and Render accounts, select the repository, and create resources explicitly named as staging. Pick one region for API, PostgreSQL, and cache.
2. Create PostgreSQL role separation: migration role owns/updates the schema; runtime role gets only the application privileges. Keep both URLs in provider secrets. Use the `postgresql+asyncpg://` SQLAlchemy scheme for both URLs (adapt the provider's URL scheme without exposing credentials). Verify TLS and network access from the API and migration job.
3. Set the Render API environment variables above. Leave `PORT` to Render's assigned value. Add `/health/ready` as the HTTP health check. Confirm it fails when the database is unavailable and passes after the database is reachable.
4. Run migrations in Render's pre-deploy command as `sh -c 'APP_DATABASE_URL="$MIGRATION_DATABASE_URL" alembic upgrade head'` if the selected plan supports it. Alembic reads `APP_DATABASE_URL`; this command maps the separate migration credential to that setting only for the migration process. Otherwise use an authorized one-off job with the same image and migration role. Do not run migrations with the web runtime account.
5. Deploy API and verify the provider-reported HTTPS URL, `/health/live`, and `/health/ready`.
6. Create the staging Vercel project rooted at `frontend/`. Add `API_PROXY_URL` to the Preview environment and deploy a non-production branch/Preview. Do not map `4c.in` or promote to production.
7. Set the exact Vercel browser origin in `APP_CORS_ORIGINS`; validate credentialed same-origin requests, host-only cookies (`Secure`, `HttpOnly`, `SameSite=Lax`), login, session expiry, and logout in browser devtools. Keep `APP_COOKIE_DOMAIN` unset.
8. Provision synthetic administrator, evaluator, event, team, and score fixtures. Never copy production users or data.
9. Run Playwright acceptance and security tests using the actual deployed URL and synthetic accounts. Record the exact commit, URL, date, test report, and screenshots/logs without recording credentials.
10. Set monitoring and alerts before any load testing. Start with 50 virtual users and progress only after reviewing latency, errors, CPU/memory, DB connections, Redis, and transaction outcomes. Stop immediately on instability. Never load-test production.

## Required owner inputs / blockers

- Connect/authorize Vercel and Render accounts with permission to create staging-only resources.
- Provide an approved staging domain if a stable custom URL is desired. Do not send secret values in chat; enter them directly into provider secret stores.
- Approve resource region and budget. No DNS record or hostname can be prepared until the providers return their exact target values and the owner controls the chosen domain.
- Confirm who can approve PR #18. `main` requires an independent approval; the author cannot satisfy that protection rule.

## Current deployment evidence

- Local Docker Compose configuration exists; no Vercel or Render project configuration was found at the time this runbook was prepared.
- No managed PostgreSQL, Redis-compatible service, staging URL, staging credentials, HTTPS deployment, browser acceptance, or load measurements are available yet.
- Existing `APP_REDIS_URL` has no current application call sites. Do not claim the application depends on or benefits from Redis until that integration is implemented and verified.

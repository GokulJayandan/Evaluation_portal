# Deployment guide

## Local stack

Use Docker Compose for a local, isolated run. Copy `.env.example` to `.env`, replace all placeholder values with unique random secrets, then run `docker compose up --build`. Provision the first administrator with `docker compose exec api python -m app.provision_admin`. Local API and web ports bind to loopback. Do not reuse local secrets for hosted environments.

## Hosted topology

Use a managed PostgreSQL service with private networking and TLS, a managed Redis instance only if throttling/session support is configured to use it, the API on a container platform, and the Next.js frontend on a static/serverless host that supports standalone Next.js output. Terminate TLS at the platform ingress. The browser must call the API origin configured at build time; configure exact CORS origins and secure, HTTP-only cookies for that topology. Do not use wildcard CORS with credentialed requests.

Before hosting, set independent secrets for the database migration role, restricted runtime role, session signing, and MFA seed encryption. Set `APP_ENVIRONMENT=production`, `APP_COOKIE_SECURE=true`, and `APP_REQUIRE_ADMIN_MFA=true`. Give the migration role schema ownership and use the restricted runtime role for API queries. Permit inbound database connections only from the API and migration runners. Keep `/docs` disabled in production as configured.

## Release sequence

1. Build immutable API and frontend images from a reviewed commit; scan dependencies and container images.
2. Back up the target database and record the migration version.
3. Run `alembic upgrade head` as the migration role from a one-off release job.
4. Deploy API and frontend, then check `/health/live`, `/health/ready`, login, evaluator submission, admin results, and XLSX export in staging.
5. Observe errors, latency, pool saturation, and lock contention before approving production release.
6. Roll back application images independently. For schema rollback, use a forward corrective migration or a tested restore; do not downgrade data-bearing migrations blindly.

The repository contains local Dockerfiles and Compose only. No hosting provider, DNS, TLS certificate, production secrets, or production deployment is configured here. Confirm the actual provider's health checks, trusted proxy settings, cookie domain, CORS origin, and database TLS parameters before release.

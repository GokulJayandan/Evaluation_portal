# Performance, security, and pre-deployment audit plan

Audit started: 2026-11-28; local verification continued 2026-11-29. Source state audited: PR branch `fix/backend-image-scan` at `5fc7b3e`; implementation is isolated on `audit/predeploy-perf-security`. The repository is public. The audit branch is not a production release.

## Phase 0 — repository and environment audit

### Components inspected

- README, `architecture.md`, `STAGING_DEPLOYMENT.md`, `PRODUCTION_READINESS_REPORT.md`, `DEPLOYMENT.md`, `LOAD_TESTING.md`, and current CI workflow.
- FastAPI routes, Pydantic schemas, SQLAlchemy models, Alembic setup, session/auth dependencies, score write path, and existing tests.
- Next.js page/API client, frontend and backend Dockerfiles, Compose configuration, environment example, existing async and Locust load workloads.

### Current evidence

- Implemented runtime: Next.js frontend, FastAPI API, PostgreSQL data store, Alembic migrations, optional Redis setting. `APP_REDIS_URL` has no application call site; CI only verifies the Redis service round trip.
- Existing tests: unit tests for password/TOTP/scoring helpers and a PostgreSQL integration flow covering event isolation, two evaluators scoring, idempotency, history, lock behavior, result access, and score constraints. Hosted Linux CI previously passed this suite with PostgreSQL and Redis service containers.
- Existing load helpers: one Locust read-oriented profile and an asyncio login/read/draft/submit workload. They do not provide the requested k6 workload family, synthetic account lifecycle, resource telemetry, or measured capacity results.
- Existing hosted CI has Gitleaks, Semgrep, pip-audit, npm audit, Trivy filesystem and image scans, image builds, integration services, and SBOM artifact generation. It does not run ZAP. See the latest verified CI link in `PRODUCTION_READINESS_REPORT.md`.
- Local ports 3000, 8000, 5432, and 6379 were not listening during this verification. Docker and Locust are unavailable. k6 v2.4.0 and Playwright Chromium were downloaded into ignored `.tools/`; k6 script inspection and Playwright test discovery passed. Python dependencies were installed into an ignored local virtual environment. Backend unit tests and Ruff passed; PostgreSQL/Redis integration and live browser tests still require running services and an actual isolated target.
- Frontend typecheck, ESLint, and production build passed. `npm audit` reported zero vulnerabilities. The local Vitest runner remains blocked by Windows esbuild access denial when traversing the protected parent workspace; the unchanged test suite must run in hosted Linux CI.
- No staging host or approved scan target is configured. No live performance/security scan will be aimed at an invented URL.

### Endpoints discovered (from `backend/app/main.py`)

- Liveness/readiness: `GET /health/live`, `GET /health/ready`.
- Authentication and session: `POST /api/v1/auth/login`, `/logout`, `/change-password`; `GET /api/v1/auth/me`, `/csrf`.
- Evaluator reads/writes: `GET /api/v1/events`, `/api/v1/events/{event_id}/teams`, `/teams/{team_id}`, `/criteria`, `/my-evaluations`; `PUT /api/v1/events/{event_id}/teams/{team_id}/my-evaluation`; `POST /api/v1/events/{event_id}/teams/{team_id}/submit`.
- Admin reads/writes: `/api/v1/admin/dashboard`, events, teams, evaluators, criteria versions, event lifecycle, leaderboard, results, audit logs, invalidation, and spreadsheet export.
- Mutations use the session CSRF token. Score writes require `Idempotency-Key`; updates require `expected_revision`. These headers and preconditions must be honored in test scripts.

### Initial engineering findings

1. **High confidence bottleneck:** leaderboard queries evaluations and score sums inside a loop over each team. Admin results add evaluator, per-evaluation score, and per-team criterion-average queries. This grows database round trips approximately with teams and evaluations. Replace with bounded set-based queries and regression tests.
2. **Additional read amplification:** evaluator history queries scores separately per evaluation (up to 200). Replace with one batched score query and regression coverage.
3. **Intentional write serialization:** score mutations and event lock changes acquire the same event row lock. This protects the lock boundary and integrity, but serializes score writes within an event. Do not weaken it without correctness evidence; capacity must be measured on declared staging resources.
4. **Connection budget:** SQLAlchemy uses pool size 10 plus overflow 5 per API process. Provider/database connection limits must account for workers, migration jobs, and admin connections.
5. **Cache:** Redis is configured but unused by application routes. Do not claim cache acceleration, Redis-backed rate limits, or Redis session behavior.
6. **Security controls found in code:** Argon2id hashes, TOTP/MFA support, hashed opaque session/CSRF tokens, idle and absolute expiry, HttpOnly/Secure/SameSite-configurable cookies, CSRF checks on mutations, backend role dependencies, exact-origin credentialed CORS, size and row limits for workbook imports, formula-safe XLSX cell export, event-level data constraints, idempotency, optimistic revision checks, and request security headers.
7. **Security verification is incomplete:** source review and automated CI checks do not establish a full ASVS assessment, external penetration test, provider TLS/network posture, backup restore, or browser cookie behavior. Rate-limit cleanup/table growth, synchronous Argon2 work in async routes, and large synchronous XLSX operations require load/operational review.

## Ordered test plan

| Step | Test/action | Target | Gate / evidence |
| --- | --- | --- | --- |
| 1 | Set-based leaderboard/results/history query refactor plus Postgres query-count and aggregate correctness regression tests | Hosted PostgreSQL CI, local only if isolated PG can be started | Green migration and backend test suite; compare query counts on synthetic fixture. |
| 2 | Test-only idempotent synthetic seeder and safe scoped reset | Only `APP_ENVIRONMENT=test` and explicitly isolated DB; no production | Account counts, event/team/rubric IDs and reset behavior; credential file excluded from Git and permission-restricted. |
| 3 | k6 smoke, ramp, stress, spike, soak, scoring-concurrency scripts | Local/CI mock checks only until a real approved isolated staging URL exists | Target guard requires explicit approval; reports include counts, latency percentiles, RPS and errors. Monitor infrastructure separately. |
| 4 | Playwright admin/evaluator workflows and authorization boundaries | Local only with app/services; actual browser session checks require staging | Synthetic accounts only; no production target or real users. |
| 5 | OWASP ASVS 5.0.0 evidence matrix and safe manual review | Source/config/CI evidence | Every control marked PASS, FAIL, BLOCKED, NOT RUN, or NEEDS REVIEW with concrete evidence. |
| 6 | Add manually triggered, staging-environment-gated ZAP baseline workflow | Approved HTTPS staging frontend only | No target configured now; passive baseline only; HTML/JSON reports artifacted. No active scan. |
| 7 | Failure/recovery and performance profiles (5/10/25/50/100; 200 optional, 30-minute soak) | Isolated staging only | Explicit staging approval, monitoring access, synthetic data, progressive ramp, stop conditions and database reconciliation. |
| 8 | Deployment checklist and evidence report | Repository docs | No production readiness claim; record all unrun external gates as blocked/not run. |

## Safety constraints

- All synthetic seeding requires explicit test environment configuration and writes only deterministic `example.invalid` identities.
- All k6 and browser tests reject production targets and require explicit target approval; load tests must not run unless the operator has confirmed staging and monitoring.
- Do not run ZAP or load traffic until an actual staging URL and test window are approved.
- Do not deploy or mutate DNS, create paid resources, or bypass GitHub review protections.
- Record measurement data only when it came from an actual run. Do not infer a user-capacity ceiling from CI or static analysis.

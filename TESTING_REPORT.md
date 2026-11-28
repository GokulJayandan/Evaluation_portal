# Testing report

## Local verification

The following checks were run in the workspace on 2026-11-27:

- Backend Ruff lint: passed.
- Backend pytest with the local PostgreSQL integration database enabled after security-driven dependency upgrades: 8 passed.
- Fresh PostgreSQL database migration: Alembic reached `0003_lock_order`; 17 public tables and 6 non-internal `trg_*` triggers were present.
- Local custom-format PostgreSQL dump restored into a separate database; migration revision and row counts verified (5 events, 8 evaluations, 8 score rows, 72 audit rows).
- Frontend clean `npm ci` install and audit passed; 2 component tests passed; TypeScript typecheck, ESLint, and optimized Next.js production build passed. Vite 7/Vitest 4 avoid the Windows application-control block on native Vite 8 binaries.
- npm advisory audit: zero known advisories after pinning patched Vite/esbuild/Vitest versions; re-run `npm audit` at release time because advisories change.
- Gitleaks scanned the source tree: no leaks found.
- Trivy scanned source manifests and Dockerfiles with development dependencies enabled: zero vulnerabilities, misconfigurations, or secret findings at scan time.
- pip-audit scanned the patched backend requirements: no known vulnerabilities found.
- GitHub Actions CI also defines Gitleaks, pip-audit, Semgrep, and Trivy jobs. Those hosted jobs have not run; a local Semgrep scan could not read its package directory under the Windows application-control policy.
- pip-audit also scanned the optional load-test requirements: no known vulnerabilities found.
- YAML parsing passed for the CI workflow and Docker Compose configuration.

The PostgreSQL integration tests cover authentication and role boundaries, event/team/criteria setup, evaluator membership, concurrent evaluation writes, idempotency, decimal totals, result visibility, invalidation, lifecycle locking, and database score guards. They use synthetic local data.

## Follow-up verification (2026-11-28)

- Backend Ruff passed after the name-based login and email-optional evaluator account changes.
- A separate local PostgreSQL verification database migrated through `0003_lock_order`; the full backend suite passed again: 8 passed in 8.19 seconds. This kept the app's local event database separate from integration-test records.
- Frontend TypeScript and ESLint passed after the separate sign-in and evaluator account changes.
- The updated Vitest run could not load `vitest.config.ts`: esbuild reported Windows access denied while trying to read `../..` from the frontend workspace. No test result is claimed for the changed component suite.
- Fresh npm audit could not reach `registry.npmjs.org`; pip-audit failed while preparing its temporary pip environment; Trivy could not download its vulnerability database due restricted network access. The clean npm/pip/Trivy results above are historical results from 2026-11-27, not fresh results for this follow-up.
- A repository-wide Gitleaks scan without Git metadata traversed ignored `.tools/` downloads and hit Windows access restrictions. A Gitleaks scan of the actual Git staging area is required before the initial commit.
- No Docker runtime or authenticated local GitHub CLI session is available. The connected GitHub app can read and write the supplied repository, but hosted CI has not run.

## Follow-up verification (2026-11-28, repository preparation)

- Backend Ruff passed for the application, tests, migrations, and load tests.
- PostgreSQL integration suite passed: 8 passed in 5.39 seconds against the isolated `hackathon_verify_exports` database after fresh migrations. The flow now also validates exported workbook rows and formula-injection escaping.
- Frontend TypeScript typecheck, ESLint, and optimized production build passed. The two Vitest component tests remain blocked because esbuild cannot read the parent directory above the workspace under Windows access controls.
- CI and Dependabot YAML parsed successfully. Third-party actions in CI are pinned to reviewed immutable commit SHAs, including the Python setup action in the security job.
- The local PostgreSQL bootstrap now requires database role passwords from environment variables; Compose requires them from `.env`, and `.env.example` contains replacement prompts rather than usable credentials. Shell syntax and Compose YAML parsing passed.
- Gitleaks staged-source scan and staged-content review are pending. Trivy's cached-database scan reported zero findings, but the cache was stale; fresh database download, npm audit, and pip-audit are blocked by network access.
- GitHub target `GokulJayandan/Evaluation_portal` remains public and empty until publication. Docker verification remains blocked because no Docker runtime is installed.

## Not run / not evidenced

No external staging deployment, browser end-to-end test against hosted services, OWASP ZAP, Semgrep scan, authorized 50/100/500-user run, TLS/DNS setup, or production acceptance run was performed. Docker Compose could not be exercised because Docker is not installed in this workspace. The portable asyncio load runner passed syntax/lint/help checks but has not been run against an event with synthetic evaluator credentials. Locust remains available, but its Windows native gevent extension is blocked by application control. The local database restore cannot establish managed backup performance or production RPO/RTO. These remaining checks require an isolated target environment and operational configuration. See [production readiness](PRODUCTION_READINESS_REPORT.md).

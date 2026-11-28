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
- Frontend TypeScript typecheck, ESLint, and optimized production build passed. The local Vitest invocation was blocked because esbuild could not read the parent directory above the workspace; the hosted Linux CI run later passed the frontend test step.
- CI and Dependabot YAML parsed successfully. Third-party actions in CI are pinned to reviewed immutable commit SHAs, including the Python setup action in the security job.
- The local PostgreSQL bootstrap now requires database role passwords from environment variables; Compose requires them from `.env`, and `.env.example` contains replacement prompts rather than usable credentials. Shell syntax and Compose YAML parsing passed.
- At that point, Gitleaks, fresh Trivy, npm audit, and pip-audit results were pending or blocked locally. The hosted CI run below now supplies fresh Gitleaks, npm audit, pip-audit, Semgrep, and Trivy results.
- GitHub target `GokulJayandan/Evaluation_portal` was public and empty at that point; it is now published. Docker verification remains blocked because no Docker runtime is installed.

## Hosted publication and verification (2026-11-28)

- Published to the user-selected public repository [`GokulJayandan/Evaluation_portal`](https://github.com/GokulJayandan/Evaluation_portal). GitHub `main` is at commit `8d9dc6be10bd13b90c4c2009b9dcddc4ff360c0d` (`Fix uploaded source integrity and CI configuration`). The repair was a forward commit; no force update was used.
- The GitHub tree contains 71 files. Every file blob SHA was checked against the local Git tree before the repair commit, including the two CRLF-sensitive TypeScript configuration files.
- Hosted CI run [46155372096](https://github.com/GokulJayandan/Evaluation_portal/actions/runs/46155372096) passed all three jobs: backend (fresh PostgreSQL migrations, Ruff, 8 pytest tests), frontend (`npm ci`, `npm audit`, typecheck, Vitest, ESLint, production build), and security (Gitleaks, pip-audit, Semgrep, Trivy filesystem scan).
- The CI failure on the first upload exposed file truncation during transfer and seven Semgrep findings requiring Dependabot cooldowns. The repository tree was corrected and all seven update entries now specify a 7-day cooldown. The corrected run is green.
- The local database bootstrap now requires DB role passwords from environment variables; Compose requires them from `.env`, and `.env.example` contains replacement prompts rather than usable credentials. Shell syntax and Compose YAML parsing passed.
- Sixteen Dependabot update PRs are open. They were generated automatically, remain unmerged, and have not been individually regression-tested.
- The sandbox blocks direct Git transport to GitHub, so local history is not yet connected to the GitHub bootstrap/import history. The connected GitHub API confirmed the published branch and content.
- Docker remains unavailable locally. No external staging, browser acceptance, ZAP, load profiles, managed backup restore, DNS/TLS, or production monitoring were verified.

## Not run / not evidenced

No external staging deployment, browser end-to-end test against hosted services, OWASP ZAP, Semgrep scan, authorized 50/100/500-user run, TLS/DNS setup, or production acceptance run was performed. Docker Compose could not be exercised because Docker is not installed in this workspace. The portable asyncio load runner passed syntax/lint/help checks but has not been run against an event with synthetic evaluator credentials. Locust remains available, but its Windows native gevent extension is blocked by application control. The local database restore cannot establish managed backup performance or production RPO/RTO. These remaining checks require an isolated target environment and operational configuration. See [production readiness](PRODUCTION_READINESS_REPORT.md).

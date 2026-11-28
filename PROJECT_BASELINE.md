# Project Baseline

Baseline reviewed on 2026-11-28 for the existing Evalu8 hackathon judging platform.

## Architecture and versions

- Frontend: Next.js 16.4.6, React 19.3.1, TypeScript 6.0.3. It provides administrator and evaluator workspaces.
- API: FastAPI 0.165.0 on Python 3.13.17, SQLAlchemy async 2.0.40, asyncpg 0.30.0, and Alembic 1.15.2.
- Data: PostgreSQL 18.7 is authoritative for events, teams, criteria versions, evaluations, audit history, and results. Redis is optional support infrastructure.
- Local UI/API endpoints: `http://localhost:3000` and `http://localhost:8000`; local PostgreSQL listens on `127.0.0.1:55432`.
- The application runs locally without Docker. Docker Compose is supplied but Docker is not installed in this workspace.

## Directory structure

- `frontend/`: Next.js app, components, styles, tests, package manifests, and Dockerfile.
- `backend/app/`: FastAPI routes, schemas, configuration, database setup, security, and models.
- `backend/alembic/`: three PostgreSQL migrations through `0003_lock_order`.
- `backend/tests/`: security, scoring helper, and opt-in PostgreSQL integration tests.
- `infra/postgres/`: PostgreSQL image setup.
- `loadtests/`: Locust workload and portable asyncio HTTP workload.
- `.github/workflows/`: CI and security workflow configuration.
- Root documentation: architecture, schema, API, deployment, backup/recovery, security, testing, and readiness reports.

## Existing functionality

- Separate administrator and evaluator sign-in paths; accounts may use their display name as the login ID. New evaluator accounts can be created with a name and password without collecting email. The database still has an internal email column for compatibility.
- Administrator event, team, evaluator, criteria, MFA, results, audit, and export workflows.
- Evaluator event membership, team scoring, drafts/submissions, password changes, and session controls.
- Session cookies, CSRF checks, Argon2id password hashes, optional TOTP MFA, login throttling, audit logs, and health/readiness endpoints.
- PostgreSQL transactions, constraints, criteria versioning, score guards, idempotency, revision tracking, and event locking.
- Dockerfiles, Compose configuration, CI workflow, migration history, backup/recovery guidance, and a local load runner.

## Verification evidence

Recorded in `TESTING_REPORT.md` on 2026-11-27: eight PostgreSQL integration tests passed; fresh migrations reached `0003_lock_order`; local dump/restore row counts were checked; two frontend component tests, typecheck, lint, and production build passed. Historical npm/pip audits, Gitleaks, and Trivy scans were reported clean at that time.

On 2026-11-28, frontend TypeScript and ESLint checks passed after the login/account changes, and backend Ruff passed. The API readiness endpoint returned `ready`; name-based administrator login returned role `ADMIN`; the evaluator request schema accepted a name/password payload without email.

Local frontend Vitest and fresh local dependency scans were blocked by Windows access controls and registry access. Those local limitations were resolved for release verification by the hosted Linux CI run recorded below.

The follow-up Excel export test checks that a team name beginning with `=` is written as literal text and that evaluator-score rows are present. Backend Ruff and all 8 PostgreSQL tests passed on 2026-11-28 after making integration fixture names unique per run. Frontend typecheck, ESLint, and production build passed; Vitest remains blocked by Windows access to the parent directory.

## GitHub and repository state

- The workspace started without Git history. The local `main` history is kept in an isolated Git metadata directory because the sandbox disallows writes to the conventional `.git` directory. Local HEAD is `7b5b5ba`.
- The linked repository is `https://github.com/GokulJayandan/Evaluation_portal`, public on `main`. Its source is published at `8d9dc6be10bd13b90c4c2009b9dcddc4ff360c0d`; all 71 remote file blob hashes were verified against the local Git tree before the forward repair commit.
- The local and GitHub commit histories are not yet connected: the GitHub App created a README bootstrap commit before importing the project, and direct Git fetch was blocked by network policy. The remote source tree matches local tracked content. Clone the GitHub branch for future pushes, or reconcile histories when local Git network access is available.
- The attached plan named a different target repository (`hackathon-evaluation-platform`); it does not currently exist under the account. The latest user instruction selects the linked repository instead.
- GitHub CLI is installed locally, but its cached token is invalid. The connected GitHub app reports repository admin/push permission.

## Current release gaps

- Hosted GitHub Actions CI and the security job passed on commit `8d9dc6be10bd13b90c4c2009b9dcddc4ff360c0d`. Branch protection could not be verified: the connected GitHub integration returned HTTP 403 for the branch protection endpoint. Sixteen Dependabot update PRs are open and have not been merged.
- No production GitHub secrets have been configured; branch protection and remaining repository-level security settings need verification from an account with settings access.
- Docker/Compose verification is blocked by the missing Docker runtime.
- Staging, browser end-to-end testing, ZAP, hosted scans, and measured 50/100/500-user load profiles remain outstanding.
- Vercel/Render or equivalent hosting, production secrets, DNS/TLS for `4c.in`, backup ownership, recovery targets, monitoring, and production acceptance decisions remain unconfigured.
- Windows application control denied access to the locally installed Semgrep package and Locust's native gevent extension in prior attempts.

## Known technical debt and operational notes

- The current app is a compact single-page frontend and single FastAPI route module; preserve it unless evidence supports a focused refactor.
- The display name is now a sign-in identifier; new names are required to be unique. Existing email and evaluator-code sign-in remain supported for compatibility.
- The user table retains a required email column, populated with an internal `.invalid` address for newly created name/password accounts. There is no email delivery integration.
- Local `.tools/` contains downloaded runtimes, scanners, credentials, database files, reports, and backups. `.gitignore` excludes it and local `.env` files; verify staged contents before any commit.
- Do not claim production readiness until external staging, security, load, operational, and business-policy gates have evidence and owners.

# CI/CD guide

## Workflow

`.github/workflows/ci.yml` runs on pushes and pull requests.

- `backend`: Python 3.13, PostgreSQL 18 service, Alembic upgrade, Ruff, and the PostgreSQL pytest suite.
- `frontend`: Node 24, `npm ci`, `npm audit`, typecheck, Vitest, ESLint, and production build.
- `security`: Gitleaks, pip-audit, Semgrep, and Trivy filesystem scanning for high and critical findings.
- `containers`: Docker Compose build/startup and health smoke checks, API/web restart check, Trivy high/critical image scans, and 14-day CycloneDX SBOM artifacts for the API and frontend images.

Third-party workflow actions are pinned to reviewed immutable commit SHAs. Workflow permissions default to `contents: read`. Hosted run [46155372096](https://github.com/GokulJayandan/Evaluation_portal/actions/runs/46155372096) passed the original backend, frontend, and security jobs. The container job was added afterward and must pass on its first run before Docker verification is marked complete.

## Local commands

```powershell
cd backend
python -m alembic upgrade head
python -m ruff check app tests alembic ../loadtests
python -m pytest -q

cd ../frontend
npm ci
npm audit
npm run typecheck
npm test -- --run
npm run lint
npm run build
```

Run the PostgreSQL tests against a disposable database. Do not point test commands at production.

## Security updates

Dependabot opens update PRs; it does not prove compatibility and updates are not auto-merged. Run the affected backend or frontend checks on each PR and inspect migration or major-version changes manually.

No production deployment job is configured. Add one only after staging, secrets, rollback, and release approvals are defined.

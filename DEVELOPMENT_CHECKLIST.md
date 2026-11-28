# Development checklist

## Local implementation

- [x] Architecture, schema, API, threat model, and phased plan
- [x] FastAPI backend, database models, three Alembic revisions, and least-privilege local roles
- [x] Authentication, session, CSRF, MFA, credential lifecycle, authorization, and audit controls
- [x] Event, evaluator, membership, team, criteria version, scoring, locking, results, import/export
- [x] Administrator and evaluator web portals
- [x] Backend unit and PostgreSQL integration tests
- [x] Frontend component tests, typecheck, lint, and production build
- [x] Fresh local PostgreSQL migration
- [x] Dependency audits (npm and pip-audit reported zero known advisories at the checked time)
- [x] Local Gitleaks and Trivy scans; pip-audit (no findings at scan time)
- [x] Local deployment, load-test, backup/recovery, and readiness documentation
- [x] CI workflow for migrations, backend/frontend tests, typechecking, lint, build, npm audit

## External release gates

- [ ] Product owner confirms tie rules, criteria change policy, retention/deletion, hosting, RPO/RTO
- [ ] Hosted CI runs Gitleaks, pip-audit, Semgrep, and Trivy on the reviewed commit
- [ ] OWASP ZAP and staging penetration checks run against the staging deployment
- [ ] Staging browser acceptance and security checks pass
- [ ] Authorized 50/100/500-user load profiles meet agreed targets with DB integrity reconciliation
- [ ] Encrypted managed backups and isolated restore drill demonstrate approved RPO/RTO
- [ ] Provider-specific TLS, DNS, secrets, monitoring, alerting, and rollback are configured
- [ ] Production release approved after evidence review

**Current status:** Local build and tests are complete. This is not a production-ready certification; external gates remain open as detailed in [PRODUCTION_READINESS_REPORT.md](PRODUCTION_READINESS_REPORT.md).

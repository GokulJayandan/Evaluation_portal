# Final deployment checklist

Use **PASS**, **FAIL**, **BLOCKED**, **NOT RUN**, or **NEEDS REVIEW** for every gate and attach evidence. This is a checklist, not a claim that any gate has passed.

## A. Application

- [ ] **NEEDS REVIEW** Critical workflows pass in staging: admin event, rubric, teams, evaluator accounts, judging, results and export.
- [ ] **NEEDS REVIEW** Admin/evaluator permissions and cross-evaluator data isolation are verified via API and browser.
- [ ] **NEEDS REVIEW** No known critical functional bugs remain.

## B. Performance

- [ ] **NOT RUN** Progressive load tests completed at 5, 10, 25, 50, 100 and optional 200 VUs.
- [ ] **NOT RUN** P50/P95/P99, RPS, error rate, CPU, memory, DB connections/pool waits, query latency and cache health recorded.
- [ ] **NOT RUN** Same-team concurrent scoring and database reconciliation passed.
- [ ] **NOT RUN** 30-minute soak and controlled spike completed without instability.
- [ ] **NEEDS REVIEW** Highest tested concurrency and capacity limits accepted by the owner; do not infer from a smaller test.

## C. Security

- [x] **PASS (audit branch `72a92f8`)** No findings in hosted full-history Gitleaks; local history and worktree scans also passed.
- [x] **PASS (audit branch `72a92f8`)** Hosted npm audit, pip-audit, Semgrep, Trivy filesystem/container scans, and SBOM generation passed in run 46183001951; npm audit also passed locally.
- [ ] **NOT RUN** No unresolved critical findings; high findings resolved or formally accepted by owner.
- [ ] **NEEDS REVIEW** Authorization tests, session behavior, secure cookies, CORS, CSRF, CSP/security headers and TLS verified on staging.
- [ ] **NOT RUN** Passive ZAP baseline run on approved staging URL and report reviewed.
- [ ] **NEEDS REVIEW** Independent security review/penetration test scope and findings accepted.

## D. Database

- [ ] **PASS (CI scope)** Migrations and PostgreSQL constraints tested in hosted integration CI.
- [ ] **NEEDS REVIEW** Production/staging DB roles are split between schema migration and restricted runtime access.
- [ ] **NOT RUN** Backup completed and restoration drill succeeded with recorded duration/integrity.
- [ ] **NEEDS REVIEW** Concurrent score writes, idempotency, revision history, aggregates and event lock verified.

## E. Infrastructure

- [ ] **BLOCKED** Provider environment variables configured in the correct environment; no secret values in Git.
- [ ] **BLOCKED** HTTPS/TLS, exact CORS origin, cookie domain/SameSite/Secure behavior and trusted proxy setup verified.
- [ ] **BLOCKED** Liveness/readiness health checks pass during start, dependency failure and recovery.
- [ ] **BLOCKED** Database/cache private access, firewall/IP allowlists and resource limits reviewed.
- [ ] **BLOCKED** Logs, dashboards and alerts cover errors/latency, DB pool saturation, auth throttling, exports, audit writes and backups.

## F. Operations

- [ ] **NEEDS REVIEW** Rollback and forward-migration plan documented and rehearsed.
- [ ] **BLOCKED** Incident contact and on-call owner documented.
- [ ] **BLOCKED** Backup schedule, retention and restore owner documented.
- [ ] **NEEDS REVIEW** Deployment steps and synthetic-data cleanup documented.
- [ ] **NEEDS REVIEW** Rate-limit bucket retention and unused Redis service decision recorded.

## G. Final approval

- [ ] **BLOCKED** Independent code review approved; PR #18 currently requires an eligible reviewer.
- [x] **PASS (audit branch report revision `b982fd0`)** All required hosted CI jobs passed in [run 46184602757](https://github.com/GokulJayandan/Evaluation_portal/actions/runs/46184602757).
- [ ] **BLOCKED** Staging E2E tests pass against the actual deployed URL.
- [ ] **BLOCKED** Staging performance tests pass with accepted capacity evidence.
- [ ] **BLOCKED** Security review approved.
- [ ] **NOT APPROVED** Separate explicit production deployment authorization received.

## Current disposition

**Staging:** BLOCKED until PR #18 receives independent review/merge, provider access and isolated services are available, and the actual staging URL is configured.
**Production:** NOT APPROVED. A passing CI pipeline alone is insufficient.

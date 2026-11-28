# Security Threat Model

**Status:** Design-stage threat analysis; no scanners, penetration testing, or runtime verification have been performed. Verification baseline: OWASP ASVS 5.0.0 as requested in the build prompt. Scope must be mapped to applicable ASVS requirements during implementation.

## Assets and trust boundaries

### Assets

- Account credentials, Argon2id hashes, admin MFA material, temporary credentials, session secrets.
- Event membership and lifecycle/lock state.
- Evaluation drafts, submitted marks, comments, revisions, criteria versions, results.
- Team and member details; evaluator identity and activity.
- Audit records, exports, database backups, configuration/secrets.
- Availability and integrity of the judging period workflow.

### Boundaries

1. Browser to frontend/API: untrusted input, cookies, CSRF, XSS, browser extensions.
2. Frontend to API: request identity is session-derived; never trust role/event/evaluator IDs in payloads.
3. API modules to PostgreSQL: transactions, least-privilege role, parameterized queries, pooled connections.
4. API to Redis: non-authoritative cache/rate limiting; Redis outage or stale keys must not corrupt scores.
5. Hosting/proxy to app: TLS, forwarded headers, origin, client IP and request-size trust configuration.
6. Build pipeline and operators: dependency, secret, image, migration and deployment supply chain.
7. Exports and backups: generated artifacts may leave primary access boundary and require controlled expiry/storage.

## Threats and mitigations

| Threat | Impact | Required controls and verification |
| --- | --- | --- |
| Evaluator reads another evaluator's scores/comments (BOLA/data leak) | Loss of confidential judging; manipulation | Scope queries by session user and event membership; separate evaluator/admin response schemas; deny-by-default service authorization; API tests for cross-user/cross-event IDs. Consider `404` for inaccessible records. |
| Evaluator forges event, evaluator, role, team, or criterion IDs | Unauthorized participation or cross-event writes | Derive actor/role from session; composite FKs; verify event membership/team/version in transaction; reject unknown/cross-event criteria; test all sensitive endpoints. |
| Concurrent lock and submission race | Marks accepted after lock or lost valid submission | Same event row lock in evaluation writes and lock transitions; transactional recheck; short transactions; race integration test and DB postcondition. |
| Duplicate network retry creates multiple evaluations | Inflated aggregate | Idempotency record unique per actor/route/key plus unique evaluator/team/event; replay identical response, conflict on changed payload; concurrency test. |
| Stale two-tab edit overwrites marks | Silent lost update | Revision number/ETag compare-and-swap, `409` conflict, immutable revision snapshot; test simultaneous edits. |
| Malicious or weak temporary credential; credential theft | Account takeover | CSPRNG word-list passphrase with sufficient entropy; Argon2id; one-time no-store display; expiry and forced replacement; rate limiting; no password recovery by public ID; generic login failures. |
| Brute force or account enumeration | Account compromise and identity discovery | Shared rate limit by account/IP, adaptive throttling, generic responses, bounded MFA attempts, security logs without secrets; verify Redis failure behavior. |
| Session theft/fixation/replay | Unauthorized account use | Opaque random server-side session, hash at rest, rotate after login, HttpOnly/Secure/SameSite, idle/absolute expiry, revoke on reset/deactivation, TLS, CSRF/Origin checks. |
| CSRF against cookie-authenticated writes | Unauthorized scores/admin changes | Synchronizer/double-submit CSRF token, Origin allowlist, SameSite cookie, no state mutation on GET; browser integration tests. |
| XSS in team/criterion/comment text | Session actions/data theft | Contextual output encoding, React escaping, strict CSP, avoid unsafe HTML, validate rich text policy; XSS payload tests. |
| SQL injection/mass assignment | Data theft/corruption, privilege escalation | SQLAlchemy bound params, explicit allowlisted Pydantic input models, no generic ORM patch from request, least-privileged DB role; Semgrep/review/integration tests. |
| Spreadsheet formula injection | Code execution/external link behavior in spreadsheet clients | Neutralize formula/control prefixes in all untrusted exported cells, use safe XLSX writer APIs, export tests with dangerous values. |
| Criteria changes alter historical results | Incorrect ranking/dispute | Immutable criteria versions, evaluation/revision snapshots, no in-place edits, explicit new-version policy; historical recomputation tests. |
| Audit modification or sensitive data leakage through logs | Dispute cannot be resolved; credential compromise | Append-only API path, DB grants restrict update/delete, field allowlist, backups/protected sink; redact secrets, tokens, comments where unnecessary; acknowledge DBA threat. |
| Malicious/oversized spreadsheet import or export | Resource exhaustion, parser exploit | MIME/signature validation, file/row/column limits, isolated parser, request timeouts, staged validation and explicit commit; bounded export jobs and rate limits. |
| Denial of service / resource exhaustion | Judging unavailable during event | Rate limits, body/page limits, bounded async pools, request/query/export timeouts, backpressure, dependency health monitoring, load and spike tests. |
| Redis outage/stale cache or shared state | Bypass throttle, stale results, app failure | PostgreSQL remains source of truth; define fail-closed/degraded rate limit policy; versioned cache keys/write invalidation; never cache authorization decisions across users. |
| Secret/dependency/container compromise | Account/data compromise | Secret manager/env injection; Gitleaks, dependency scanning, Semgrep, Trivy; pinned/updated dependencies and images; CI protected branches and review. |
| Backup theft, corruption, or unusable restore | Permanent loss/exposure | Encryption, least privilege, retention, managed PITR where offered, restore drills in isolated environment, measured RPO/RTO; document evidence. |
| Misconfigured CORS/cookies/proxy | Cross-site credential misuse or session failure | Explicit origin allowlist, trusted proxy settings, cookie-domain configuration, TLS; staging tests on actual deployment topology. |
| Admin account compromise | Full event manipulation and data exposure | MFA, strong credential policy, rate limiting, reauthentication for sensitive actions where appropriate, session revocation, audit alerting, backup/restore. |

## Security invariants

1. Only an active authenticated admin can administer events, accounts, criteria, results, exports, and audit queries.
2. Evaluator access is limited to active event memberships and the evaluator's own evaluations.
3. Every accepted score is valid for the evaluation's immutable criteria version and remains within maximum/precision limits.
4. Lock state is authoritative in PostgreSQL and serialized with all score writes.
5. No retry can create a duplicate evaluator/team/event evaluation.
6. Every material state change writes a corresponding audit/revision record in the same transaction.
7. No password, raw temporary credential beyond one-time response, raw session secret, MFA secret, or application secret is persisted in logs or ordinary audit payloads.

## Operational controls and incident readiness

Use TLS, strict security headers, explicit CORS, environment/secrets manager configuration, DB network restrictions, least-privilege runtime/migration roles, request limits, dependency health checks, security event logging, and encrypted backups. Alert on repeated failed logins, admin credential resets, event lock/unlock, unusual export volume, audit write failures, DB pool exhaustion, and elevated 4xx/5xx rates. Define an incident process for credential revocation, session revocation, event freeze, audit preservation, restore, and user notification before live use.

## Required verification evidence (not yet run)

- Authorization matrix tests per sensitive endpoint, including cross-event/object substitution.
- Session, CSRF, MFA, forced password change, reset, throttling, and revocation tests.
- Transaction/race tests for lock vs submit, duplicate retries, and optimistic edits.
- DB constraint/trigger and migration tests using PostgreSQL, not SQLite substitutes.
- Semgrep, Gitleaks, dependency vulnerability scanner, Trivy, OWASP ZAP against staging, and Schemathesis where practical.
- k6 and/or Locust concurrent workload tests with database verification afterward.
- Backup restore drill plus measured RPO/RTO.

No security scan, penetration test, load test, backup restore, or production deployment has occurred in Phase 1.

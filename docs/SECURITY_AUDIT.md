# Application security audit

**Status: NEEDS REVIEW before staging acceptance; NOT a certification or penetration test.** Source and deployment configuration were inspected on `audit/predeploy-perf-security`; required hosted CI passed on audit head `72a92f8` in run 46183001951.

Baseline: [OWASP ASVS 5.0.0](https://asvs.owasp.org/). ASVS gives a structured set of technical security requirements; this document records sampled repository evidence and gaps, not a complete requirement-by-requirement independent verification.

## Findings register

| ID | Severity | Finding | Evidence | Remediation / retest |
| --- | --- | --- | --- | --- |
| SEC-01 | PASS | Passwords are not stored in plaintext in application tables. | `backend/app/security.py` uses Argon2 `PasswordHasher`; account routes persist hashes. | Existing helper tests and hosted backend CI passed. Keep temporary credential output `Cache-Control: no-store`; never log credentials. |
| SEC-02 | PASS | Opaque sessions and CSRF tokens are stored as keyed hashes. | `keyed_hash`, `current_session`, `require_csrf`; session cookies are HttpOnly and configurable Secure/SameSite. Idle and absolute expiry are checked server-side. | Existing session and flow tests passed in hosted CI. Verify HTTPS cookie behavior on actual staging browsers. |
| SEC-03 | NEEDS REVIEW | Admin MFA support exists but enforcement depends on `APP_REQUIRE_ADMIN_MFA`; current local default is false. | `config.py`, login flow, admin MFA routes. Production settings require MFA and Secure cookies. | Staging must enable MFA, provision a synthetic admin authenticator, and browser-test login, logout, expiry, and rotation. |
| SEC-04 | PASS | Admin and evaluator route groups enforce roles in backend dependencies. Evaluator history filters by the authenticated evaluator ID. | `admin_user`, `evaluator_user`, `event_member`, `my_evaluations`; integration test verifies evaluator cannot read admin leaderboard and users receive their own history. | Hosted role-isolation flow passed. Extend explicit cross-evaluator response assertions in the browser suite. |
| SEC-05 | PASS | Mutating session routes require CSRF and exact configured origins; credentialed CORS uses configured origins. | `require_csrf` and `CORSMiddleware` in `main.py`. | Hosted functional flow passed. Verify real staging origin/cookie behavior and reject wildcard CORS. |
| SEC-06 | PASS | SQL is composed with SQLAlchemy expressions; schemas bound input sizes and numeric ranges. Upload import reads only configured maximum plus one byte and limits rows. | `models.py`, `schemas.py`, team import route. | Existing validation and DB constraints are covered in hosted tests; add ZAP/passive and negative browser evidence after staging. |
| SEC-07 | PASS | XLSX export prefixes formula-like text with an apostrophe; API responses are no-store. | `safe_cell`, export route, API middleware. | Existing spreadsheet injection regression test passed in hosted PostgreSQL CI. |
| SEC-08 | PASS | Event/score referential integrity, score bounds, published rubric immutability, append-only history and write-window checks are enforced in PostgreSQL. | Composite FKs, check constraints, Alembic database triggers, transactional score path. | Hosted migration and concurrent integration flow passed. Preserve event-first lock order. |
| SEC-09 | PASS (hosted CI) | Dependency, source, secret, filesystem, and built container scans are in CI; full git history is scanned and image SBOMs are uploaded. | `.github/workflows/ci.yml`; report revision `b982fd0` passed in run 46184602757. | No critical/high finding is asserted outside the logs; review any later scan change before release. |
| SEC-10 | NOT RUN | OWASP ZAP baseline scan. | No approved staging URL is configured. | Workflow added as manual, `staging`-environment-gated passive scan with a required confirmation input; protect the GitHub staging environment and run only after an actual HTTPS target exists. |
| SEC-11 | NEEDS REVIEW | Login throttle is database-backed, keyed by HMAC, but stale bucket retention and cleanup policy are not documented/implemented. | `login_throttle` upserts `login_rate_buckets`; no prune job found. | Add an owner-approved retention/pruning policy and measure write overhead before adding cleanup to the hot login path. Monitor table growth. |
| SEC-12 | NEEDS REVIEW | Argon2 password verification/hashing and XLSX parsing/export are synchronous work inside async request handlers. | Login, change-password, evaluator create/reset, upload and export routes. | Load-test CPU/event-loop delay before moving work to a bounded worker pool or imposing more concurrency limits. No unmeasured behavior change made. |
| SEC-13 | PASS (query-count scope) | Admin leaderboard/results and evaluator history previously contained query amplification. | Set/batched reads in `leaderboard`, `results`, and `my_evaluations`; 30-team PostgreSQL query-count assertions passed in run 46183001951. | Live latency/resource impact remains NOT RUN; capture it on isolated staging before accepting capacity. |
| SEC-14 | NEEDS REVIEW | API pool can consume 15 PostgreSQL connections per process (`pool_size=10`, `max_overflow=5`). | `backend/app/db.py`. | Budget across worker count, migration task, provider limit, and admin access; capture pool wait/connection metrics during staged tests. |
| SEC-15 | NEEDS REVIEW | Redis URL is configured but is not used by product code. | No application route imports Redis; only integration connectivity test and deployment wiring exist. | Do not promise Redis-based cache, session, or rate limiting. Remove staging Redis if unnecessary or implement a real feature with failure semantics and tests. |
| SEC-16 | NOT RUN | Provider TLS, database network ACLs/roles, backup encryption, restore, monitoring/alerting, and production DNS controls. | No external staging/production account is connected. | Verify provider configuration and a restore drill before production approval. Never use production data for this audit. |

## Verification matrix

| Domain | Status | Evidence / gap |
| --- | --- | --- |
| Authentication | NEEDS REVIEW | Argon2, password rules, session hashing/expiry, logout invalidation, throttle, TOTP code are present. Browser expiry, brute-force behavior, and production MFA configuration need deployed tests. |
| Authorization | PASS (hosted integration scope) | Admin/evaluator dependencies and event membership checks are server-side; concurrent flow tests role denial and own-history filtering. Full ASVS object-level matrix is not complete. |
| Input/API | NEEDS REVIEW | Pydantic schemas, CSRF, origin checks, request size and workbook row limits exist. Need systematic malformed-input, request-body limit and ZAP checks. |
| Data/database | PASS (hosted integration scope) | PostgreSQL constraints, migration sequence, event lock and score revision behavior have hosted evidence. Backup/restore and provider TLS/role isolation remain unverified. |
| Infrastructure | NEEDS REVIEW | Non-root API/web containers, restricted local DB/cache ports, production headers and CI image scans exist. Provider network policy, TLS, runtime resource limits and hosted health recovery are not configured/verified. |
| Secrets | PASS (CI evidence) | Gitleaks full-history scan passed on audit head `72a92f8`; no secret values are reproduced. |
| XSS/SQLi/CSRF | NEEDS REVIEW | Parameterized SQL, CSRF and export formula defenses exist; no external penetration test, browser security scan, or exhaustive sink/source review has been completed. |

## Tool evidence

- **Gitleaks, pip-audit, npm audit, Semgrep, Trivy filesystem/container and image SBOM:** PASS on report revision `b982fd0` in hosted run 46184602757. Local Gitleaks worktree/history and `npm audit` also passed. Local pip-audit queried direct pinned requirements only; hosted CI performed the dependency resolution scan.
- **ZAP:** NOT RUN. The baseline is a time-limited spider plus passive analysis and does not perform attacks by default; see [official ZAP baseline documentation](https://www.zaproxy.org/docs/docker/baseline-scan/). A manual staging-only workflow is provided. No warning is ignored by this audit.
- **ASVS:** NEEDS REVIEW. Apply the official stable [ASVS 5.0.0 requirements](https://asvs.owasp.org/) with an independent reviewer before claiming ASVS conformance.

## Risk decisions required

1. Decide how long failed-login throttle buckets should be retained and how their removal is operated.
2. Decide whether Redis is required in staging or remove the unused service to reduce attack surface and monthly cost.
3. Confirm hosting-level database TLS, private access, role separation, encrypted backups and restore objective.
4. Review multi-worker connection budgets and synchronous Argon2/XLSX work with actual staging measurements.
5. Review any discovered critical/high CI or ZAP findings before staging acceptance. Do not suppress a finding to make a check green.

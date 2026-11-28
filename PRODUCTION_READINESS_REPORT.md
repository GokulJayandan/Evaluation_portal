# Production readiness report

**Overall status: BLOCKED for staging acceptance and production release.** The audit changes passed hosted CI on the audit branch, but staging resources are not connected and no live browser, ZAP, or load-test evidence exists. PR #18 still requires independent review; PR #19 is a draft stacked on it. This report does not claim production readiness.

**Repository:** [GokulJayandan/Evaluation_portal](https://github.com/GokulJayandan/Evaluation_portal) (public; visibility unchanged)
**Latest audited application code commit and CI-verified head:** `72a92f8` (`audit/predeploy-perf-security`)
**Audit implementation commit:** `69cee26`; `72a92f8` excludes Playwright specs from Vitest discovery.
**Latest verified report-only revision:** `b982fd0` (both hosted triggers passed)
**Current `main` commit:** `32c07fc` (unchanged; PR is not merged)
**Pull request:** [#18](https://github.com/GokulJayandan/Evaluation_portal/pull/18)
**Stacked audit PR:** [#19](https://github.com/GokulJayandan/Evaluation_portal/pull/19) (draft; targets `fix/backend-image-scan`)
**Latest successful push CI:** [run 46184602757](https://github.com/GokulJayandan/Evaluation_portal/actions/runs/46184602757) (all four jobs passed on report-only revision `b982fd0`)
**Draft PR validation:** [run 46184608143](https://github.com/GokulJayandan/Evaluation_portal/actions/runs/46184608143) (all four jobs and SBOM upload passed)

## Release gate summary

| Area | Status | Evidence / remaining work |
| --- | --- | --- |
| Branch protection | **PASS** | GitHub API verification: `main` requires PRs, one approving review, current checks (`backend`, `frontend`, `security`, `containers`), stale-review dismissal, admin enforcement, and linear history. Force pushes and deletion are disabled. |
| Branch review | **BLOCKED** | PR #18 is open at `5fc7b3e` and still requires an independent approval. PR #19 is a draft stacked on it for this audit. Neither was merged; `main` remains `32c07fc`. |
| Hosted backend tests | **PASS** | Run 46184602757: 15 tests passed, including PostgreSQL migration/transaction/authorization/query-count coverage and Redis connectivity, using hosted Linux service containers. |
| Hosted frontend verification | **PASS** | Run 46184602757: 3 frontend tests passed; typecheck includes Playwright specs; lint, production build, and `npm audit` passed. The local Windows Vitest runner remains blocked by esbuild access denial; hosted Linux passed. |
| Security scans | **PASS** | Run 46184602757: full-history Gitleaks, `pip-audit`, Semgrep, and Trivy filesystem scan passed. Local Gitleaks history/worktree scans also passed. |
| Container scans and SBOM | **PASS** | Run 46184602757 built and scanned backend, frontend, PostgreSQL, and Redis images at configured HIGH/CRITICAL gates. The SBOM artifact uploaded successfully. |
| Staging configuration | **PASS — prepared** | [Staging runbook](STAGING_DEPLOYMENT.md), synthetic seeder, E2E suite, k6 profiles, passive ZAP workflow, and audit/checklist documents are committed on the audit branch. |
| Staging deployment | **BLOCKED** | No Vercel/Render account connection, staging database/cache, approved staging hostname, or deployment authorization is available. No URL or DNS target has been invented. No production/`4c.in` deployment occurred. |
| Playwright browser acceptance | **NOT RUN / BLOCKED** | Test discovery and E2E TypeScript checks passed. Browser workflows need the actual staging URL and synthetic admin credentials; no application services are running locally. |
| Staging load tests | **NOT RUN / BLOCKED** | No authorized staging target, monitoring access, or load-test window. No P95/P99, throughput, resource, or failure measurements are claimed. Never test against production. |
| Operational/recovery audit | **BLOCKED** | Managed database backups and restore, monitoring/alerts, deployed authorization/isolation behavior, and staged export verification need provider access and evidence. |
| Production release | **NOT APPROVED** | Production deployment is explicitly out of scope without a separate explicit approval. Outstanding product and operational release gates remain. |

## CI and change evidence

Audit commit `72a92f8` passed all four jobs in push run `46183001951`; the later report-only revision `b982fd0` also passed all four jobs in push run `46184602757` and draft PR run `46184608143`, with SBOMs uploaded. The first run, `46182740050`, exposed that Vitest discovered the Playwright spec; the follow-up commit excludes `e2e/**`, and subsequent hosted frontend jobs passed. The audit branch remains separate. PR #19 is a draft stacked on PR #18, which still awaits independent review; `main` remains `32c07fc`.

The branch work does not change repository visibility or overwrite existing history. GitHub branch protection makes an approving review mandatory before merge; do not bypass that gate. The successful checks apply to audit head `72a92f8`. Recheck PR status and the merge commit after an independent review is recorded.

## Local verification and limits

- Backend: Ruff passed; 13 unit tests passed and one PostgreSQL integration module was skipped locally because PostgreSQL/Redis were not running. Hosted CI ran all 15 tests with PostgreSQL and Redis and passed.
- Frontend: TypeScript checks (including E2E), ESLint, production build, and `npm audit` passed. The local Vitest process hit Windows esbuild access denied; hosted Linux ran all 3 tests successfully.
- Dependencies and security: local npm audit reported zero findings. Local pip-audit queried direct pinned requirements only; hosted `pip-audit` resolved and checked dependencies. Local Gitleaks history/worktree scans passed; hosted secret, Semgrep, filesystem, and image scans passed.
- Performance/E2E: k6 v2.4.0 installed and script inspection passed; Playwright suite discovered and typechecked. No live browser or performance workload was run without an actual staging target and synthetic accounts.

## Staging architecture and cost planning

See [STAGING_DEPLOYMENT.md](STAGING_DEPLOYMENT.md) for the detailed, provider-neutral configuration. The application currently has no checked-in Render or Vercel project declaration. No external account or DNS record has been modified.

Indicative published list-price planning only (not a quote or invoice): a small Render web service at $7/month, PostgreSQL 1 GB at $19/month, and 256 MB Key Value at $10/month total about **$36/month**, before taxes and usage ([Render pricing](https://render.com/pricing)). Vercel Pro currently lists a $20/month developer seat with included usage credit; this yields an illustrative **$56/month** combined baseline before overages, backups, bandwidth, taxes, and any load-test capacity ([Vercel pricing](https://vercel.com/pricing)). Confirm current terms, region, and eligibility in the accounts before provisioning. This modest configuration does not imply capacity for 1,000 virtual users.

## Remaining blockers and decisions

1. An independent authorized reviewer must approve PR #18. PR #19 is stacked on its source branch and must be reviewed after #18 is merged. Verify main-branch CI after merge.
2. The owner must connect or authorize Vercel and Render accounts for staging-only resources, choose region/budget, and provide an approved staging domain if a stable custom hostname is required. Enter secrets directly into provider secret stores, never chat or Git.
3. Obtain actual provider-generated service URLs, create separate database migration/runtime roles, configure private PostgreSQL and cache access, set exact CORS origins and secure cookie behavior, and run migrations.
4. Create synthetic accounts/data, execute the complete Playwright matrix and verify results, authorization boundaries, session behavior, event locking, exports, mobile layout, and error conditions.
5. Enable monitoring before progressively running Locust and k6 against staging at 50, 100, 250, 500, then 1,000 virtual users. Record latency percentiles, throughput, errors, CPU/memory, database connections, cache health, and transaction integrity for each step; stop on instability.
6. Demonstrate backup restoration, review monitoring/alerting, database integrity, audit logging, security findings, and operational runbooks before a separate production decision.
7. Resolve remaining product policies in the earlier readiness review, including scoring tie policy, criteria changes after scoring begins, data retention/deletion, and recovery objectives.

## Production deployment checklist

- [ ] PR reviewed, merged, and required CI green on the resulting `main` commit.
- [ ] Product policies, data retention, owners, support process, RPO/RTO, and rollback plan approved.
- [ ] Separate production cloud accounts/resources, least-privilege database roles, unique production secrets, and secret rotation plan established.
- [ ] Production domain/DNS and TLS explicitly approved; exact CORS and secure cookie behavior verified.
- [ ] Migrations, backup/restore, monitoring, alerting, access control, audit trail, exports, and incident response validated.
- [ ] Staging Playwright and authorized load tests pass with recorded evidence and accepted capacity limits.
- [ ] Security review findings triaged and accepted; no unresolved critical/high issues.
- [ ] Explicit owner approval for a production deployment.

No production deployment has been made. No capacity or production-readiness claim should be inferred from CI alone.

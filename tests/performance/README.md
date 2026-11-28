# k6 performance test runbook

The suite exercises discovered routes from `backend/app/main.py`. It models login, event/team/criteria reads, evaluator history, draft updates, submissions, idempotent replay, and an administrator leaderboard request. The same-team concurrency profile distributes one target team across unique synthetic evaluators.

## Safety and prerequisites

1. Use only an owner-approved isolated staging URL or local test environment. Never production or an unapproved third-party system.
2. Configure `PERF_BASE_URL` from the actual provider/local server, `PERF_TARGET_APPROVED=staging`, and UUIDs from the dedicated synthetic test environment. The scripts reject `4c.in`, `.invalid`, placeholder URLs, and unapproved HTTP. HTTP localhost is allowed only with `PERF_ALLOW_LOCAL=yes`.
3. Create a dedicated PostgreSQL database with `_test` in its database name, migrate it, then run the seed command documented below. The seeder requires `APP_ENVIRONMENT=test` and explicit confirmations. It creates an ACL-restricted credential file under ignored `.tools/`; never commit or upload that file.
4. Set `PERF_USERS_FILE` to the credential manifest. k6 uses evaluator accounts from its `accounts` object. Provision the first three role-isolation evaluators on all three test events; all other load cohorts belong to the first open test event.
5. Set `EVENT_ID`, `TEAM_ID`, and `MAX_VUS`. Smoke test additionally needs `ADMIN_IDENTIFIER` and `ADMIN_PASSWORD`; if admin TOTP is enabled, provide a current `ADMIN_OTP` just for that smoke invocation. Do not put credentials on command lines or in tracked `.env` files.
6. Set up monitoring first. Measure API, DB, cache, CPU, memory, connections, and failed transactions. The script reports HTTP metrics; it does not itself collect host/provider resource telemetry.

## Synthetic seed

From PowerShell, using the bundled full Python runtime when available:

```powershell
$env:APP_ENVIRONMENT = 'test'
$env:APP_DATABASE_URL = 'postgresql+asyncpg://test_user:password@127.0.0.1:5432/hackathon_test'
$env:PERF_SEED_CONFIRM = 'I_CONFIRM_THIS_IS_AN_ISOLATED_TEST_DATABASE'
& '.tools/python-full/python.exe' -m app.seed_performance --namespace local
```

Run from `backend/` after `alembic upgrade head`. Replace the sample URL with a private test-only secret-store value. The command creates one administrator, 378 evaluators (3 role-isolation and 25/50/100/200 cohorts), three events with different rubrics/states, 30 teams, and 15 initial synthetic evaluations. Passwords are random and written only to the private credential manifest; output prints counts/path, never the passwords.

Safe reset is destructive to all application rows in the dedicated database and requires both `--reset-test-database` and `PERF_SEED_RESET_CONFIRM=RESET_hackathon_test` (substitute the exact database name). Recheck the database name before running. Never point this command at staging with non-test naming or production.

## Profiles

Install k6 from Grafana's [official Windows instructions](https://grafana.com/docs/k6/latest/set-up/install-k6/) or use the hosted Linux runner. The scripts are:

- `smoke-test.js`: two users for 30 seconds; health, login, events, teams, criteria, draft/save/submit/idempotent replay and admin leaderboard. Set `PERF_SMOKE_WRITE=no` for read-only mode.
- `load-test.js`: gradual 5, 10, 25, 50, then `MAX_VUS` (100 default); plateau and ramp-down.
- `stress-test.js`: gradual ramp through 10, 25, 50, 100, then `MAX_VUS` (200 default); optional only after earlier tests.
- `spike-test.js`: read-only login and list spike 1→50→1→100 VUs.
- `soak-test.js`: 25 VUs for 30 minutes by default; override `SOAK_DURATION` only with an approved window.
- `scoring-concurrency-test.js`: one write iteration from each of `MAX_VUS` unique evaluators to the same team.

Use a unique disposable event/team for each write-heavy run. Record JSON and summary with the repository commit, infrastructure, dataset, date, VU count, duration, RPS, p50/p95/p99, error rate, provider CPU/memory, DB connections, pool waits, query timings, cache health and transaction reconciliation. Default thresholds are provisional: HTTP error rate <1%, p95 <1 second and p99 <2 seconds. A failing threshold is a failed run; do not change it simply to produce a pass.

Example:

```powershell
k6 run tests/performance/smoke-test.js
$env:MAX_VUS = '25'
k6 run --summary-export .tools/load-results/load-25.json tests/performance/load-test.js
k6 run --summary-export .tools/load-results/concurrency-25.json tests/performance/scoring-concurrency-test.js
```

Progression: smoke, 5/10, 25, 50, 100, then optional 200. Review health and reconcile evaluation rows, revisions, idempotency behavior and leaderboard before increasing load. Stop on errors above threshold, latency cliffs, DB pool saturation, failing transactions, or resource instability. No 250–1,000 user testing is authorized or included in this suite.

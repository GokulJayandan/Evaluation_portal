# Load testing

## Workload profiles

Use an isolated staging event and synthetic evaluators/teams. Profiles should model evaluator logins, event/team reads, evaluation drafts, submissions, duplicate idempotent retries, concurrent submissions for one team, dashboard/leaderboard reads, and bounded XLSX export. Run independent profiles at 50, 100, and 500 evaluators with a short spike. Do not run destructive or write-heavy load against production.

Record the commit, container sizes, DB/Redis sizes, dataset, evaluator count, request mix, ramp-up, duration, client location, RPS, P50/P95/P99, error and timeout rates, API CPU/memory, database CPU/connections/pool waits, slow queries, and lock waits. After each run, reconcile submissions, revisions, idempotency keys, event totals, and leaderboard aggregates against the synthetic input.

Initial objectives from the plan are read P95 below 500 ms, submission P95 below 1 s, and fewer than 1% errors for the declared workload. Treat these as targets, not guarantees. A profile is accepted only with the recorded infrastructure and integrity checks.

## Running Locust

The pinned test-only dependency in `requirements-load.txt` is optional. Its dependencies were audited locally with pip-audit and no known advisories were reported. Set `BASE_URL` and a test evaluator's `EVALUATOR_EMAIL` / `EVALUATOR_PASSWORD`. The evaluator must be assigned to an event with active evaluations. Start conservatively and increase users only after validating the generated dataset and rate limits.

```powershell
python -m pip install -r requirements-load.txt
$env:BASE_URL='https://staging.example.invalid'
$env:EVALUATOR_EMAIL='load-evaluator@example.invalid'
$env:EVALUATOR_PASSWORD='provided-through-a-secret-store'
locust -f loadtests/locustfile.py --headless -u 50 -r 5 -t 3m --csv=results/locust-50
```

This repo does not include real staging accounts or run evidence. Do not interpret local unit/integration tests as 50/100/500-user measurements. Run progressively (50, then 100, then 500) only after reviewing the previous run's error and DB integrity results.

## Portable asyncio workload

`loadtests/async_workload.py` provides the same basic login/read/draft/submit path using `asyncio` and the already-installed `httpx` dependency. It avoids Locust's native extension. Set `LOAD_USERS_FILE` to a protected JSON file containing a list of unique synthetic evaluator credentials (`identifier` and `password` fields), plus `EVENT_ID` and `TEAM_ID`. The event must be active, scoring open, and all accounts must be active members. Each evaluator creates one synthetic draft and submission for the chosen team.

```powershell
$env:BASE_URL='https://staging.example.invalid'
$env:LOAD_USERS_FILE='.tools/load-users.json'
$env:EVENT_ID='staging-event-uuid'
$env:TEAM_ID='staging-team-uuid'
& '.tools/python-embed/python.exe' loadtests/async_workload.py --users 50 --ramp-seconds 30
```

The JSON timing report defaults to `.tools/load-results/async-workload.json` and records per-route mean/P50/P95/P99, throughput, and HTTP failures. Use separate credentials and a disposable event for each profile. Reconcile saved and submitted evaluations against the test account list after each run. Do not run this workload against production.

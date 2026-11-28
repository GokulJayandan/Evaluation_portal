# Performance test report

**Overall status: NOT RUN against staging; supported throughput and simultaneous-user capacity are UNKNOWN.** This report contains no measured application capacity claim.

## Test environment

| Field | Value |
| --- | --- |
| Application commit | `72a92f8` (`audit/predeploy-perf-security`); hosted backend and container verification passed in run 46183001951. |
| Test date | 2026-11-29 audit preparation; no live load run performed. |
| Target | None. No approved staging URL is configured. |
| Infrastructure size | NOT RUN / unavailable. No provider services connected. |
| Dataset | Synthetic seed command prepared; not run because no isolated PostgreSQL application is listening. |
| Tool | k6 v2.4.0 downloaded and checksum-verified; `k6 inspect` passed for all seven JavaScript files. No workload was run. |

## Results

| Profile | VUs | Duration | RPS | P50 | P95 | P99 | Error rate | CPU/memory/DB/Redis | Status |
| --- | ---: | --- | ---: | ---: | ---: | ---: | --- | --- | --- |
| Smoke | 1–2 | 30 seconds | — | — | — | — | — | — | NOT RUN (no target) |
| Gradual load | 5, 10, 25, 50, 100; 200 optional | 12 minutes default | — | — | — | — | — | — | NOT RUN (no target) |
| Spike | 1 to 50/100 | about 8 minutes | — | — | — | — | — | — | NOT RUN (no target) |
| Soak | 25 default | 30 minutes default | — | — | — | — | — | — | NOT RUN (no target) |
| Same-team score concurrency | 25 default, unique evaluators | one submission per VU | — | — | — | — | — | — | NOT RUN (no target) |

## Static/query findings

- The original leaderboard requested evaluations and then sums separately inside each team/evaluation loop. Admin results then issued per-team/per-evaluator/per-evaluation queries. Evaluator history separately loaded scores for each evaluation.
- This branch replaces those loops with grouped aggregate and batched reads and adds SQL statement-count assertions against a 30-team integration fixture. Performance before/after milliseconds and resource measurements remain **NOT RUN** pending hosted test results and a declared database size.
- Evaluation writes acquire an event-level row lock and database trigger locks event before score writes. This intentionally serializes submissions within one event while preserving a strong event-lock boundary. Throughput impact is unknown until isolated staging measurements.
- The API configures 10 pooled + 5 overflow database connections per process. A safe deployment worker count cannot be determined until the provider PostgreSQL connection limit is known.
- Redis is wired in Compose and CI but has no application code path; no Redis latency or cache benefit is claimed.

## Run conditions and stop criteria

Follow [the performance runbook](../tests/performance/README.md). Run only against an owner-approved isolated staging target with synthetic accounts/data, resource monitoring, and database verification. Stop if API/DB/cache health degrades, errors cross the configured threshold, latency rises sharply, the database connection pool saturates, transactions fail, or staging becomes unstable. Do not load-test production or a third-party host.

## Capacity conclusion

The highest successfully tested concurrent-user level is **NONE**. No capacity ceiling or production capacity is known. CI, unit tests, and static query review do not establish concurrent-user capacity.

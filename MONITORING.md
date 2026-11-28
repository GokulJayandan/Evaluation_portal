# Monitoring and operations

## Status

No monitoring vendor, error-reporting service, alert destination, or production environment is configured. The application exposes `/health/live` and `/health/ready` and emits structured request-completion logs. These endpoints do not establish external monitoring.

## Signals to collect

- API availability, route latency, response class, request ID, and error rate.
- PostgreSQL connection-pool usage, connection failures, lock waits, slow queries, and transaction rollbacks.
- Redis availability and authentication throttling behavior.
- Login failures, evaluation submission failures, event lock conflicts, export failures, and audit-write failures.
- CPU, memory, restart count, backup completion, and restore test age.

Never log passwords, session cookies, OTP values, database URLs, or complete authentication payloads. Restrict event and evaluator identifiers in telemetry to the minimum required for incident response.

## Initial alert targets

Set provider-specific thresholds after a staging baseline is measured. Suggested starting signals are sustained 5xx rate above 1% for five minutes, readiness failure for two minutes, database pool saturation above 80% for five minutes, repeated migration or backup failures, and a sharp rise in failed score submissions. These are proposals, not active alerts or measured service objectives.

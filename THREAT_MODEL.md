# Threat Model

The detailed asset, trust-boundary, attack, mitigation, and verification table is in [security-threat-model.md](security-threat-model.md). Key trust boundaries are the browser/API, API/PostgreSQL, optional Redis, hosting proxy, CI pipeline, and exports/backups.

Security invariants: session-derived role; active event membership; event-scoped composite foreign keys; evaluator-owned score visibility; atomic row-locked scoring and locking; immutable criteria and revisions; decimal-safe bounds; idempotent retries; and one transaction for scores, revision, and audit. Application append-only triggers and restricted roles are not tamper-proof against a database superuser.

Unverified risks include external topology/CORS behavior, production secret management and MFA enforcement, scan findings, managed-provider configuration, real traffic capacity, and recovery time under a production-sized dataset.

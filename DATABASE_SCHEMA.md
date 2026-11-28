# Database Schema

Canonical table design, keys, constraints, indexes, and policy notes: [database-schema.md](database-schema.md).

Alembic revisions currently define:

- `0001_initial`: users and roles, evaluator profiles, sessions, MFA credentials, login limits, events, memberships, teams/members, criteria versions/criteria, evaluations/scores/revisions, audit records, and idempotency.
- `0002_guards`: case-insensitive event team-name uniqueness; immutability guards for published criteria; DB score bound/precision enforcement (initial revision); DB event-window/membership lock guard for score mutations.

The runtime DB role receives application DML and sequence privileges, not schema ownership. Use a separate migration credential in managed environments. Audit/revision triggers prevent ordinary updates/deletes; they do not protect against a database superuser. Do not downgrade over data; use forward migrations and verified backups.

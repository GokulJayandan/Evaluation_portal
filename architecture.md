# Architecture

The application is a modular monolith with a Next.js browser client, a versioned FastAPI API, PostgreSQL, optional Redis, and Alembic migrations. The detailed design and domain decisions live in [architecture.md](architecture.md); the relational constraints are in [database-schema.md](database-schema.md), and the route contracts are in [api-specification.md](api-specification.md).

The frontend has role-specific navigation and forms. It holds no authority: sessions, roles, membership, locks, score validation, aggregation, and audit are enforced in the API and PostgreSQL. Browser sessions use HttpOnly cookies plus a CSRF token held in JavaScript memory; the token can be rotated via the authenticated CSRF endpoint after a page reload. No auth token is stored in localStorage.

Score writes acquire a PostgreSQL event row lock, recheck event/membership/team/rubric state, validate the complete score set using `Decimal`, replace the current score set, append an immutable revision, record idempotency, and write audit data in one transaction. Database triggers also enforce score bounds, decimal precision, immutable published criteria, append-only history, and the open event write window. The same row lock serializes an administrator lock with a score mutation.

Evaluations are unique per `(event,evaluator,team)`. Evaluators may review any event team, but evaluator routes expose only their own scores and comments. Admin results aggregate valid submitted evaluations and are explicitly role-gated. Equal averages share a rank. Criteria are frozen after the first evaluation record to prevent mixed-scale averages; changing an active event's rubric after judging starts requires a new event.

Hosting options and risks are documented in [DEPLOYMENT.md](DEPLOYMENT.md). Production release gates are tracked in [PRODUCTION_READINESS_REPORT.md](PRODUCTION_READINESS_REPORT.md).

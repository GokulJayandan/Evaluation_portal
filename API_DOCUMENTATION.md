# API Documentation

The complete design-level request/response contract and authorization matrix are in [api-specification.md](api-specification.md). FastAPI exposes generated OpenAPI at `/openapi.json` and Swagger UI at `/docs` in non-production environments; API docs are disabled in production by default.

Base path: `/api/v1`. JSON errors use `application/problem+json`; scores serialize as decimal strings. Cookie-authenticated mutations require `X-CSRF-Token`. Evaluation save/submit requires an `Idempotency-Key`; edits require `expected_revision`.

Implemented route groups include authentication/session/MFA, event lifecycle and evaluation locking, team CRUD/archive/import, evaluator provisioning/membership/reset/deactivation, immutable criteria versions, evaluator-owned evaluation save/submit/history, admin leaderboard/results/audit/XLSX export, dashboards, and health/readiness. Run the API and inspect its OpenAPI for the exact schemas for the current build.

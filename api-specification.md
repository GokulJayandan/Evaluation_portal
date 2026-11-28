# API Specification (Proposed)

Base path `/api/v1`. JSON over HTTPS; XLSX endpoints are explicit binary responses. OpenAPI is generated from FastAPI schemas. All list endpoints are paginated; default `limit=50`, maximum `limit=200`, opaque cursor or stable `(created_at,id)` pagination. Timestamps are ISO 8601 UTC. Scores serialize as decimal strings to avoid client floating-point loss.

## Conventions

- Session-cookie authentication; mutating requests require `X-CSRF-Token` and valid `Origin`.
- Responses use resource-specific JSON with stable IDs. Errors use `application/problem+json` shape: `{ "type": "about:blank", "title": "Conflict", "status": 409, "code": "stale_evaluation", "detail": "...", "request_id": "..." }`. Do not expose stack traces or internal SQL.
- `401` unauthenticated; `403` role/permission denied; `404` may be used for inaccessible resources to avoid enumeration; `409` stale version, duplicate state, lock or idempotency conflict; `422` schema/business validation; `429` throttled; `503` dependency unavailable.
- Admin routes require admin role. Evaluator routes require evaluator role plus active membership for the event. Every nested resource is checked against its event. Never accept role or evaluator identity as authority from request body.
- Writes include a request correlation ID (server can create one) and idempotency key for create/submit operations. `If-Match` or body `expected_revision` is required for evaluation edits.

## Authentication and account lifecycle

| Method / path | Access | Behavior |
| --- | --- | --- |
| `POST /auth/login` | Public, throttled | `{identifier,password}`; generic failure; rotate server session and issue CSRF token. Enforce MFA challenge for admins before establishing privileged session. |
| `POST /auth/logout` | Authenticated | Revoke current session; clear cookie. |
| `GET /auth/me` | Authenticated | Current user ID, role, display name, evaluator code if applicable, password-change requirement; never return hash/session details. |
| `POST /auth/change-password` | Authenticated | Current password plus new password; rotate/revoke other sessions; clear forced-change flag. |
| `POST /auth/mfa/challenge` | Admin pre-auth flow | Complete configured TOTP/WebAuthn challenge; generic bounded attempts. Exact MFA method selected in implementation design review. |

Admin provisioning is a management command, not an HTTP registration route. Password reset by admin is under evaluator administration and returns a one-time temporary credential only in the successful response; mark response `Cache-Control: no-store`, audit issuance, and never include it in logs.

## Events and memberships

| Method / path | Access | Behavior |
| --- | --- | --- |
| `GET /events` | Admin: all; evaluator: assigned | Paginated event summaries filtered by caller's visibility. |
| `GET /events/{event_id}` | Admin or member | Event details with state; no other evaluators' data. |
| `POST /admin/events` | Admin | Create event (`name`, description, dates, policy); returns `201`. |
| `PATCH /admin/events/{event_id}` | Admin | Update allowed metadata; state transitions validated and audited. |
| `POST /admin/events/{event_id}/activate` | Admin | Activate event. |
| `POST /admin/events/{event_id}/open-evaluations` | Admin | Open within event state; require active criteria version. |
| `POST /admin/events/{event_id}/close-evaluations` | Admin | Close evaluation window. |
| `POST /admin/events/{event_id}/lock` | Admin | Transactionally lock via event row lock; audit. |
| `POST /admin/events/{event_id}/unlock` | Admin | Explicit audited unlock. |
| `POST /admin/events/{event_id}/archive` | Admin | Archive without deleting history. |
| `PUT /admin/events/{event_id}/members/{evaluator_id}` | Admin | Grant/reactivate membership; audit. |
| `DELETE /admin/events/{event_id}/members/{evaluator_id}` | Admin | Revoke membership (soft state); preserve historical evaluations. |

## Teams and import

| Method / path | Access | Behavior |
| --- | --- | --- |
| `GET /events/{event_id}/teams` | Admin or active event member | Paginated event teams; evaluator sees teams regardless of previous assignment. Include only caller's own evaluation status. |
| `GET /events/{event_id}/teams/{team_id}` | Admin or active event member | Team/project details, safe member metadata, and evaluator's own status only. |
| `POST /admin/events/{event_id}/teams` | Admin | Create team; unique event code/name policy; `201`. |
| `PATCH /admin/events/{event_id}/teams/{team_id}` | Admin | Update and audit. |
| `POST /admin/events/{event_id}/teams/import` | Admin | Multipart `.xlsx`; bounded file size/rows; preview/validate then explicit commit; report row errors; idempotent import batch ID. |
| `POST /admin/events/{event_id}/teams/{team_id}/archive` | Admin | Archive only when policy permits; never cascade-delete evaluations. |

## Evaluators (admin)

| Method / path | Access | Behavior |
| --- | --- | --- |
| `GET /admin/evaluators` | Admin | Paginated accounts/status/activity summary, no password hashes or secrets. |
| `POST /admin/evaluators` | Admin | Create evaluator with a unique sign-in name and admin-set password (email optional), plus optional memberships; legacy email-only callers receive a one-time temporary passphrase; `201`, no-store. |
| `GET /admin/evaluators/{evaluator_id}` | Admin | Profile/status and authorized event activity. |
| `POST /admin/evaluators/{evaluator_id}/reset-credential` | Admin | Revoke sessions, rotate temporary credential and expiry; one-time no-store response; audit. |
| `POST /admin/evaluators/{evaluator_id}/deactivate` | Admin | Deactivate account, revoke sessions and block writes. |
| `POST /admin/evaluators/{evaluator_id}/reactivate` | Admin | Reactivate, without restoring revoked memberships automatically. |
| `POST /admin/evaluators/{evaluator_id}/revoke-sessions` | Admin | Revoke all active sessions. |

## Criteria versions

| Method / path | Access | Behavior |
| --- | --- | --- |
| `GET /events/{event_id}/criteria` | Admin or member | Current active published criteria version only. |
| `GET /admin/events/{event_id}/criteria-versions` | Admin | List versions and publication state. |
| `POST /admin/events/{event_id}/criteria-versions` | Admin | Create draft version (copy current by default, explicit behavior). |
| `PUT /admin/events/{event_id}/criteria-versions/{version_id}/criteria` | Admin | Replace draft criteria set atomically; validate precision, positive maxima, uniqueness/order. |
| `POST /admin/events/{event_id}/criteria-versions/{version_id}/publish` | Admin | Validate and activate immutable version; define transition policy for existing drafts before enabling this operation. |

No endpoint mutates a published criterion in place. Past evaluation totals remain tied to the criterion version used.

## Evaluations

`POST /events/{event_id}/evaluations` creates or retrieves the caller's unique evaluation lifecycle record for a team. Body: `{ "team_id": "...", "criteria_version_id": "...", "scores": [{"criterion_id":"...","score":"12.50","comment":"..."}], "expected_revision": 1 }`. `Idempotency-Key` required. Only draft save is allowed through this operation; unknown, disabled, missing-required or cross-event criteria are rejected.

| Method / path | Access | Behavior |
| --- | --- | --- |
| `GET /events/{event_id}/my-evaluations` | Active member | Paginated caller-owned evaluations only. |
| `GET /events/{event_id}/my-evaluations/{evaluation_id}` | Owner + active member | Caller’s scores/revisions; no other evaluator information. |
| `PUT /events/{event_id}/teams/{team_id}/my-evaluation` | Active member | Create/save draft idempotently; transactionally checks lock/window/membership/team/version. |
| `PATCH /events/{event_id}/my-evaluations/{evaluation_id}` | Owner + active member | Save draft or edit own submitted evaluation before lock; requires `If-Match: "revision-N"`; stale version returns `409`. Full score replacement semantics avoid ambiguous partial totals. |
| `POST /events/{event_id}/my-evaluations/{evaluation_id}/submit` | Owner + active member | Requires complete valid score set, idempotency key and expected revision; creates submitted snapshot and audit atomically. |

Evaluation responses include current revision and own status. Evaluator endpoints never include other evaluators' marks, comments, IDs, aggregate leaderboard, or audit entries. A locked event blocks draft writes, submission, and submitted edits.

## Results, audit, and export

| Method / path | Access | Behavior |
| --- | --- | --- |
| `GET /admin/events/{event_id}/results` | Admin | Paginated team aggregates and criterion averages; `as_of`/snapshot semantics documented. |
| `GET /admin/events/{event_id}/leaderboard` | Admin | Submitted valid evaluations only; decimal averages, count, shared rank for ties until explicit tie rule. `updated_at`/ETag for polling. |
| `GET /admin/events/{event_id}/teams/{team_id}/evaluations` | Admin | Individual evaluator submissions/revisions and criteria-version detail. |
| `GET /admin/events/{event_id}/audit-logs` | Admin | Paginated append-only audit records, filters and bounded date range. |
| `POST /admin/events/{event_id}/exports` | Admin | Create bounded export job or stream small export; idempotency and audited request. |
| `GET /admin/exports/{export_id}` | Admin owner | Download generated `.xlsx`; short-lived access, correct content type, no-store. |

XLSX contains event metadata, leaderboard, criterion marks/averages, evaluation counts/status and individual scores as authorized. Escape spreadsheet formula-leading user text (`=`, `+`, `-`, `@`, control prefixes); do not export credential/session data.

## Health and operations

`GET /health/live` reports process liveness. `GET /health/ready` checks database and required dependencies without returning secrets or dependency details. Metrics are private to the deployment/monitoring network. OpenAPI is disabled or access-controlled in production according to deployment policy.

## API contract tests

Every route gets schema, status, access, pagination, and error-shape tests. Sensitive routes require negative tests for anonymous access, wrong role, unassigned event, cross-event IDs, disabled account, lock race, evaluator ownership, CSRF, stale revisions, idempotency replay/mismatch, and validation boundaries. Generated OpenAPI compatibility is checked in CI after implementation begins.

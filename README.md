# Evalu8 â€” Hackathon Evaluation Platform

Multi-event hackathon judging with separate administrator and evaluator portals, a FastAPI API, PostgreSQL score storage, criteria versioning, audit history, and Excel results export.

## Current status

This repository now has an implemented local application and test suite. It is **not certified production-ready**: no external staging environment, ZAP scan, authorized 50/100/500-user load run, managed backup restore, or production DNS/deployment has been performed. See [PRODUCTION_READINESS_REPORT.md](PRODUCTION_READINESS_REPORT.md) for evidence and open release gates.

## Local development with Docker Compose

1. Install Docker Desktop with the WSL 2 backend, then copy `.env.example` to `.env` and replace every placeholder with unique local-only values. Use URL-safe characters for database passwords.
2. Start the stack:

   ```powershell
   docker compose up --build
   ```

3. In another terminal, provision the first administrator (there is no public admin registration route):

   ```powershell
   docker compose exec api python -m app.provision_admin
   ```

4. Open `http://localhost:3000`, sign in as the administrator, then use **Security** to enroll an authenticator. The API is available at `http://localhost:8000`; local OpenAPI UI is at `/docs`.
5. For production configuration, require admin MFA and secure cookies. The application refuses production startup with placeholder secrets or without these settings.

PostgreSQL and Redis ports bind to loopback only in Compose. PostgreSQL is authoritative; Redis supports optional infrastructure and is not used to store scores. Local Compose's DB bootstrap separates migration and runtime roles. The API container applies Alembic migrations at startup using the migration role, then serves requests with the restricted runtime role.

## Run checks with an installed Python and Node

```powershell
cd backend
python -m pip install -r requirements.txt
python -m ruff check app tests alembic
python -m pytest -q
```

For PostgreSQL integration tests, set `APP_DATABASE_URL` to an isolated database with the schema migrated and `RUN_DB_INTEGRATION=1`, then run `python -m pytest -q`. Never point the integration suite at production data.

```powershell
cd frontend
npm ci
npm run typecheck
npm run lint
npm test -- --run
npm run build
```

`backend/tests/test_postgres_flow.py` validates evaluator separation, concurrent scoring, idempotency replay/mismatch, decimal totals, result access, event locking, and database-level score guards.

## Architecture and operations

- [Architecture](ARCHITECTURE.md), [database schema](DATABASE_SCHEMA.md), [API documentation](API_DOCUMENTATION.md)
- [Security controls](SECURITY.md), [threat model](THREAT_MODEL.md)
- [Testing report](TESTING_REPORT.md), [load testing](LOAD_TESTING.md)
- [Deployment](DEPLOYMENT.md), [backup and recovery](BACKUP_RECOVERY.md), [production readiness](PRODUCTION_READINESS_REPORT.md)
- [Development checklist](DEVELOPMENT_CHECKLIST.md)

No real event or evaluator data is seeded by default. Use the management command for the initial admin and the admin portal for evaluator/event data.


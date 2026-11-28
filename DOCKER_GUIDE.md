# Docker guide

## Local Compose

Install Docker Desktop or another Docker Compose v2 runtime. This workspace has no Docker runtime, so Compose startup, persistence, and restart behavior have not been verified locally.

```powershell
Copy-Item .env.example .env
# Replace every `replace-with-...` value with an independent generated secret.
docker compose config
docker compose up --build -d
docker compose ps
docker compose logs --tail 100 api web db redis
docker compose down
```

The database and Redis use named volumes. `docker compose down` keeps them; `docker compose down -v` deletes their data and must only be used for disposable local data. The database initialization script requires the three PostgreSQL passwords from the environment. The API applies Alembic migrations before starting and waits for database and Redis health checks.

After startup, verify `http://localhost:8000/health/live`, `http://localhost:8000/health/ready`, and `http://localhost:3000`. Create the first administrator with `docker compose exec api python -m app.provision_admin`; do not reuse development credentials in staging or production.

## Images

The backend runtime runs as UID 10001 and the frontend runtime runs as the non-root Node user. Both Dockerfiles include health checks. Do not pass production secrets as build arguments or bake them into image layers. Build images from a reviewed commit and tag them with the commit SHA.

The GitHub Actions `containers` job builds and starts the full Compose stack, checks API and web readiness, verifies PostgreSQL and Redis health, restarts the API/web services, scans the API and frontend images with Trivy, and retains CycloneDX SBOMs for 14 days. A passing hosted job verifies its Linux runner only; it does not replace local Docker Desktop or managed staging verification.

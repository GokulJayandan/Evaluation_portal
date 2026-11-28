FROM postgres:19.0-bookworm
COPY backend/init-local-db.sh /docker-entrypoint-initdb.d/01-roles.sh
RUN chmod 0555 /docker-entrypoint-initdb.d/01-roles.sh
USER postgres
HEALTHCHECK --interval=30s --timeout=3s --start-period=20s --retries=3 CMD pg_isready -U "${POSTGRES_USER:-postgres}" -d "${POSTGRES_DB:-postgres}" || exit 1

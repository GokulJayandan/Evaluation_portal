#!/bin/sh
set -eu
: "${DB_APP_PASSWORD:?set DB_APP_PASSWORD in the local environment}"
: "${DB_MIGRATION_PASSWORD:?set DB_MIGRATION_PASSWORD in the local environment}"
psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --set=ON_ERROR_STOP=1 --set=app_password="$DB_APP_PASSWORD" --set=migration_password="$DB_MIGRATION_PASSWORD" <<'SQL'
CREATE ROLE hackathon_migrator LOGIN PASSWORD :'migration_password';
CREATE ROLE hackathon_app LOGIN PASSWORD :'app_password';
CREATE DATABASE hackathon OWNER hackathon_migrator;
GRANT CONNECT ON DATABASE hackathon TO hackathon_app;
SQL
psql --username "$POSTGRES_USER" --dbname hackathon --set=ON_ERROR_STOP=1 <<'SQL'
GRANT USAGE ON SCHEMA public TO hackathon_app;
ALTER DEFAULT PRIVILEGES FOR ROLE hackathon_migrator IN SCHEMA public GRANT SELECT,INSERT,UPDATE,DELETE ON TABLES TO hackathon_app;
ALTER DEFAULT PRIVILEGES FOR ROLE hackathon_migrator IN SCHEMA public GRANT USAGE,SELECT ON SEQUENCES TO hackathon_app;
SQL

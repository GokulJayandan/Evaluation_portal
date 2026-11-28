# Backup and recovery

PostgreSQL is the authoritative store for accounts, events, criteria, evaluations, revisions, audit records, and idempotency data. Redis is optional and can be rebuilt. Backups must be encrypted at rest and access-controlled outside the database host.

## Logical backup

Run with a protected `PGPASSFILE` or an interactive prompt; never put passwords on the command line or commit backup files:

```powershell
pg_dump --format=custom --no-owner --file="$env:BACKUP_DIR\hackathon-$(Get-Date -Format yyyyMMdd-HHmmss).dump" "$env:DATABASE_URL"
```

Retain a documented combination of frequent short-retention backups and longer archival backups that meets the event's approved RPO/RTO. Keep at least one encrypted copy in a separate failure domain. Monitor backup completion and available storage.

## Isolated restore drill

Restore into a newly created isolated database, never over the source:

```powershell
createdb --host $env:RESTORE_HOST --username $env:RESTORE_ADMIN $env:RESTORE_DATABASE
pg_restore --exit-on-error --no-owner --host $env:RESTORE_HOST --username $env:RESTORE_ADMIN --dbname $env:RESTORE_DATABASE $env:BACKUP_FILE
```

Verify `alembic_version`, row counts for core tables, sample event/evaluation relationships, score constraints, and API readiness using a test-only API configuration. Record the backup timestamp, restore start/end, recovered migration version, row counts, and measured elapsed time. Delete the isolated restore only after recording evidence and verifying its exact database name.

## Local evidence and production gap

The local development database was dumped to the ignored `.tools/backups/` directory in PostgreSQL custom format and restored into the isolated `hackathon_restore` database. The restored database reported revision `0003_lock_order`, 5 events, 8 evaluations, 8 score rows, and 72 audit rows. The local compressed dump was 67,741 bytes. A separate fresh database also migrated through `0003_lock_order`. This validates the local procedure against synthetic data only.

No production backup provider, encryption key management, retention policy, RPO/RTO, or managed restore drill has been configured or measured; complete these before claiming operational readiness. The local development dump contains test records and stays under ignored `.tools/`; do not use this practice for production backups.

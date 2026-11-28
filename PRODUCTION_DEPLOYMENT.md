# Production deployment preparation

## Current state

Production deployment is not approved or configured. Do not deploy to `4c.in`, migrate production data, or create live administrator accounts from this guide.

## Required decisions and setup

1. Select hosting topology and confirm frontend/API hostnames.
2. Approve data retention, tie handling, criteria-change policy, RPO, and RTO.
3. Create isolated production PostgreSQL and optional Redis services with TLS/private networking.
4. Configure unique production session and MFA encryption keys, admin MFA, secure cookies, exact CORS origins, and separate migration/runtime DB roles in the provider secret store.
5. Configure backups, restore ownership, alerting, error reporting, and provider-specific resource limits.
6. Pass staging acceptance, authorized security testing, load testing, and a restore drill.

## DNS and release

Add DNS records only after the selected host supplies exact targets. Verify HTTPS and the API's cookie/CORS/CSRF behavior using the chosen hostnames. Build immutable images from a tagged, reviewed commit, scan them, take a backup, run the migration as a one-off release task, deploy, and perform the smoke tests in `STAGING_DEPLOYMENT.md`.

Rollback application images independently. For data-bearing schema changes, use a reviewed forward migration or a tested restore; do not assume downgrade is safe. Production release still requires explicit owner approval.

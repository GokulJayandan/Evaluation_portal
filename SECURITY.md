# Security Controls

Threat analysis and verification scope: [security-threat-model.md](security-threat-model.md). Password and session handling, admin-only provisioning, TOTP MFA, CSRF, origin validation, shared PostgreSQL login throttling, strict role/event checks, DB-level score guards, criteria immutability, audit history, and spreadsheet formula neutralization are implemented in this workspace.

Production requires TLS, a secure cookie, admin MFA, unique high-entropy session/MFA encryption secrets, explicit CORS origins, a private database endpoint, and separate migration/runtime roles. Configure these through a secret manager or protected environment configuration, never source control. The local `.env.example` contains placeholders only. Do not log credentials or tokens. Reports and test fixtures use synthetic data.

The hosted CI run at commit `8d9dc6be10bd13b90c4c2009b9dcddc4ff360c0d` passed Gitleaks, npm audit, pip-audit, Semgrep, and Trivy filesystem scanning. Container-image scans, Schemathesis, and OWASP ZAP against authorized staging remain outstanding. See `TESTING_REPORT.md` and `PRODUCTION_READINESS_REPORT.md` for the evidence and remaining gates.

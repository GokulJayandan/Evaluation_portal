# Release checklist

| Gate | State | Evidence or remaining work |
| --- | --- | --- |
| GitHub source and secret scan | PASS | Public `main`; remote file hashes matched local Git tree; Gitleaks passed in CI. |
| Hosted CI | PASS | Backend, frontend, and security jobs passed in run [46155372096](https://github.com/GokulJayandan/Evaluation_portal/actions/runs/46155372096). |
| PostgreSQL migration and tests | PASS | Hosted migration and pytest steps passed; 8 tests passed locally against PostgreSQL. |
| Frontend tests/build/audit | PASS | Hosted `npm ci`, audit, typecheck, Vitest, lint, and build steps passed. |
| Security source/dependency scan | PASS | Gitleaks, pip-audit, Semgrep, Trivy filesystem scan, and npm audit passed in CI. |
| Docker runtime/Compose | BLOCKED | Docker is absent locally; CI does not yet build or run Compose or scan final images. |
| Branch protection/settings | BLOCKED | GitHub integration returned 403 for branch-protection read; verify through repository settings UI. |
| Dependabot PRs | NOT RUN | 16 update PRs are open and unmerged; review and test individually. |
| Staging/browser acceptance | BLOCKED | Hosting accounts, hostnames, separate database, and secrets are not connected. |
| Load/concurrency profiles | NOT RUN | No authorized staging target or measured 50–1,000 user profiles. |
| Backup/restore operations | BLOCKED | Local restore evidence exists; managed backup ownership and staging restore drill remain open. |
| Monitoring/alerting | BLOCKED | Recommendations documented; no external monitoring service is active. |
| Production domain `4c.in` | BLOCKED | DNS/TLS and deployment are not configured; no production deployment has been made. |

Overall status: **BLOCKED — staging, Docker/image verification, repository settings, operational decisions, and production access remain open.**

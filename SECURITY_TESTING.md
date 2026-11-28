# Security testing

## Automated checks

The hosted CI security job passed Gitleaks, pip-audit, Semgrep, and Trivy filesystem scanning on commit `8d9dc6be10bd13b90c4c2009b9dcddc4ff360c0d`. The frontend job passed `npm audit`. Run current checks again on the release commit because advisories change.

```powershell
gitleaks git --redact
python -m pip_audit -r backend/requirements.txt -r requirements-load.txt
semgrep scan --config auto --error
trivy fs --scanners vuln,misconfig,secret --severity HIGH,CRITICAL .
cd frontend; npm audit
```

Do not suppress a finding to make CI green. Record any accepted exception with owner, justification, scope, and expiry.

## Not yet completed

- Container-image vulnerability scan; current Trivy CI scans the filesystem.
- OWASP ZAP or equivalent dynamic test against an authorized staging URL.
- Schemathesis/property-based API testing.
- Independent penetration test and external security review.

Never run active scans against production without explicit authorization and a defined test window.

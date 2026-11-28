# GitHub setup

## Repository

- Repository: [GokulJayandan/Evaluation_portal](https://github.com/GokulJayandan/Evaluation_portal)
- Visibility: public, as requested by the owner.
- Default branch: `main`.
- CI workflow: `.github/workflows/ci.yml`.
- Dependency updates: `.github/dependabot.yml`, with weekly checks and a 7-day cooldown.

The initial project was published through the connected GitHub integration because direct Git transport is blocked in this workspace. The remote tree was checked against all 71 local file blob hashes. The GitHub history contains a README bootstrap commit followed by the project import and repair commits; the local history is separate. Use a fresh clone of this remote branch for future work until the histories are reconciled.

## Repository safeguards

The current CI workflow passes. Branch protection could not be verified: the connected GitHub integration returned HTTP 403 for the branch protection endpoint, and it does not expose a settings-write action. In GitHub, open **Settings → Rules → Rulesets** (or **Branches → Branch protection rules**) and configure `main` to require a pull request, require the `backend`, `frontend`, and `security` checks, disallow force pushes, and prevent deletion. Confirm the actual check names before saving.

Review **Settings → Code security and analysis** for Dependabot alerts, security updates, secret scanning, push protection, and code scanning. Do not mark these controls enabled until the page confirms them. Sixteen Dependabot update PRs were generated; none were automatically merged.

## Publishing changes

Use pull requests for changes after the repository is cloned. Do not force push. Require the CI checks to pass and review dependency updates before merging. Keep production secrets in the hosting provider's secret store, not repository variables unless a workflow specifically needs them.

# Evidence and Known Limitations

## Verification

- CR-03 focused suite: see the latest test count in [the run log](cr03-test-run.md).
- Full local suite: see the latest test count in [the run log](cr03-test-run.md); two dependency deprecation warnings remain.
- `python -m compileall -q src tests`: **PASS**.
- App seed and local Uvicorn health smoke check: **PASS** (`/health` returned `status=ok` and the expected submission contract).
- Direct `.\test.ps1` invocation is blocked by this machine's unsigned-script execution policy. The wrapper passed with `powershell -ExecutionPolicy Bypass -File .\test.ps1` (process-scoped bypass only), and the equivalent `python -m pytest -q` also passed; see the run log. No machine execution-policy change was made.
- PoC-01 (institutional identity-provider integration), PoC-02 (production document-storage/recovery reconstruction), and PoC-04 (notification worker failure/recovery) remain **NOT EXECUTED**. The app-level PoC-03 award/version/activation path has a synthetic local test, but real sponsor award evidence and production acceptance remain unverified.

## Known limitations

- Funded-project activation is gated by a latest synthetic AWARDED decision tied to the exact verified submitted version. Project deliverables have independent immutable PDF uploads/versions and version-scoped partner grants. The decision is coordinator-entered demo data, not sponsor evidence/integration.
- Partner identity and institution onboarding are synthetic demo fixtures. Production SSO, invitations, account lifecycle, and identity proofing are pending.
- The browser workspace exposes opportunity/review/project/closure/partner-sharing flows, but the application remains a local demonstration. Run it using the reproducible commands in README.md and exercise the interactive UI; automated API tests do not substitute for an evaluator's usability assessment.
- SQLite and local filesystem storage are demonstration adapters. PostgreSQL/object storage deployment, encryption/key management, backups, recovery, retention, reconciliation, and production operations remain pending.
- Uploads have basic PDF filename/header/end-marker checks and SHA-256 hashing; they do not parse PDFs or detect malware.
- The in-app notifications view aggregates proposal and project actions, but there is no scheduled reminder process or email/SMS delivery worker.
- Proposal-document access is audited in `partner_access_events`; project-file access is audited in `project_deliverable_access_events`. Retention, legal hold, and production audit-integrity policies remain open.
- Reviewer-approved business policies for proposal document requirements, conditional review routing, project closure/retention, and project activation/duration are not inferred from synthetic data. Academic routing currently uses explicit proposal flags/document-name heuristics.

## Evidence files

- [CR-03 automated and runtime verification log](cr03-test-run.md)
- [OWASP Top 10:2025 targeted review](owasp-top-10-review.md)

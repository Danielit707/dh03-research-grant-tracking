# Evidence and Known Limitations

## Verification

- CR-03 focused suite: **PASS**, 5 tests.
- Full local suite: **PASS**, 23 tests; two dependency deprecation warnings are recorded in [the run log](cr03-test-run.md).
- `python -m compileall -q src tests`: **PASS**.
- App seed and local Uvicorn health smoke check: **PASS** (`/health` returned `status=ok` and the expected submission contract).
- The PowerShell `test.ps1` invocation was blocked by this machine's unsigned-script execution policy. The same full suite passed through `python -m pytest -q`; see the run log. No machine execution-policy change was made.
- The four original architecture PoCs (identity-provider integration, production document storage, proposal-to-funded-project activation, and notification delivery reliability) remain **NOT EXECUTED**. CR-03 test results do not stand in for those production/architecture PoCs.

## Known limitations

- CR-03 shares existing proposal documents as deliverables. The application does not yet implement funded-project records or project-specific deliverables; partner routes expose no project data.
- Partner identity and institution onboarding are synthetic demo fixtures. Production SSO, invitations, account lifecycle, and identity proofing are pending.
- The browser UI supports E3 workflows but does not provide partner grant/revocation controls. CR-03 grants and revocations currently use the API.
- SQLite and local filesystem storage are demonstration adapters. PostgreSQL/object storage deployment, encryption/key management, backups, recovery, retention, reconciliation, and production operations remain pending.
- Uploads have basic PDF filename/header/end-marker checks and SHA-256 hashing; they do not parse PDFs or detect malware.
- The outbox is persisted with submission state, but no email delivery worker or adapter is implemented.
- Partner access is audited in `partner_access_events`; retention, legal hold, and production audit-integrity policies remain open.
- Reviewer-approved business policies for proposal document requirements and future project activation/duration are not inferred from synthetic data.

## Evidence files

- [CR-03 automated and runtime verification log](cr03-test-run.md)
- [OWASP Top 10:2025 targeted review](owasp-top-10-review.md)

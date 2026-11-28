# CR-03 Reproducible Verification Record

## Run identity

- **Date:** 2026-11-28 (America/Bogota)
- **Author/operator:** Codex, local automated run
- **Base commit:** `e1da512d58e90843665befb23f6db84ddb10a63b`
- **Source state:** Changes were uncommitted on base commit `e1da512d58e90843665befb23f6db84ddb10a63b` at validation time. The SHA-256 fingerprint of the tested `.py`, `.sql`, and `.html` source files is `bccb7f3954e3f046e871baec23a025b0cc77374e3783cd99f88114fdccc2f374`. It is computed by sorting files under `src/` and `tests/` by repository-relative path, writing `relative/path SHA256(file)` per line with LF separators and UTF-8 encoding, then hashing that manifest with SHA-256.
- **Environment:** Windows 11 (build 26100); Windows PowerShell `5.1.26100.9818`; Python `3.13.14`; pytest `9.1.1`; local SQLite and pytest temporary databases.
- **Test data:** Synthetic fixtures only; no real accounts, secrets, or institutional data.

## Commands and observed results

| Command | Result |
| --- | --- |
| `python -m pytest -q tests/test_partner_sharing.py` | **PASS** — `6 passed, 2 warnings in 3.05s`; output: `...... [100%]`. |
| `python -m pytest -q` | **PASS** — `24 passed, 2 warnings in 9.18s`; output: `........................ [100%]`. |
| `python -m compileall -q src tests` | **PASS**, exit code 0, no output. |
| `python -m src.seed` | **PASS** — `Seed complete: 2 synthetic proposals in <repository-root>\data\dh03.sqlite3`. The machine-specific repository path is represented by `<repository-root>`. |
| `python -m uvicorn src.main:app --host 127.0.0.1 --port 8000`, then `Invoke-RestMethod -Uri http://127.0.0.1:8000/health \| ConvertTo-Json -Compress` | **PASS** — Uvicorn startup completed; observed response: `{"status":"ok","submission_contract":"requested_amount_optional-v2"}`; server was stopped after the check. |
| `git diff --check` | **PASS**, exit code 0; Git reported only LF-to-CRLF notices for edited files. |
| `.\test.ps1` | **BLOCKED** in this environment: PowerShell rejected the unsigned script with `PSSecurityException` / “is not digitally signed” (exit code 1). No execution-policy change was made. The equivalent full test command above passed. |

The two pytest warnings are dependency deprecations: Starlette warns that the installed `httpx` integration with `TestClient` is deprecated and recommends `httpx2`; AnyIO warns that the `BlockingPortal` alias is deprecated. Neither warning failed a test.

## CR-03 scenarios covered

- A partner at the granted institution lists and downloads the shared document; a second active account at that same institution can use a new institution-scoped grant.
- An account from a different institution cannot list or download the document.
- A partner cannot read an internal Horizon verification note or proposal record; an unshared document download returns 404 and commits a `document.denied` event.
- Revocation removes partner access while retaining the revocation actor and timestamp in the grant.
- E3 proposal submission and historical proposal, audit, and membership rows survive additive schema initialization.
- An earlier account-scoped grant migrates as `share_scope='ACCOUNT'` and remains unavailable to a second account at the same institution.
- A fully verified proposal activates as a funded project only for its assigned coordinator; its PI can register a project deliverable, share its document, and the external partner receives safe project/deliverable metadata only until revocation.

Replay with `python -m pytest -q tests/test_partner_sharing.py` or run the full suite with `python -m pytest -q`. PowerShell scripts are documented entry points where local script execution is permitted; direct Python equivalents are in the root README.


# CR-03 Reproducible Verification Record

## Reviewer history, sponsor duplicate protection, and English UI update

- **Date:** 2026-11-29 (America/Bogota)
- **Author/operator:** Codex, local automated run
- **Base commit:** `92f4b523f2580e33e5f9d956a923b8aba46e70a4` (worktree includes uncommitted changes)
- **Source fingerprint:** `805fc6bc6bfa011fcd17b9a8757569733239f5c1423b95a0a3936c6ed52596fb` (23 sorted `.py`, `.sql`, and `.html` files; excludes `.git`, `.venv`, caches, and generated data)
- **Environment:** Windows 11, PowerShell 5.1, Python 3.13, pytest, SQLite, local filesystem.
- **Command:** `python -m pytest -q`
- **Observed output:** **38 passed, 2 warnings in 66.94s**, exit code 0. Warnings are Starlette/httpx and AnyIO deprecations.
- **Coverage added:** Reviewer history is scoped to the assigned reviewer and includes proposal, review area, decision, version, date, and notes. Repeated submission for one proposal version and an exact duplicate of the latest sponsor decision return HTTP 409; intentional changed sponsor outcomes remain supported.
- **Interface/data update:** Main application screens, demo role names, seeded opportunity descriptions, and seeded document requirement names were translated to English.

## Audit rerun

- **Date:** 2026-11-29 (America/Bogota)
- **Author/operator:** Codex, local automated run
- **Commit:** `92f4b523f2580e33e5f9d956a923b8aba46e70a4` (worktree includes uncommitted changes)
- **Source fingerprint:** `19258f98446fd508edfd27607e363fe5fef2d2bd943a69c2c38126326bfef3f5` (SHA-256 manifest of 23 sorted `.py`, `.sql`, and `.html` files; excludes `.git`, `.venv`, and `__pycache__`)
- **Environment:** Windows 11, PowerShell 5.1, Python 3.13.14, pytest 9.1.1, SQLite, local filesystem.
- **Command:** `python -m pytest -q`
- **Observed output:** **38 passed, 2 warnings in 31.89s**, exit code 0. The warnings are Starlette/httpx and AnyIO deprecations.
- **Wrapper check:** `.\test.ps1` was rejected by this host's unsigned-script execution policy before the script ran (PowerShell `PSSecurityException`). The equivalent Python command above passed. No machine policy was changed.
- **Wrapper reproduction:** `powershell -ExecutionPolicy Bypass -File .\test.ps1` passed: **38 passed, 2 warnings in 33.63s**, exit code 0. The bypass applied to this child process only; no machine policy was changed.
- **Additional checks:** `python -m compileall -q src tests` passed; `git diff --check` passed with only line-ending notices.
- **Clean-archive reproduction:** Extracted `dh03-research-grant-tracking-submission.zip` into a fresh temporary directory and ran `python -m pytest -q` from the extracted repository root. **Observed output:** 38 passed, 2 warnings in 40.90s; exit code 0. The archive was verified to contain the README, requirements, run/test scripts, seed module, partner tests, and evidence log, and to exclude `.git`, generated `data/`, and `.venv/`.

## Latest full-scope implementation run

- **Date:** 2026-11-29 (America/Bogota)
- **Author/operator:** Codex, local automated run
- **Base commit:** `92f4b523f2580e33e5f9d956a923b8aba46e70a4` (verification fixes are uncommitted)
- **Tested source fingerprint:** `aa503e6d2e811cbfc17e071e942d4cf73d659f7c7e132543fc3a34b1b0b922c1` — SHA-256 manifest over 23 sorted repository `.py`, `.sql`, and `.html` files; each path and file SHA-256 recorded with NUL/newline delimiters, excluding `.git` and `.venv`.
- **Environment:** Windows 11 build 26100; PowerShell 5.1; Python 3.13.14; pytest 9.1.1; SQLite; local filesystem.
- **Command:** `python -m pytest -q`
- **Observed output:** `38 passed, 2 warnings in 30.64s`; the warnings are Starlette TestClient/httpx and AnyIO deprecations.
- **Additional checks:** `python -m compileall -q src tests` and `git diff --check` passed. A browser smoke test fetched `/` and `/workspace` through the test client and confirmed both render from repository files without unavailable font assets.
- **Gap fixes included:** PI and coordinator opportunity registration (other reviewer roles denied); closed projects reject milestone and stakeholder-membership mutations. Both behaviors are covered in the lifecycle test suite.
- **Date basis:** Local test host clock reports 2026-11-29; the CI evidence run records the host-provided date and timezone.

The remaining evidence below records the earlier CR-03-only run. Its counts and fingerprint predate the broader project lifecycle implementation.

## Run identity

- **Date:** 2026-11-29 (America/Bogota)
- **Author/operator:** Codex, local automated run
- **Base commit:** `641d0485e56f1f0106799b342f784b128d0fbe9b`
- **Tested worktree source fingerprint:** `c67f2b44e96160cf8254da89ee44fa8ea32fd3028b033c4e8431cb421456f5b2`. Source changes were uncommitted on the base commit during these runs. This is SHA-256 over the sorted repository-relative `.py`, `.sql`, and `.html` file list, recording each path and that file's SHA-256 with NUL/newline delimiters; 18 files were included.
- **Environment:** Windows 11 build 26100; PowerShell 5.1.26100.9818; Python 3.13.14; pytest 9.1.1; SQLite; local filesystem document store.
- **Test data:** Synthetic proposals, partner identities, PDFs, and temporary SQLite databases; no real accounts or secrets.

## Commands and observed output

| Command | Result |
|---|---|
| `python -m pytest -q tests/test_partner_sharing.py` | **PASS** - `7 passed, 2 warnings in 5.17s`; output `....... [100%]`. |
| `python -m pytest -q` | **PASS** - `25 passed, 2 warnings in 14.89s`; output `......................... [100%]`. |
| `powershell -ExecutionPolicy Bypass -File .\\test.ps1` | **PASS** - wrapper completed with `25 passed, 2 warnings in 16.30s`; execution-policy bypass applied to this child process only. |
| `python -m compileall -q src tests` | **PASS** - exit code 0, no output. |
| `git diff --check` | **PASS** - exit code 0; Git reported LF-to-CRLF working-copy notices only. |
| `python -m src.seed` | **PASS** - `Seed complete: 2 synthetic proposals`; browser then showed 20 open synthetic opportunities. |
| `Invoke-RestMethod http://127.0.0.1:8000/health` | **PASS** - HTTP health response `status=ok`, `submission_contract=requested_amount_optional-v2`; local app available for interactive testing. |

The two warnings are dependency deprecations from Starlette's `TestClient`/httpx integration and AnyIO's `BlockingPortal` alias. Neither affected test results.

## Scenarios covered

- An unverified/no-award proposal cannot activate; an exact-version synthetic AWARDED decision can; a later non-award decision supersedes an earlier award and blocks activation.
- Activation stores the accepted proposal version and an actor-attributed `project.activated` audit event.
- Project deliverable PDFs upload independently and retain immutable versions. A later version does not inherit the first version's institution grant.
- An external partner lists/downloads only the explicitly shared deliverable version. Internal notes, proposal identifiers, unshared versions, and revoked files remain inaccessible; denials are recorded.
- Existing proposal-document partner sharing, cross-institution boundaries, revocation, E3 submission/history, and account-scoped legacy-grant migration continue to pass.

Replay with `python -m pytest -q tests/test_partner_sharing.py` or run the full suite with `python -m pytest -q`. The broader DH-03 capability inventory and remaining non-CR-03 work are listed in [capability-status.md](../architecture/capability-status.md).

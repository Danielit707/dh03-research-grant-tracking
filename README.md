# DH-03 Research Grant Tracking System

A FastAPI application for research opportunity discovery, proposal submission, coordinator document verification, and controlled document sharing with external partners. The app uses SQLite and local private file storage for a reproducible academic/demo setup.

## Repository layout

- `src/` — API, domain services, database schema, static UI, and partner-sharing integration.
- `tests/` — automated integration tests.
- `docs/` — project discovery, requirements, architecture decisions, evidence, and demo notes.
- `run.ps1`, `test.ps1` — Windows PowerShell launch and test commands.

## Run locally

Requires Python 3.11 or newer.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
.\run.ps1
```

Open <http://127.0.0.1:8000/>. The launcher initializes the SQLite database and seeds synthetic demo records. API documentation is at <http://127.0.0.1:8000/docs>.

Run the automated suite with `.\test.ps1` or `python -m pytest -q`.

## Demo identities

- PI: `demo-pi-alice` or `demo-pi-bob`
- Coordinator: `demo-coordinator` or `demo-coordinator-mateo`
- External partner: `demo-partner-north`

These bearer identities are synthetic demo credentials. Do not expose the demo app to an untrusted network.

## Main workflows

1. Browse open funding opportunities and create a proposal as a PI.
2. Upload the call-specific required PDF documents and submit to the Research Office.
3. Claim an eligible submission as a coordinator and record document verification or required corrections.
4. Grant an active external partner access to a document, list shared documents under the partner identity, and revoke access when appropriate.

Partner-sharing routes and schema are documented in [the integration note](docs/partner-sharing-integration.md). That incoming feature has not yet been validated locally; see [known limitations](docs/evidence/known-limitations.md).

## Project documents

- [Architecture and design records](docs/architecture/README.md)
- [Implementation traceability](docs/architecture-and-traceability.md)
- [Known limitations and verification evidence](docs/evidence/known-limitations.md)

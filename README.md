# DH-03 Research Grant Tracking System

DH-03 is a FastAPI application for research opportunity discovery, proposal submission, coordinator document verification, and institution-scoped sharing of selected documents with external partners. The local demonstration uses SQLite, synthetic identities, and private local file storage.

## Repository layout

- `src/` — API, domain services, SQLite schemas/migrations, seed data, and browser UI.
- `tests/` — E3 workflow regressions and CR-03 partner-sharing security tests.
- `docs/` — requirements, impact analysis, architecture decisions/views, and evidence.
- `run.ps1`, `test.ps1` — Windows PowerShell run and test commands.

## Reproduce from a clean unzip

Requires Python 3.11 or newer and PowerShell on Windows.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m src.seed
.\test.ps1
.\run.ps1
```

All commands run from the extracted repository root. `src.seed` creates synthetic opportunities, demo users, and draft proposals in `data/dh03.sqlite3`; it does not require a local absolute path, external service, or real secret. `run.ps1` initializes/seeds again idempotently and starts the app at <http://127.0.0.1:8000/>. The API explorer is at <http://127.0.0.1:8000/docs>.

If the machine's PowerShell policy blocks unsigned local scripts, do not change the machine policy for this demo. The equivalent direct commands are `python -m src.seed`, `python -m pytest -q`, and `python -m uvicorn src.main:app --host 127.0.0.1 --port 8000`.

## Synthetic test credentials

| Role | Demo bearer token | Use |
| --- | --- | --- |
| PI Alice | `demo-pi-alice` | Create/submit a proposal and grant document access |
| PI Bob | `demo-pi-bob` | Negative cross-PI authorization check |
| Research Office Coordinator | `demo-coordinator` | Claim a submitted proposal and record verification |
| External partner at North Research Partner | `demo-partner-north` | List/download documents shared with `demo-institution-north` |

The UI uses synthetic institutional identities. CR-03 partner routes use the partner bearer token through the API. These values are demo credentials only; they are not production authentication and the local demo must not be exposed to an untrusted network.

## Walkthrough: E3 proposal workflow

1. Open the app and choose PI Alice in the demo identity selector.
2. Create a proposal from an open opportunity, complete the fields, and upload every required PDF shown for that opportunity.
3. Submit it to the Research Office. Switch to the coordinator identity, claim the submission, and record `PENDING`, `CHANGES_REQUIRED`, or `COMPLETE` document verification.
4. To verify the correction path, choose `CHANGES_REQUIRED`, return to Alice, replace a required document, and resubmit the same proposal.

## Walkthrough: CR-03 institution-scoped sharing

1. As PI Alice, use a proposal with at least one uploaded PDF. In the API explorer, retrieve `GET /proposals`, then `GET /proposals/{proposal_id}/documents` and note an uploaded document's `document_id`.
2. As PI Alice, call `POST /documents/{document_id}/shares` with `{"partner_institution_id":"demo-institution-north"}`. The server verifies Alice's proposal membership and stores an institution-scoped grant.
3. Call `GET /partner/documents` and `GET /partner/documents/{document_id}/download` with `Authorization: Bearer demo-partner-north`. The partner sees only that explicitly shared document.
4. Verify the boundary by trying an unshared document ID and `GET /proposals/{proposal_id}/document-verification` with the partner token. The unshared download returns 404; the internal verification-note route rejects the partner identity. A second account at the same institution can use a new institution-scoped grant, while a different institution cannot.
5. Revoke the grant with `DELETE /shares/{grant_id}` as an authorized institutional user. Subsequent partner listing omits the document and its download returns 404.

## Walkthrough: E3 award activation and project deliverable sharing

Use the interactive API at <http://127.0.0.1:8000/docs> (or the browser UI for the E3 proposal and review steps). Start with a fresh seed database for a repeatable walkthrough:

1. As PI Alice (`demo-pi-alice`), create a proposal from an open opportunity, upload every required PDF, and submit it.
2. As the Research Office Coordinator (`demo-coordinator`), assign the proposal to yourself and mark verification `COMPLETE`. The proposal must contain all required documents.
3. As that assigned coordinator, call `POST /projects/activate` with `{"proposal_id":"<proposal id>"}`. Activation is rejected unless the proposal is verified and the caller is its assigned coordinator.
4. As the proposal owner PI Alice, call `GET /projects`, then `POST /projects/{project_id}/deliverables` with a proposal document ID, a deliverable title, and an optional ISO `due_date` (for example `2030-06-30`). The document must belong to that project's awarded proposal.
5. As PI Alice, share that document using `POST /documents/{document_id}/shares` and `{"partner_institution_id":"demo-institution-north"}`. As the external partner, call `GET /partner/documents` with `Authorization: Bearer demo-partner-north`; the response includes the shared project/deliverable title and due date but omits the proposal ID and internal review data. Download the file, then revoke its grant as PI Alice and confirm it disappears from the partner list.

The complete automated scenario is `python -m pytest -q tests/test_partner_sharing.py`; the full regression suite is `python -m pytest -q`.

The focused automated walkthrough is `python -m pytest -q tests/test_partner_sharing.py`. It creates disposable synthetic data and proves positive sharing, internal-note/unshared/cross-institution denial, revocation, and E3/schema migration regression without using the demo database.

## Scope and current limits

Funded projects and project-specific deliverable metadata are implemented. Deliverable PDF bytes reuse the proposal's immutable, privately stored PDF; a separate project-file upload and project workspace UI are still pending. Partner access remains limited to explicitly shared documents and safe project/deliverable metadata. See [CR-03 impact analysis](docs/impact-analysis.md), [architecture traceability](docs/architecture/traceability.md), [partner-sharing design](docs/architecture/adr/AD-08-scoped-partner-document-sharing.md), and [known limitations](docs/evidence/known-limitations.md).

# DH-03 Research Grant Tracking System

DH-03 is a FastAPI application for research opportunity registration, proposal review/submission, funded-project monitoring and closure, reporting, audit history, and institution-scoped sharing of selected deliverables with external partners. The local demonstration uses SQLite, synthetic identities, and private local file storage.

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
powershell -ExecutionPolicy Bypass -File .\test.ps1
powershell -ExecutionPolicy Bypass -File .\run.ps1
```

All commands run from the extracted repository root. `src.seed` creates synthetic opportunities, demo users, and draft proposals in `data/dh03.sqlite3`; it does not require a local absolute path, external service, or real secret. `run.ps1` initializes/seeds again idempotently and starts the app at <http://127.0.0.1:8000/>. The API explorer is at <http://127.0.0.1:8000/docs>.

The ready-to-submit archive is `dh03-research-grant-tracking-submission.zip`. It includes the source, documentation, tests, scripts, and evidence, while excluding Git internals, local databases, private uploads, and Python caches.

If a command reports `No module named pytest`, install requirements with the active virtual environment's Python: `python -m pip install -r requirements.txt`, then verify with `python -m pytest --version`. If PowerShell blocks unsigned local scripts, do not change the machine policy; run both wrappers in child processes with the process-scoped bypass shown above. You can instead run `python -m pytest -q` and `python -m uvicorn src.main:app --host 127.0.0.1 --port 8000` directly.

## Synthetic test credentials

| Role | Demo bearer token | Use |
| --- | --- | --- |
| PI Alice | `demo-pi-alice` | Create/submit a proposal and grant document access |
| PI Bob | `demo-pi-bob` | Negative cross-PI authorization check |
| Research Office Coordinator | `demo-coordinator` | Claim a submitted proposal and record verification |
| External partner at North Research Partner | `demo-partner-north` | List/download documents shared with `demo-institution-north` |

The UI is available at `/workspace`; choose an identity from its selector to exercise role-based workflows. CR-03 partner routes use the partner bearer token through the API or workspace. These values are demo credentials only; they are not production authentication and the local demo must not be exposed to an untrusted network.

## Working app: lifecycle workspace

Open <http://127.0.0.1:8000/workspace> and select a synthetic role. Researchers and coordinators can register opportunities; coordinators can maintain them, maintain proposals, route/review submissions, record sponsor clarifications and decisions, activate awarded projects, and view reports. Finance, Academic, and Ethics/Compliance users work their assigned review queue. Project users can manage milestones, important dates, typed deliverables, controlled changes, and stakeholder assignments; coordinators can accept deliverables, record renewed review, inspect audit history, and close a project after readiness gates pass. The workspace includes partner sharing; partners see only versions explicitly granted to their institution.

The app notifies through its in-app notification view. Sponsor decisions are coordinator-entered synthetic events; notifications are not sent by email/SMS, and identities are seeded demo identities.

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

Use the interactive API at <http://127.0.0.1:8000/docs> (or the browser UI for the E3 proposal and review steps). In the API explorer, click **Authorize** and enter the synthetic bearer token for the current role. Start with a fresh seed database for a repeatable walkthrough:

1. As PI Alice (`demo-pi-alice`), create a proposal from an open opportunity, upload every required PDF, and submit it.
2. As the Research Office Coordinator (`demo-coordinator`), assign the proposal to yourself and mark verification `COMPLETE`. The proposal must contain all required documents.
3. As the assigned coordinator, retrieve the proposal's `submitted_version_id` and call `POST /proposals/sponsor-decision` with `{"proposal_id":"<proposal id>","proposal_version_id":"<submitted version id>","outcome":"AWARDED","notes":"Synthetic award for demo"}`. Sponsor decisions are synthetic coordinator entries in this local demo.
4. As that coordinator, call `POST /projects/activate` with `{"proposal_id":"<proposal id>"}`. Activation is rejected unless the proposal is verified, the latest decision is `AWARDED`, and it references that exact submitted version.
5. As PI Alice, use `GET /projects`, `GET /projects/{project_id}/deliverables`, and `GET /project-deliverable-versions/{version_id}/download` to review the project files. Upload a new project deliverable with `POST /projects/{project_id}/deliverable-files` (multipart fields: `title`, optional ISO `due_date`, and a PDF `file`). Upload a second version with `POST /project-deliverables/{deliverable_id}/versions`; a new version does not inherit an older version's partner grant.
6. Share one exact file version using `POST /project-deliverable-versions/{version_id}/shares` with `{"partner_institution_id":"demo-institution-north"}`. As the external partner, call `GET /partner/deliverables` and `GET /partner/deliverables/{version_id}/download` with `Authorization: Bearer demo-partner-north`. The response includes safe project/deliverable metadata and omits the proposal ID and internal review data. Revoke with `DELETE /project-deliverable-shares/{grant_id}` and confirm it disappears from the partner list.

The complete automated scenario is `python -m pytest -q tests/test_partner_sharing.py`; the full regression suite is `python -m pytest -q` (38 tests passed in the latest recorded run; see [verification record](docs/evidence/cr03-test-run.md)).

The focused automated walkthrough is `python -m pytest -q tests/test_partner_sharing.py`. It creates disposable synthetic data and proves positive sharing, internal-note/unshared/cross-institution denial, revocation, and E3/schema migration regression without using the demo database.

## Scope and current limits

Funded projects require a synthetic award decision tied to the exact submitted proposal version. Project deliverables have independent private PDF uploads and versions; partner grants target one version. The browser workspace is the primary demo surface; `/docs` exposes the API. The full DH-03 status by user story is in [capability-status.md](docs/architecture/capability-status.md). See [CR-03 impact analysis](docs/impact-analysis.md), [architecture traceability](docs/architecture/traceability.md), [partner-sharing design](docs/architecture/adr/AD-08-scoped-partner-document-sharing.md), and [known limitations](docs/evidence/known-limitations.md).

LINK TO THE VIDEO: https://drive.google.com/drive/folders/1TWOhc5l0skZIdF_YN_CRmtlsNgw3pnfd?usp=sharing
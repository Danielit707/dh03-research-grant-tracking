# CR-03 Partner Sharing Integration

CR-03 supports institution-scoped, revocable shares for proposal documents and independently uploaded project-deliverable versions. Partner access never grants proposal-wide or internal-review access; project/deliverable metadata is returned only for an explicitly shared file.

## Demo identities and data

- Institutional PI: `demo-pi-alice`
- Institutional coordinator: `demo-coordinator`
- External user: `demo-partner-north`
- Recipient institution ID: `demo-institution-north`

These are synthetic local demo credentials and identifiers. Partner credentials are resolved separately by `partner_identity.authenticate_partner`; they do not authenticate against institutional routes.

## Routes

- `POST /documents/{document_id}/shares` and `DELETE /shares/{grant_id}` share/revoke one proposal document.
- `GET /partner/documents` and `GET /partner/documents/{document_id}/download` list/download proposal files with active grants.
- `POST /proposals/sponsor-decision` records a synthetic coordinator-entered sponsor outcome against the verified submitted version.
- `POST /projects/activate` activates only when the latest decision is `AWARDED` for that exact submitted version.
- `POST /projects/{project_id}/deliverable-files` and `POST /project-deliverables/{deliverable_id}/versions` upload independent project PDF files and immutable versions.
- Project members list files through `GET /projects/{project_id}/deliverables` and download an authorized version through `GET /project-deliverable-versions/{version_id}/download`.
- `POST /project-deliverable-versions/{version_id}/shares` and `DELETE /project-deliverable-shares/{grant_id}` share/revoke one exact project-file version.
- `GET /partner/deliverables` and `GET /partner/deliverables/{version_id}/download` list/download only explicitly shared project files.

New proposal-document grants use `share_scope='INSTITUTION'`; historical account-scoped grants remain `ACCOUNT`. Project-file grants name the exact immutable version and do not carry forward when a new version is uploaded. Partner responses omit proposal IDs, internal notes, and storage paths.

Document accesses are recorded in `partner_access_events`; project-file accesses are recorded in `project_deliverable_access_events`. Both logs record the partner, resource, grant when applicable, outcome, and timestamp. Unknown or unshared downloads return 404 and record a denial.

## Verification and demo boundary

The rule-to-test mapping is in [CR-03 traceability](architecture/traceability.md#cr-03-rules). Follow the clean setup in the root [README](../README.md), then run `python -m pytest -q tests/test_partner_sharing.py` and `python -m pytest -q`.

The sponsor decision is a synthetic local coordinator entry, not sponsor integration or external award evidence. The browser workspace at `/workspace` exposes project monitoring and partner grant flows alongside the API. Production identity/storage remain pending.

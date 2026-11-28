# CR-03 Partner Sharing Integration

CR-03 extends the proposal-document flow with institution-scoped, revocable shares. It does not give partners access to a proposal, internal review notes, or project records.

## Demo identities and data

- Institutional PI: `demo-pi-alice`
- Institutional coordinator: `demo-coordinator`
- External user: `demo-partner-north`
- Recipient institution ID: `demo-institution-north`

These are synthetic local demo credentials and identifiers. Partner credentials are resolved separately by `partner_identity.authenticate_partner`; they do not authenticate against institutional routes.

## Routes

- `POST /documents/{document_id}/shares` — institutional PI or assigned coordinator; JSON body `{"partner_institution_id":"demo-institution-north"}`.
- `DELETE /shares/{grant_id}` — the authorized institutional PI or assigned coordinator revokes a grant.
- `GET /partner/documents` — partner account lists documents actively shared with its institution.
- `GET /partner/documents/{document_id}/download` — partner downloads one actively shared document.

The share stores one `document_id`, its owning `proposal_id`, the target `institution_id`, an audience-anchor `partner_account_id`, `share_scope`, the `granted_by` user, and grant/revocation timestamps. New grants use `share_scope='INSTITUTION'`, so active accounts at the target institution may use them. Historic account-scoped grants are migrated as `share_scope='ACCOUNT'` so migration does not widen existing access.

Unknown and unshared document requests both return `404 document_not_shared`. Denied download events commit to `partner_access_events`; successful listing and download events record the partner account, document, grant, outcome, and timestamp. The partner response omits proposal IDs, internal notes, and storage paths.

## Verification

Automated scenarios and their exact rule-to-test mapping are in [CR-03 traceability](architecture/traceability.md#cr-03-rules). Follow the clean setup in the root [README](../README.md), then run `python -m pytest -q tests/test_partner_sharing.py` and `.\test.ps1`. Evidence logs are under [docs/evidence](evidence/).

The current prototype shares existing proposal documents as deliverables. It has no funded-project record or project-specific deliverable model; that capability remains pending rather than exposing project data implicitly.

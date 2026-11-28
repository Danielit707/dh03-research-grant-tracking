# Partner document sharing integration

The teammate snapshot adds CR-03, a local prototype for sharing selected proposal documents with an external partner identity.

## Included behavior

- Institutional PIs and assigned coordinators can grant access to a proposal document when they have proposal membership.
- An authorized institutional user can revoke an active grant. Grant history is retained.
- A partner authenticates with its own server-mapped bearer identity, lists its active grants, and downloads only currently shared documents.
- Share grants and partner access attempts are persisted in additive SQLite tables.
- The partner endpoints do not accept proposal IDs or expose internal notes and local storage paths.

## Demo routes

- `POST /documents/{document_id}/shares` with `{"partner_account_id":"partner-north-demo"}` and an institutional token.
- `DELETE /shares/{grant_id}` with an institutional token.
- `GET /partner/documents` with `demo-partner-north`.
- `GET /partner/documents/{document_id}/download` with `demo-partner-north`.

The seeded partner identity and tokens are for local demonstration only.

## Verification status

This feature came from the teammate snapshot and has not yet been validated in this repository. The supplied integration note requests a local run and manual checks. Before considering it complete, add or run coverage for successful sharing, duplicate grants, revocation, partner isolation, and denied downloads. Current baseline test evidence does not cover these partner-sharing paths.

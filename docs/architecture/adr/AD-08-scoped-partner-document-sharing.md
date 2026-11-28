# AD-08 — Scoped Partner Document Sharing

- **Status:** Implemented for the local CR-03 prototype; production identity/storage remain pending.
- **Decision:** Share individual existing proposal documents through revocable, institution-scoped grant records. Authenticate a partner as a separate `PartnerPrincipal`; never grant project- or proposal-wide access.

## Context

Research collaborations need an external institution to receive selected deliverables while keeping the rest of a proposal and Horizon University’s internal review data confidential. Existing E3 authorization protects proposal resources for institutional users but has no external partner identity or resource-grant model.

## Alternatives considered

1. **Expose the proposal/project to partner members:** simple navigation, but reveals unrelated documents, internal notes, and lifecycle metadata; rejected because it violates least privilege.
2. **Use untracked public or long-lived signed URLs:** simple delivery, but revocation and attribution are weak or depend on object-store support; rejected for this local prototype.
3. **Add per-document grants and a separate partner principal:** provides explicit scope, revocation, and attributable access events while adding relational joins and lifecycle management; selected.

## Decision and implementation

- An institutional PI or assigned Research Office Coordinator may share a document only when they are a member of its proposal and have an active institutional role.
- `document_share_grants` binds `document_id`, `proposal_id`, target `institution_id`, the audience-anchor `partner_account_id`, `share_scope`, `granted_by`, and grant/revocation timestamps. New grants use `share_scope='INSTITUTION'`; active partner accounts in that institution may access the document. Existing account-targeted grants migrate with `share_scope='ACCOUNT'` to preserve the old permission boundary.
- `partner_identity.authenticate_partner` maps a bearer token to an active `partner_accounts` row and active `institutions` row. Partner credentials are not accepted by institutional proposal routes.
- A verified award may be activated as a `funded_projects` row by its assigned coordinator. A project member can register `project_deliverables` metadata (title and due date) against an immutable private PDF already uploaded for that proposal. Standalone project-file upload/versioning remains pending.
- `PartnerSharingService.list_partner_documents` and `get_partner_download` filter by the authenticated partner's institution/account and active grant. A listed item may include safe project/deliverable title and due date when its file is registered as a project deliverable; it does not include proposal IDs, internal notes, or storage paths.
- `partner_access_events` records successful listing/download and denied-download events. Denial returns the same 404 whether a document is unknown or unshared.
- Revocation is soft and preserves grant history. Grantable file bytes are existing `proposal_documents`; project activation and project-specific deliverable metadata are implemented, while standalone project-file upload/versioning and browser project UI remain outside the current scope.

## Consequences and validation

This provides a testable least-privilege boundary without changing E3 proposal ownership, submission history, document versioning, or institutional authorization. It introduces project lifecycle tables, grant joins, a separate partner token adapter, and access-event writes. SQLite and local file storage are demonstration choices; production identity, institutional onboarding, independent project-file upload/versioning, browser project workspace, key management, and privacy retention remain pending. See [CR-03 traceability](../traceability.md#cr-03-rules) and [partner-sharing tests](../../../tests/test_partner_sharing.py).

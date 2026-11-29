# AD-08 — Scoped Partner Document Sharing

- **Status:** Refined for independently versioned project deliverables; local browser and API workflows implemented, production identity/storage pending.
- **Decision:** Share one proposal document or one immutable project-deliverable version through revocable institution-scoped grants. Authenticate partners as a separate `PartnerPrincipal`; never grant proposal/project-wide access.

## Context

Research collaborations need selected deliverables without revealing the rest of a proposal/project or Horizon University's internal review data. The E3 authorization model protects institutional resources but has no external identity or grant model.

## Alternatives considered

1. **Expose the proposal/project to partner members:** easy navigation, but reveals unrelated documents and lifecycle/internal data; rejected as too broad.
2. **Use public or long-lived signed URLs:** simple delivery, but attribution and immediate revocation are weak or depend on storage-provider behavior; rejected for this prototype.
3. **Use a separate partner principal and per-resource database grants:** provides precise scope, revocation, and attributable access events, at the cost of extra schema and authorization paths; selected.

## Decision and implementation

- `partner_identity.authenticate_partner` resolves an active external account and institution. Partner credentials do not confer a Horizon University role.
- An authorized PI or assigned coordinator can share an uploaded proposal document. Old account grants remain account-scoped through migration; new proposal shares are institution-scoped.
- A verified proposal receives a synthetic sponsor decision recorded by its assigned coordinator against the exact submitted version. Activation requires the latest decision to be `AWARDED` for that version and stores `accepted_version_id` plus a `project.activated` audit event. This tests the application boundary; it is not proof of a real sponsor award or sponsor integration.
- A project member can upload private project-deliverable PDF files and immutable subsequent versions. A grant targets one exact version and does not carry forward to new versions.
- Project sharing checks active project membership, caller relationship, active partner institution/account, and a specific version grant. Partner list/download routes return only safe project/deliverable metadata and authorized bytes; they omit proposal IDs, internal notes, and storage paths.
- Proposal-document and project-file access have separate event tables. Successful listing/download and denied downloads record partner, resource, grant when present, outcome, and timestamp. Denied download returns 404 after the event commits.
- Revocation retains actor and time and immediately removes that version from listing/download authorization.

## Consequences and validation

The design demonstrates least-privilege access without changing E3 proposal ownership, submitted snapshots, or proposal-document history. It adds sponsor decision, project lifecycle, versioned deliverable, grant, and access-event tables. SQLite, local file storage, synthetic identities, and synthetic sponsor decisions are demo adapters. Production identity/sponsor integration, PostgreSQL/object storage, key management, scheduled notification delivery, and retention policy remain pending. See [traceability](../traceability.md#cr-03-rules), [capability status](../capability-status.md), and [partner-sharing tests](../../../tests/test_partner_sharing.py).

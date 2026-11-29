# Partner Sharing Sequence and State — CR-03

```mermaid
sequenceDiagram
    actor PI as Institutional PI
    actor COORD as Assigned Coordinator
    participant API as FastAPI
    participant S as PartnerSharingService
    participant DB as SQLite
    actor EXT as External Partner
    participant AUTH as partner_identity.authenticate_partner
    participant STORE as LocalDocumentStore
    participant PS as ProjectService

    PI->>API: POST /documents/{document_id}/shares
    API->>S: share_document(Principal, document_id, partner_institution_id)
    S->>DB: verify proposal_memberships + active institution/account
    S->>DB: insert document_share_grants
    API-->>PI: 201 grant_id
    COORD->>API: POST /proposals/sponsor-decision (verified submitted version)
    API->>PS: record_sponsor_decision(..., AWARDED)
    PS->>DB: store sponsor_decisions + audit event
    COORD->>API: POST /projects/activate
    API->>PS: activate(proposal_id)
    PS->>DB: verify current AWARDED version; create FundedProject + accepted_version_id
    PI->>API: POST /projects/{id}/deliverable-files (PDF)
    API->>PS: create_deliverable_file(...)
    PS->>STORE: stage/promote immutable project file
    PS->>DB: create deliverable record + version
    PI->>API: POST /project-deliverable-versions/{version_id}/shares
    API->>S: share_project_deliverable(...)
    S->>DB: insert exact-version institution grant
    EXT->>API: GET /partner/deliverables/{version_id}/download
    API->>S: get_partner_project_deliverable_download(...)
    EXT->>API: GET /partner/documents/{document_id}/download (partner token)
    API->>AUTH: resolve token to active PartnerPrincipal
    AUTH->>DB: lookup partner_accounts + institutions
    API->>S: get_partner_download(PartnerPrincipal, document_id)
    S->>DB: lookup active grant for partner institution or legacy account scope
    alt Active grant exists
        S->>STORE: object_path(storage_key)
        S->>DB: insert document.downloaded SUCCESS
        API-->>EXT: 200 attachment bytes
    else No active grant / wrong partner
        S->>DB: insert document.denied DENIED and commit
        API-->>EXT: 404 document_not_shared
    end
```

```mermaid
stateDiagram-v2
    [*] --> ActiveGrant: authorized share_document / granted_at
    ActiveGrant --> ActiveGrant: partner list or download / access event
    ActiveGrant --> RevokedGrant: authorized revoke_share / revoked_at
    RevokedGrant --> Denied: partner download / 404 + deliverable.denied
    ActiveGrant --> ActiveGrant: new file version does not inherit the grant
    [*] --> Denied: no grant, inactive partner, or wrong partner account
    Denied --> [*]
    RevokedGrant --> [*]
```

An access denial does not transition the grant. A denied event is committed before returning 404. Revocation is retained as grant history and removes the grant from partner listing and download authorization.

# Component and Interface View — CR-03

Names below match the Python modules, service methods, routes, and SQLite tables.

```mermaid
flowchart LR
    PI[Institutional PI]
    COORD[Assigned Research Office Coordinator]
    PARTNER[External Partner]
    API[FastAPI routes in src/main.py]
    INSTAUTH[current_principal / institutional authenticate]
    PARTNERAUTH[current_partner / partner_identity.authenticate_partner]
    SHARING[PartnerSharingService]
    PROJECT[ProjectService]
    PROPOSAL[ProposalService]
    DB[(SQLite: proposals / funded_projects / project_deliverables / share grants / access events)]
    STORE[LocalDocumentStore]

    PI -->|POST /documents/{document_id}/shares| API
    COORD -->|POST /documents/{document_id}/shares| API
    API --> INSTAUTH --> SHARING
    API --> PROPOSAL
    COORD -->|POST /projects/activate| API
    PI -->|GET /projects; POST /projects/{id}/deliverables| API
    API --> PROJECT --> DB
    PARTNER -->|GET /partner/documents and /download| API
    API --> PARTNERAUTH --> SHARING
    SHARING -->|membership + active grant query / access event write| DB
    SHARING -->|object_path(storage_key), authorized only| STORE
    PROPOSAL --> DB
    PROPOSAL --> STORE
```

## HTTP interface

| Caller | Route | Service operation | Result |
| --- | --- | --- | --- |
| Institutional PI / assigned coordinator | `POST /documents/{document_id}/shares` with `partner_institution_id` | `PartnerSharingService.share_document` | Creates one active institution-scoped `document_share_grants` row |
| Institutional PI / assigned coordinator | `DELETE /shares/{grant_id}` | `PartnerSharingService.revoke_share` | Sets `revoked_by` and `revoked_at`; retains the grant |
| Authenticated partner | `GET /partner/documents` | `PartnerSharingService.list_partner_documents` | Lists active institution-scoped grants for its institution and any legacy grants scoped to its account |
| Authenticated partner | `GET /partner/documents/{document_id}/download` | `PartnerSharingService.get_partner_download` | Returns bytes only for that partner’s active grant; otherwise 404 |
| Assigned coordinator | `POST /projects/activate` with `proposal_id` | `ProjectService.activate` | Creates an active project only for an assigned coordinator after complete verification |
| Project PI / assigned coordinator | `GET /projects`; `POST /projects/{project_id}/deliverables` | `ProjectService.list_projects` / `add_deliverable` | Lists authorized projects and registers title/date against an existing private proposal PDF |

Partner authentication uses its own configured token-subject map and resolves to `PartnerPrincipal`; institutional routes continue using `Principal` and the E3 identity adapter.

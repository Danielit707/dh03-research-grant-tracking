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
    DB[(SQLite: sponsor_decisions / funded_projects / deliverable versions / exact-version grants / access events)]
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
| Institutional reviewer (`FINANCE_REPRESENTATIVE`, `DEPARTMENT_APPROVER`, `COMPLIANCE_REPRESENTATIVE`) | `GET /my-reviews`; `GET /my-reviews/history`; `POST /proposal-reviews/{review_id}/decision` | `ProposalService.list_my_reviews`, `list_my_review_history`, `decide_review` | Lists assigned pending reviews, returns completed review history scoped to the caller, and records version-bound decisions |
| Assigned coordinator | `POST /proposals/institutional-authorization`; `POST /proposals/sponsor-submission`; `POST /proposals/sponsor-decision` | `ProjectService.authorize_submission`, `record_sponsor_submission`, `record_sponsor_decision` | Authorizes verified submissions, records sponsor submission events (rejecting duplicates), and records synthetic sponsor outcomes against the exact submitted version |
| Assigned coordinator | `POST /projects/activate` with `proposal_id` | `ProjectService.activate` | Creates an active project only for an assigned coordinator after complete verification |
| Project PI / assigned coordinator | `GET /projects`; `GET /projects/{id}/deliverables`; `GET /project-deliverable-versions/{version_id}/download`; `POST /projects/{project_id}/deliverable-files`; `POST /project-deliverables/{id}/versions` | `ProjectService.list_projects`, `list_deliverables`, `get_deliverable_download`, `create_deliverable_file`, `upload_deliverable_version` | Lists project files, downloads own authorized versions, and independently uploads immutable private deliverable PDF versions |
| Project PI / assigned coordinator | `POST /project-deliverable-versions/{version_id}/shares`; `DELETE /project-deliverable-shares/{grant_id}` | `PartnerSharingService.share_project_deliverable` / `revoke_project_deliverable_share` | Grants/revokes access to one exact project-file version for one institution |
| Authenticated partner | `GET /partner/deliverables`; `GET /partner/deliverables/{version_id}/download` | `PartnerSharingService.list_partner_project_deliverables` / `get_partner_project_deliverable_download` | Lists safe metadata and returns file bytes only for active exact-version grant |

Partner authentication uses its own configured token-subject map and resolves to `PartnerPrincipal`; institutional routes continue using `Principal` and the E3 identity adapter.

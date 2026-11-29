# Partner Data and Runtime View — CR-03

```mermaid
erDiagram
    INSTITUTIONS ||--o{ PARTNER_ACCOUNTS : contains
    INSTITUTIONS ||--o{ DOCUMENT_SHARE_GRANTS : target_institution
    PARTNER_ACCOUNTS ||--o{ DOCUMENT_SHARE_GRANTS : audience_anchor
    PROPOSALS ||--o{ PROPOSAL_DOCUMENTS : owns
    PROPOSALS ||--o| FUNDED_PROJECTS : activated_as
    PROPOSALS ||--o{ SPONSOR_DECISIONS : receives
    PROPOSAL_VERSIONS ||--o{ SPONSOR_DECISIONS : decision_basis
    PROPOSAL_VERSIONS ||--o{ FUNDED_PROJECTS : accepted_version
    FUNDED_PROJECTS ||--o{ PROJECT_DELIVERABLES : tracks
    PROPOSAL_DOCUMENTS ||--o{ PROJECT_DELIVERABLES : immutable_pdf_asset
    FUNDED_PROJECTS ||--o{ PROJECT_DELIVERABLE_RECORDS : contains
    PROJECT_DELIVERABLE_RECORDS ||--o{ PROJECT_DELIVERABLE_VERSIONS : versions
    PROJECT_DELIVERABLE_VERSIONS ||--o{ PROJECT_DELIVERABLE_SHARE_GRANTS : shared_as
    INSTITUTIONS ||--o{ PROJECT_DELIVERABLE_SHARE_GRANTS : target_institution
    PARTNER_ACCOUNTS ||--o{ PROJECT_DELIVERABLE_ACCESS_EVENTS : generates
    PROJECT_DELIVERABLE_VERSIONS ||--o{ PROJECT_DELIVERABLE_ACCESS_EVENTS : accessed
    PROPOSAL_DOCUMENTS ||--o{ DOCUMENT_SHARE_GRANTS : shared_as
    USERS ||--o{ DOCUMENT_SHARE_GRANTS : grants
    USERS ||--o{ DOCUMENT_SHARE_GRANTS : revokes
    PARTNER_ACCOUNTS ||--o{ PARTNER_ACCESS_EVENTS : generates
    PROPOSAL_DOCUMENTS ||--o{ PARTNER_ACCESS_EVENTS : accessed
    DOCUMENT_SHARE_GRANTS ||--o{ PARTNER_ACCESS_EVENTS : attributes

    INSTITUTIONS { TEXT id PK }
    PARTNER_ACCOUNTS { TEXT id PK; TEXT institution_id FK; TEXT identity_subject; INTEGER active }
    PROPOSALS { TEXT id PK; TEXT status }
    PROPOSAL_VERSIONS { TEXT id PK; TEXT proposal_id FK; INTEGER sequence; TEXT content_hash }
    PROPOSAL_DOCUMENTS { TEXT id PK; TEXT proposal_id FK; TEXT storage_key; TEXT content_sha256 }
    SPONSOR_DECISIONS { TEXT id PK; TEXT proposal_id FK; TEXT proposal_version_id FK; TEXT outcome; TEXT recorded_by FK; TEXT recorded_at }
    FUNDED_PROJECTS { TEXT id PK; TEXT proposal_id FK UNIQUE; TEXT accepted_version_id FK; TEXT title; TEXT status; TEXT activated_by FK; TEXT activated_at }
    PROJECT_DELIVERABLES { TEXT id PK; TEXT project_id FK; TEXT document_id FK; TEXT title; TEXT due_date; TEXT created_by FK; TEXT created_at }
    PROJECT_DELIVERABLE_RECORDS { TEXT id PK; TEXT project_id FK; TEXT title; TEXT due_date; TEXT created_by FK; TEXT created_at }
    PROJECT_DELIVERABLE_VERSIONS { TEXT id PK; TEXT deliverable_id FK; INTEGER version; TEXT storage_key; TEXT content_sha256; TEXT uploaded_by FK; TEXT uploaded_at }
    PROJECT_DELIVERABLE_SHARE_GRANTS { TEXT id PK; TEXT deliverable_version_id FK; TEXT institution_id FK; TEXT share_scope; TEXT granted_by FK; TEXT granted_at; TEXT revoked_by FK; TEXT revoked_at }
    PROJECT_DELIVERABLE_ACCESS_EVENTS { TEXT id PK; TEXT partner_account_id FK; TEXT deliverable_version_id FK; TEXT grant_id FK; TEXT event_type; TEXT outcome; TEXT occurred_at }
    DOCUMENT_SHARE_GRANTS { TEXT id PK; TEXT document_id FK; TEXT proposal_id FK; TEXT partner_account_id FK; TEXT institution_id FK; TEXT share_scope; TEXT granted_by FK; TEXT granted_at; TEXT revoked_by FK; TEXT revoked_at }
    PARTNER_ACCESS_EVENTS { TEXT id PK; TEXT partner_account_id FK; TEXT document_id FK; TEXT grant_id FK; TEXT event_type; TEXT outcome; TEXT occurred_at }
    USERS { TEXT id PK }
```

```mermaid
flowchart LR
    TOKEN[Partner bearer token]
    MAP[Server-side partner token-subject map]
    ID[PartnerPrincipal: id / institution_id]
    SVC[PartnerSharingService]
    DB[(SQLite grant + metadata tables)]
    FS[LocalDocumentStore private objects]
    RESPONSE[Authorized attachment response]
    DENIAL[404 + committed partner_access_events row]

    TOKEN --> MAP --> ID --> SVC
    SVC -->|active account + exact active document grant| DB
    DB -->|storage_key only after grant check| SVC
    SVC -->|object_path(storage_key)| FS --> RESPONSE
    SVC -->|no grant / wrong account| DB
    DB --> DENIAL
```

`partner_schema.sql` is additive and preserves E3 proposal history. Project deliverable versions store separate private objects in `LocalDocumentStore`; each grant targets one exact version. Production PostgreSQL/object storage and production identity are designed options, not implemented runtime components.

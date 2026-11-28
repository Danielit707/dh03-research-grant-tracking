# Partner Data and Runtime View — CR-03

```mermaid
erDiagram
    INSTITUTIONS ||--o{ PARTNER_ACCOUNTS : contains
    INSTITUTIONS ||--o{ DOCUMENT_SHARE_GRANTS : target_institution
    PARTNER_ACCOUNTS ||--o{ DOCUMENT_SHARE_GRANTS : audience_anchor
    PROPOSALS ||--o{ PROPOSAL_DOCUMENTS : owns
    PROPOSALS ||--o| FUNDED_PROJECTS : activated_as
    FUNDED_PROJECTS ||--o{ PROJECT_DELIVERABLES : tracks
    PROPOSAL_DOCUMENTS ||--o{ PROJECT_DELIVERABLES : immutable_pdf_asset
    PROPOSAL_DOCUMENTS ||--o{ DOCUMENT_SHARE_GRANTS : shared_as
    USERS ||--o{ DOCUMENT_SHARE_GRANTS : grants
    USERS ||--o{ DOCUMENT_SHARE_GRANTS : revokes
    PARTNER_ACCOUNTS ||--o{ PARTNER_ACCESS_EVENTS : generates
    PROPOSAL_DOCUMENTS ||--o{ PARTNER_ACCESS_EVENTS : accessed
    DOCUMENT_SHARE_GRANTS ||--o{ PARTNER_ACCESS_EVENTS : attributes

    INSTITUTIONS { TEXT id PK }
    PARTNER_ACCOUNTS { TEXT id PK; TEXT institution_id FK; TEXT identity_subject; INTEGER active }
    PROPOSALS { TEXT id PK; TEXT status }
    PROPOSAL_DOCUMENTS { TEXT id PK; TEXT proposal_id FK; TEXT storage_key; TEXT content_sha256 }
    FUNDED_PROJECTS { TEXT id PK; TEXT proposal_id FK UNIQUE; TEXT title; TEXT status; TEXT activated_by FK; TEXT activated_at }
    PROJECT_DELIVERABLES { TEXT id PK; TEXT project_id FK; TEXT document_id FK; TEXT title; TEXT due_date; TEXT created_by FK; TEXT created_at }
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

`partner_schema.sql` is additive and does not change E3 proposal tables or document bytes. Existing local upload objects remain in the private `LocalDocumentStore`; the SQLite database stores grants, partner account metadata, and partner access events. Production PostgreSQL/object storage and production identity are designed options, not implemented runtime components.

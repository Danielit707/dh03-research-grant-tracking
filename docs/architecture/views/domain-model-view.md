# Domain Model View

```mermaid
classDiagram
    class User {
        +UserId id
        +IdentitySubject externalSubject
        +ContactInfo contact
        +AccountStatus status
    }
    class Proposal {
        +ProposalId id
        +ProposalStatus status
        +OpportunityId opportunityId
    }
    class ProposalVersion {
        +VersionId id
        +int sequence
        +StorageReference objectRef
        +ContentHash hash
        +DateTime createdAt
    }
    class ProposalDocument {
        +String id
        +ProposalId proposalId
        +int version
        +String storageKey
        +String contentSha256
    }
    class FundedProject {
        +ProjectId id
        +ProjectStatus status
        +DateTime activatedAt
        +VersionId acceptedProposalVersionId
    }
    class AuditLog {
        +AuditEventId id
        +String eventType
        +DateTime occurredAt
        +String outcome
        +String entityReference
    }
    class NotificationEvent {
        +EventId id
        +String eventType
        +DeliveryState state
        +int attemptCount
        +DateTime createdAt
    }
    class Institution {
        +String id
        +String name
        +Boolean active
    }
    class PartnerAccount {
        +String id
        +String identitySubject
        +Boolean active
    }
    class DocumentShareGrant {
        +String id
        +String documentId
        +String institutionId
        +String shareScope
        +DateTime grantedAt
        +DateTime revokedAt
    }
    class PartnerAccessEvent {
        +String id
        +String eventType
        +String outcome
        +DateTime occurredAt
    }

    Proposal "1" --> "1..*" ProposalVersion : has immutable versions
    Proposal "1" --> "0..*" ProposalDocument : has uploaded documents
    Proposal "1" --> "0..1" FundedProject : origin of (activation)
    FundedProject "1" --> "1" ProposalVersion : accepted basis
    User "1" --> "0..*" Proposal : owns / participates
    User "1" --> "0..*" AuditLog : actor
    User "1" --> "0..*" NotificationEvent : recipient (policy-derived)
    ProposalVersion "1" --> "0..*" AuditLog : referenced by decisions
    Proposal "1" --> "0..*" AuditLog : lifecycle events
    FundedProject "1" --> "0..*" AuditLog : lifecycle events
    Proposal "1" --> "0..*" NotificationEvent : triggers
    FundedProject "1" --> "0..*" NotificationEvent : triggers
    Institution "1" --> "0..*" PartnerAccount : contains
    Institution "1" --> "0..*" DocumentShareGrant : receives institution scope
    PartnerAccount "1" --> "0..*" DocumentShareGrant : anchors legacy account scope
    DocumentShareGrant "1" --> "1" ProposalDocument : references exact document
    PartnerAccount "1" --> "0..*" PartnerAccessEvent : performs access
    DocumentShareGrant "0..1" --> "0..*" PartnerAccessEvent : attributes
```

## Interpretation

The E3/project lifecycle entities remain conceptual. CR-03 entities match `institutions`, `partner_accounts`, `document_share_grants`, and `partner_access_events` in `src/partner_schema.sql`. `DocumentShareGrant.documentId` refers to one uploaded `proposal_documents` record; it does not grant access to the surrounding proposal or a funded project. The accepted project version remains explicit and must not be inferred from recency. See [domain and data contracts](../design/domain-and-data.md).

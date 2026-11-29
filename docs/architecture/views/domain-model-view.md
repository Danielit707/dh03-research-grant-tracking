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
    class SponsorDecision {
        +DecisionId id
        +ProposalVersionId proposalVersionId
        +DecisionOutcome outcome
        +DateTime recordedAt
    }
    class ProjectDeliverable {
        +DeliverableId id
        +String title
        +Date dueDate
    }
    class ProjectDeliverableVersion {
        +VersionId id
        +int sequence
        +StorageReference objectRef
        +ContentHash hash
        +DateTime uploadedAt
    }
    class ProjectMilestone {
        +String id
        +String title
        +Date dueDate
        +String status
    }
    class ProjectImportantDate {
        +String id
        +String title
        +Date dueDate
        +String status
    }
    class ProjectChange {
        +String id
        +String category
        +JSON beforeSnapshot
        +JSON proposedSnapshot
        +String status
        +Boolean reviewRequired
    }
    class ProjectMembership {
        +String projectId
        +String userId
        +String role
        +Boolean active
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
    class ProjectDeliverableShareGrant {
        +String id
        +String institutionId
        +DateTime grantedAt
        +DateTime revokedAt
    }

    Proposal "1" --> "1..*" ProposalVersion : has immutable versions
    Proposal "1" --> "0..*" ProposalDocument : has uploaded documents
    Proposal "1" --> "0..1" FundedProject : origin of (activation)
    FundedProject "1" --> "1" ProposalVersion : accepted basis
    Proposal "1" --> "0..*" SponsorDecision : sponsor outcomes
    SponsorDecision "*" --> "1" ProposalVersion : exact decision basis
    FundedProject "1" --> "0..*" ProjectDeliverable : tracks
    FundedProject "1" --> "0..*" ProjectMilestone : monitors
    FundedProject "1" --> "0..*" ProjectImportantDate : deadlines
    FundedProject "1" --> "0..*" ProjectChange : controlled changes
    FundedProject "1" --> "0..*" ProjectMembership : scoped access
    ProjectDeliverable "1" --> "1..*" ProjectDeliverableVersion : immutable file versions
    ProjectDeliverableVersion "1" --> "0..*" ProjectDeliverableShareGrant : exact-version grants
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

The model includes the E3 proposal lifecycle and the CR-03 project-sharing extension. `SponsorDecision` and `FundedProject.acceptedProposalVersionId` retain the award basis; `ProjectDeliverableVersion` has independent private bytes and version-scoped grants. The separate proposal-document grant still refers to one `proposal_documents` record and does not grant access to its surrounding proposal. See [domain and data contracts](../design/domain-and-data.md).

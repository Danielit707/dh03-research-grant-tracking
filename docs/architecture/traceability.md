# Requirements-to-Architecture Traceability

Requirement identifiers refer to the [functional requirements](../functional-requirements.md). An ADR or contract indicates an architectural response; implementation/test evidence is listed separately below and in [CR-03 run evidence](../evidence/cr03-test-run.md). The original architecture PoCs remain **NOT EXECUTED** unless a row below records a targeted application test.

| Requirement(s) | Capability | Architectural response / design location | Validation evidence |
| --- | --- | --- | --- |
| US-001–005 | Opportunity registration, proposal creation/maintenance, search | AD-01, AD-02; [domain/data](design/domain-and-data.md), [interfaces](design/interfaces.md) | Contract tests; authorization policy open |
| US-006–010 | Document upload, required-document completeness, versions, retrieval, decision/version association | AD-03, AD-04; [domain/data](design/domain-and-data.md), [lifecycle/runtime](design/lifecycle-and-runtime.md) | PoC-02; **NOT EXECUTED** |
| US-011–018 | Completeness, finance/academic/compliance review, outcome/comment, variable approvals, pending actions, revision requests | AD-02, AD-07; [interfaces](design/interfaces.md), [security](design/security.md) | Transition and assignment tests; workflow applicability open |
| US-019–023 | Submission authorization/record, sponsor feedback/outcome, visible status/actions | AD-03, AD-07; [lifecycle/runtime](design/lifecycle-and-runtime.md), [domain/data](design/domain-and-data.md) | Verify guards and exact submitted-version reference; unexecuted |
| US-024 | Funded project activation from awarded proposal | AD-05, AD-07; [lifecycle/runtime](design/lifecycle-and-runtime.md) | PoC-03; **NOT EXECUTED** |
| US-025–029 | Milestones, deliverables, important dates, project status, overdue items | AD-05, AD-06, AD-07; [domain/data](design/domain-and-data.md), [lifecycle/runtime](design/lifecycle-and-runtime.md) | Date/reminder tests; thresholds open |
| US-030–034 | Controlled project changes, review, preservation of original values, history, re-review | AD-03, AD-05, AD-07; [domain/data](design/domain-and-data.md), [interfaces](design/interfaces.md) | Before/after, approval and invalidation tests; rules open |
| US-035–038 | Status/review/deadline notifications and date views | AD-06; [lifecycle/runtime](design/lifecycle-and-runtime.md), [interfaces](design/interfaces.md) | PoC-04; **NOT EXECUTED** |
| US-039–041 | Resource-scoped access and authentication service | AD-02; [security](design/security.md) | PoC-01; **NOT EXECUTED** |
| US-042–043, US-046 | Operational/portfolio reports and search | AD-01, AD-02; [interfaces](design/interfaces.md), [security](design/security.md) | Query, authorization and metric definitions open |
| US-044–045 | Authorized history and recording significant lifecycle events | AD-03; [domain/data](design/domain-and-data.md), [security](design/security.md) | Verify event coverage, actor/time/version references; unexecuted |
| US-047–049 | Closure readiness, formal closure, retained closed history | AD-03, AD-07; [lifecycle/runtime](design/lifecycle-and-runtime.md), [domain/data](design/domain-and-data.md) | Closure guard/history tests; evidence policy open |

## Quality driver traceability

| Quality driver | Related requirements | ADR(s) | Scenario |
| --- | --- | --- | --- |
| Security | US-039–041 | AD-02 | [QA-01](quality-scenarios.md#qa-01--security-reject-access-to-another-pis-proposal-ad-02) |
| Traceability | US-008–010, US-020, US-032–033, US-044–045, US-049 | AD-03, AD-05 | [QA-02](quality-scenarios.md#qa-02--traceability-retrieve-the-exact-submitted-version-ad-03-ad-04) |
| Data integrity | US-016, US-019, US-024, US-031, US-047–048 | AD-04, AD-05, AD-07 | [QA-03](quality-scenarios.md#qa-03--integrity-reject-activation-without-prerequisites-ad-05-ad-07) |
| Maintainability | Cross-cutting | AD-01 | [QA-04](quality-scenarios.md#qa-04--maintainability-preserve-module-boundaries-ad-01) |
| Operational resilience | US-035–038 | AD-06 | [QA-05](quality-scenarios.md#qa-05--resilience-email-outage-does-not-lose-committed-notification-ad-06) |
| Performance | US-005, US-046; document requirements | AD-04 | [QA-06](quality-scenarios.md#qa-06--performance-structured-lookup-and-document-handling-ad-04) |
| Evolvability | US-041 and simulated integration scope | AD-01, AD-02 | [QA-07](quality-scenarios.md#qa-07--evolvability-substitute-identity-and-sponsor-adapters-ad-01-ad-02) |

Detailed role rules, retention policy, lifecycle conditions, provider choices, and measurable service targets have unresolved dependencies; see [project status](project-status.md).

## CR-03 rules

| Rule ID | Required behavior | ADR / design decision | Specific implementation | Specific test |
| --- | --- | --- | --- | --- |
| CR03-01 | Resolve an active partner identity separately from institutional users. | AD-02 refined; AD-08; [security design](design/security.md) | [`authenticate_partner`](../../src/partner_identity.py); `main.current_partner` in [`main.py`](../../src/main.py) | `test_partner_can_list_and_download_deliverable_shared_with_their_institution`; unauthenticated and institutional route boundaries in `test_partner_cannot_view_internal_note_or_download_unshared_deliverable` |
| CR03-02 | Only an authorized PI or assigned coordinator may share a specific document with an active institution. | AD-02 refined; AD-08 | [`PartnerSharingService.share_document`](../../src/partner_sharing.py); `POST /documents/{document_id}/shares` in [`main.py`](../../src/main.py) | `test_partner_cannot_view_internal_note_or_download_unshared_deliverable` (non-owner PI receives 403); `test_partner_can_list_and_download_deliverable_shared_with_their_institution` |
| CR03-03 | A partner account may list/download documents shared with its institution, while another institution receives no access. | AD-08; [component/interface view](views/component-and-interface-view.md) | [`PartnerSharingService.list_partner_documents`](../../src/partner_sharing.py), [`get_partner_download`](../../src/partner_sharing.py) | `test_partner_can_list_and_download_deliverable_shared_with_their_institution` (same-institution colleague allowed; South institution denied) |
| CR03-04 | Internal verification notes, proposal records, and unshared documents are not visible to a partner. | AD-02 refined; AD-08; [sequence/state view](views/partner-sharing-sequence-state.md) | `main.current_principal` separate from `main.current_partner`; partner routes expose only document metadata and bytes | `test_partner_cannot_view_internal_note_or_download_unshared_deliverable` |
| CR03-05 | Revoke a grant and deny subsequent list/download requests without deleting grant history. | AD-03 refined; AD-08 | [`PartnerSharingService.revoke_share`](../../src/partner_sharing.py) and grant predicates in `list_partner_documents` / `get_partner_download` | `test_revoked_share_is_removed_from_partner_list_and_download` |
| CR03-06 | Record partner listings, downloads, and denials with actor/resource/outcome/time. | AD-03 refined; AD-08; [data/runtime view](views/partner-data-runtime-view.md) | `partner_access_events` in [`partner_schema.sql`](../../src/partner_schema.sql); event writes in [`partner_sharing.py`](../../src/partner_sharing.py) | `test_partner_can_list_and_download_deliverable_shared_with_their_institution`; `test_partner_cannot_view_internal_note_or_download_unshared_deliverable` |
| CR03-07 | Preserve E3 proposal workflow and historical permissions/data across CR-03 schema changes. | AD-01 maintained; AD-04 refined; AD-07 maintained | [`Database.initialize`](../../src/database.py) adds partner schema and migrates old account grants; [`ProposalService.submit_proposal`](../../src/service.py) unchanged | `test_e3_submission_and_history_survive_additive_partner_schema_reinitialization`; `test_legacy_account_grants_migrate_without_widening_to_the_whole_institution`; existing `tests/test_proposal_submission.py` suite |
| CR03-08 | Activate a funded project only from a fully verified award, register project-specific deliverable metadata, and expose that metadata only alongside an explicitly shared document. | AD-05 maintained; AD-07 maintained; AD-08 refined | [`ProjectService.activate`](../../src/project_service.py), [`ProjectService.add_deliverable`](../../src/project_service.py); `funded_projects` and `project_deliverables` in [`partner_schema.sql`](../../src/partner_schema.sql); safe partner listing in [`PartnerSharingService.list_partner_documents`](../../src/partner_sharing.py) | `test_verified_award_becomes_project_deliverable_shared_only_with_partner` |

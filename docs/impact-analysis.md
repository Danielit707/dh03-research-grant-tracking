# CR-03 Impact Analysis

## Scope and evidence basis

CR-03 adds multi-institution collaboration while preserving the E3 proposal-submission and coordinator-verification workflows. This repository did not include a separate instructor E3 feedback log. The feedback actions below therefore map to the E3 limitations, security boundaries, and regression expectations already recorded in `docs/evidence/known-limitations.md`, the E3 architecture notes, and the existing tests; no unrecorded stakeholder approval is claimed.

## What changed and what stayed intact

| Area | Changed for CR-03 | Kept intact / boundary |
| --- | --- | --- |
| Process | An assigned coordinator records a sponsor outcome for the verified submitted version; activation requires the latest recorded outcome to be AWARDED for that exact version. Project members can upload/version project PDFs and share/revoke one version with an active partner institution. | The sponsor decision is a synthetic coordinator entry, not an external sponsor integration. E3 proposal workflows and submitted-version history remain unchanged. |
| Data | `partner_schema.sql` adds `sponsor_decisions`, `funded_projects.accepted_version_id`, `project_deliverable_records`, immutable `project_deliverable_versions`, project-scoped grants, and access events. | Existing proposal document and grant tables/history remain intact; no project share is inherited by later file versions. |
| Modules | `ProjectService.record_sponsor_decision` and `activate` enforce the decision/version gate and write activation audit; upload/version methods use `LocalDocumentStore`; `PartnerSharingService` scopes project file grants and downloads. | `ProposalService`, institutional identity, private storage, and E3 endpoints retain their responsibilities. Partner routes do not expose proposal IDs or internal verification notes. |
| Access rules | The partner sees a project/deliverable label only beside a version with an active exact-version grant for its institution. Every version is separately shared; revocation removes only that grant. | Project-wide sharing and note access do not exist. Partner tokens do not authenticate institutional routes. |

## Capability status

Status meanings: **Implementado** = present in code and locally tested; **Simulado** = present only as a synthetic/demo adapter or data; **Diseñado** = architecture/contract exists but runtime behavior is absent; **Pendiente** = neither completed runtime behavior nor accepted evidence is present.

| Capability | Status | Evidence / boundary |
| --- | --- | --- |
| Opportunity browsing, proposal draft/submission, required document upload/versioning | Implementado | `src/service.py`; E3 regression suite |
| Coordinator assignment, completeness verification, corrections and resubmission | Implementado | `src/service.py`; existing E3 integration tests |
| Local partner institution/account records and demo identities | Simulado | Synthetic seed/account in `src/database.py`; separate bearer map in `src/main.py` |
| Institution-scoped document grant and revocation | Implementado | `PartnerSharingService.share_document` / `revoke_share`; CR-03 tests |
| Partner list/download of currently shared proposal documents | Implementado | `PartnerSharingService.list_partner_documents` / `get_partner_download`; CR-03 tests |
| Deny internal verification notes and unshared/cross-institution documents | Implementado | Separate partner auth boundary and CR-03 denial tests |
| Preserve E3 proposal, audit, and membership history during CR-03 schema initialization | Implementado | Additive migration regression test |
| Production institutional SSO, partner onboarding, and account lifecycle | Pendiente | Demo token mappings are not production identity |
| Sponsor decision recorded against the exact submitted version and award-gated project activation | Simulado | `ProjectService.record_sponsor_decision` and `activate`; coordinator-entered synthetic sponsor decision, accepted version reference, audit event, and negative award-gate regression. No real sponsor integration/evidence. |
| Independent project deliverable PDF upload, immutable versioning, version-specific partner grants/revocation | Implementado | `project_deliverable_records`, `project_deliverable_versions`, grant/event tables, routes, and integration test. |
| Project and partner workspace controls in browser UI | Pendiente | These operations currently use documented API routes. |
| PostgreSQL/object storage deployment | Diseñado | Existing AD-04; runtime uses SQLite and local private files |
| Notification outbox persistence | Implementado | Submission commits the outbox record with its state change. |
| External email delivery | Pendiente | Delivery worker and email adapter do not exist. |
| Malware scanning, encryption/key management, backup, recovery, and retention operations | Pendiente | Local demo limits remain in `docs/evidence/known-limitations.md` |

## E3 feedback carried forward

| Recorded E3 concern / feedback theme | CR-03 response |
| --- | --- |
| Do not mistake demo authentication for production SSO. | Partner and institutional token maps are separate and documented as simulated; production SSO is explicitly pending. |
| Protect confidential information through server-side role and resource checks. | Grant creation checks institutional role plus proposal membership; list/download checks active partner identity, institution, document, and grant. Negative tests exercise internal-note, unshared-document, and cross-institution denial. |
| Preserve traceability for document/lifecycle operations. | Grants retain grant/revocation actors and timestamps; `partner_access_events` records listing, downloads, and denials. Denial commits before returning 404. |
| Keep implementation claims aligned with evidence and defer unresolved production work. | Capability status and limitations distinguish the implemented demo award/deliverable API from pending standalone project-file upload, project UI, and production infrastructure. |
| Avoid regressions in the E3 workflow and stored history. | A regression test initializes/migrates CR-03 tables, checks proposal/audit/membership counts, and then submits an E3 proposal successfully. A migration test confirms prior account-scoped grants are not widened to all accounts at an institution. |

The details and rule-to-code/test mapping are in [CR-03 traceability](architecture/traceability.md#cr-03-rules). Architecture decisions are indexed in [docs/architecture](architecture/README.md).

The full user-story-level status inventory is [capability-status.md](architecture/capability-status.md). Many non-CR-03 DH-03 requirements remain pending; this impact analysis does not claim the entire 49-story product scope is complete.

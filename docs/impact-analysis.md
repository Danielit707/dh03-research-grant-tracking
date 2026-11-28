# CR-03 Impact Analysis

## Scope and evidence basis

CR-03 adds multi-institution collaboration while preserving the E3 proposal-submission and coordinator-verification workflows. This repository did not include a separate instructor E3 feedback log. The feedback actions below therefore map to the E3 limitations, security boundaries, and regression expectations already recorded in `docs/evidence/known-limitations.md`, the E3 architecture notes, and the existing tests; no unrecorded stakeholder approval is claimed.

## What changed and what stayed intact

| Area | Changed for CR-03 | Kept intact / boundary |
| --- | --- | --- |
| Process | An authorized PI or assigned coordinator can grant one uploaded document to a named active partner institution; the institution's authenticated accounts can list/download it; an authorized institutional user can revoke the grant. | Proposal creation, required-document upload, submission, coordinator claim, verification, correction, resubmission, and proposal authorization continue through the existing E3 process. No partner action changes proposal lifecycle state. |
| Data | `partner_schema.sql` adds `institutions`, `partner_accounts`, `document_share_grants`, and `partner_access_events`. Grants carry document/proposal, target institution, scope, grant actor, and revoke history. `Database.initialize` additively migrates the earlier account-grant schema. | Proposal, membership, document-version, snapshot, and audit tables are not replaced by CR-03. Existing account-scoped grants are migrated with `share_scope='ACCOUNT'`; new shares use `share_scope='INSTITUTION'`. File bytes remain in `LocalDocumentStore`. |
| Modules | `partner_identity.authenticate_partner` resolves a separate `PartnerPrincipal`; `PartnerSharingService` owns share, revoke, list, and download authorization; `main.py` exposes the four CR-03 routes. | `ProposalService`, institutional `identity.authenticate`, `LocalDocumentStore`, and the E3 endpoints retain their existing responsibilities. Partner routes do not call proposal-detail or verification-note service methods. |
| Access rules | Grants are per document and institution, checked server-side on each list/download; the institution and account must be active. Denied downloads return the same 404 for unknown/unshared resources and commit a denial event. | No project-wide, proposal-wide, or note-level sharing exists. Partner tokens do not authenticate institutional routes. Revocation does not erase grant/access history. |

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
| Project activation and project-specific deliverable sharing | Pendiente | No funded-project entity or project-deliverable module exists in this app slice |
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
| Keep implementation claims aligned with evidence and defer unresolved production work. | Capability status and limitations distinguish implemented demo behavior from simulated identity, designed deployment, and pending project/production capabilities. |
| Avoid regressions in the E3 workflow and stored history. | A regression test initializes/migrates CR-03 tables, checks proposal/audit/membership counts, and then submits an E3 proposal successfully. A migration test confirms prior account-scoped grants are not widened to all accounts at an institution. |

The details and rule-to-code/test mapping are in [CR-03 traceability](architecture/traceability.md#cr-03-rules). Architecture decisions are indexed in [docs/architecture](architecture/README.md).

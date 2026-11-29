# CR-03 Impact Analysis

## Scope and evidence basis

The repository began with the E3 proposal/document flow and CR-03 partner-sharing foundation. This completion adds the remaining local DH-03 lifecycle workflows while preserving E3 submission, document history, and authorization boundaries. This repository did not include a separate instructor E3 feedback log. The feedback actions below map to E3 limitations, security boundaries, and regression expectations already recorded in evidence, architecture notes, and tests; no unrecorded stakeholder approval is claimed.

## What changed and what stayed intact

| Area | Changed for CR-03 | Kept intact / boundary |
| --- | --- | --- |
| Process | Opportunity registration, role-based proposal review, sponsor submission/clarifications/decision, award-gated activation, project milestones/dates/deliverables, controlled changes, reports, history, and closure are now represented. | Sponsor submission/decision and notifications are simulated local workflows, not external sponsor or mail integrations. E3 proposal ownership, submission snapshots, and historical document versions remain intact. |
| Data | `partner_schema.sql` retains exact-version partner grants/access events; `lifecycle_schema.sql` adds institutional role assignments, review steps, project state/members, milestones, dates, before/after change snapshots, audit events, and closure records. | Migrations are additive and backfill current projects. Existing proposal document/grant history remains intact; new file versions inherit no partner grant. |
| Modules | `ProjectLifecycleService` implements project dashboard, dates, changes, reporting, history, stakeholder assignment, and closure gates. `ProjectService` retains sponsor/version activation and deliverable storage; `ProposalService` handles search, updates, versions, and review routing; `/workspace` exposes browser controls. | E3 service boundaries and private file storage remain. Partner routes expose only explicitly shared deliverable versions and safe metadata. |
| Access rules | Resource authorization is checked against role and project/proposal relationship; stakeholders can be scoped to assigned projects. Partners are separately authenticated and can only list/download actively granted exact versions for their institution. | No project-wide partner access exists. Synthetic demo bearer credentials are not production authentication. |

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
| Project and partner workspace controls in browser UI | Implementado | `src/static/workspace.html` provides lifecycle and partner sharing controls. |
| PostgreSQL/object storage deployment | Diseñado | Existing AD-04; runtime uses SQLite and local private files |
| Notification outbox persistence | Implementado | Submission commits the outbox record with its state change. |
| External email delivery | Pendiente | In-app notifications exist; delivery worker and email adapter do not exist. |
| Malware scanning, encryption/key management, backup, recovery, and retention operations | Pendiente | Local demo limits remain in `docs/evidence/known-limitations.md` |

## E3 feedback carried forward

| Recorded E3 concern / feedback theme | CR-03 response |
| --- | --- |
| Do not mistake demo authentication for production SSO. | Partner and institutional token maps are separate and documented as simulated; production SSO is explicitly pending. |
| Protect confidential information through server-side role and resource checks. | Grant creation checks institutional role plus proposal membership; list/download checks active partner identity, institution, document, and grant. Negative tests exercise internal-note, unshared-document, and cross-institution denial. |
| Preserve traceability for document/lifecycle operations. | Grants retain grant/revocation actors and timestamps; `partner_access_events` records listing, downloads, and denials. Denial commits before returning 404. |
| Keep implementation claims aligned with evidence and defer unresolved production work. | Capability status separates local implemented/simulated workflows from pending production identity, sponsor, notification, storage, and operational integrations. |
| Avoid regressions in the E3 workflow and stored history. | A regression test initializes/migrates CR-03 tables, checks proposal/audit/membership counts, and then submits an E3 proposal successfully. A migration test confirms prior account-scoped grants are not widened to all accounts at an institution. |

The rule-to-code/test mapping is in [traceability](architecture/traceability.md). Architecture decisions are indexed in [docs/architecture](architecture/README.md).

The full user-story-level status inventory is [capability-status.md](architecture/capability-status.md). The local functional scope is implemented or simulated as marked there; production identity, sponsor, notification, storage, and deployment integrations remain pending.

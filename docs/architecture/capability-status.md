# DH-03 capability status

Status labels describe the local demonstration, not a production deployment: **Implementado** is exercised application behavior; **Simulado** means demo behavior backed by synthetic actors/integrations; **Diseñado** is documented without complete runtime behavior; **Pendiente** is a remaining scope gap.

| Stories | Status | Current evidence and boundary |
|---|---|---|
| US-001 | Implementado | Researcher or coordinator opportunity creation API and researcher-visible workspace form; reviewer roles are denied. Covered in tests/test_project_lifecycle.py. |
| US-002–003 | Implementado | PI proposal creation and draft editing remain available in src/service.py. |
| US-004–005 | Implementado | Coordinator draft maintenance, proposal search/filter, and project search/filter APIs. |
| US-006–008, US-010–011, US-018 | Implementado | PDF upload/versioning, completeness checks, coordinator verification, revision request/resubmission, and review-version binding. |
| US-009 | Implementado | Proposal document-version history endpoint returns prior versions. |
| US-012–017 | Simulado | Role-specific Finance, Academic, Ethics/Compliance, and coordinator review queues and decisions work with seeded demo identities. Identity is synthetic; academic routing uses document/characteristic heuristics. |
| US-019–020 | Simulado | Required institutional review gates and exact-version sponsor-submission event are enforced; no external sponsor integration. |
| US-021–023 | Simulado | Sponsor clarification request/response, decision record, lifecycle status, and in-app notification views work in the demo; no email delivery. |
| US-024 | Simulado | Exact-version award decision gates activation and creates a project; award input is synthetic. |
| US-025, US-027–029, US-038 | Implementado | Milestones, important dates, project dashboard, upcoming/overdue calculations, and pending action views; reminders are not scheduled delivery. |
| US-026 | Implementado | Technical/financial/other deliverables, independent versions, required flag, coordinator acceptance, and explicit partner sharing. |
| US-030–033 | Implementado | Scope/schedule/team/budget changes preserve before/after snapshots; coordinator review and project activity history are recorded. |
| US-034 | Implementado | Approved scope/budget changes trigger renewed institutional review; coordinator can record completion. |
| US-035–037 | Simulado | In-app notifications aggregate review and deadline actions; no scheduler, email/SMS provider, or delivery worker. |
| US-039–040 | Simulado | Role and relationship checks cover proposal/project routes; synthetic bearer identities are not production identity assurance. |
| US-041 | Simulado | Demo identity/token mapping and partner identity adapter; no production institutional identity provider. |
| US-042–043 | Implementado | Coordinator and Senior Management portfolio report endpoint with summary metrics and project/proposal filters. |
| US-044–045 | Implementado | Proposal submission/review/sponsor events and project audit history record lifecycle actor/time/resource/outcome. |
| US-046 | Implementado | Proposal and project search/status filters are exposed in service/API. |
| US-047–049 | Implementado | Closure readiness gates required milestones/deliverables, open dates/changes, renewed review; closure preserves project/audit history and blocks post-closure milestone/membership edits. |
| CR03-01–09 | Implementado | Explicit institution-scoped sharing, partner identity separation, version-level grants, revoke, denial auditing, and E3 migration/activation regression. See tests/test_partner_sharing.py. |
| Browser workspace | Implementado | /workspace provides project, review, reporting, closure, and partner-sharing workflows. |

## Cross-cutting boundaries

This local prototype uses SQLite, synthetic bearer credentials, and local private file storage. External identity, sponsor exchange, scheduled notifications, production document storage, deployment hardening, and operational monitoring remain **Pendiente**. Implementation status does not imply production readiness. See test evidence in docs/evidence/.

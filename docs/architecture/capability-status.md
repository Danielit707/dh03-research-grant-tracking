# Capability Status Against the DH-03 Scope

This table evaluates each user story in [functional-requirements.md](../functional-requirements.md) against the current local prototype. A story is **Implementado** only when its stated behavior is represented end to end; a narrower demonstration is noted but does not turn a broader story into a pass. **Simulado** means only a synthetic/demo adapter or data exists; **Diseñado** means documentation exists without runtime behavior; **Pendiente** means the scope is not complete in code and no accepted implementation evidence closes it.

| Story | Status | Current implementation / remaining boundary |
|---|---|---|
| US-001 | Simulado | Opportunities are seeded synthetic records; no opportunity registration workflow. |
| US-002 | Implementado | PI creates proposals from opportunities. |
| US-003 | Implementado | Draft proposals can be updated before submission. |
| US-004 | Pendiente | Coordinators can claim and review proposals; full proposal maintenance is not available. |
| US-005 | Pendiente | Opportunities are paginated; proposal search/filter is not implemented. |
| US-006 | Implementado | Required proposal documents accept validated PDF uploads. |
| US-007 | Implementado | Completeness is checked before submission and coordinator verification. |
| US-008 | Implementado | Revisions create immutable proposal-document versions. |
| US-009 | Pendiente | The PI workflow presents the latest document; a full prior-version retrieval UI/API is not provided. |
| US-010 | Implementado | Submission and verification audit details retain the document manifest used. |
| US-011 | Implementado | Coordinator checks proposal document completeness. |
| US-012 | Pendiente | No Finance Representative review role or workflow. |
| US-013 | Pendiente | No Chair/Dean approval workflow. |
| US-014 | Pendiente | No ethics/compliance reviewer workflow. |
| US-015 | Pendiente | Coordinator document verification has outcomes/comments; generalized reviewer approve/reject is absent. |
| US-016 | Pendiente | Conditional document requirements are seeded; review routing by proposal characteristics is absent. |
| US-017 | Pendiente | Coordinator assignment queue exists; generalized pending-review actions are absent. |
| US-018 | Implementado | Coordinator can request corrections and the PI can resubmit. |
| US-019 | Pendiente | Submission is gated by completeness, not a completed multi-role institutional approval chain. |
| US-020 | Pendiente | Internal submission is recorded; external sponsor submission tracking is absent. |
| US-021 | Pendiente | Sponsor clarification/revision tracking is absent. |
| US-022 | Simulado | An assigned coordinator records a synthetic sponsor decision against the submitted version; there is no sponsor integration. |
| US-023 | Implementado | Proposal state and workflow information are available to authorized users. |
| US-024 | Simulado | Award decision, exact submitted version, activation event, and project are checked/stored; sponsor evidence and decision are synthetic coordinator input. |
| US-025 | Pendiente | No project milestone model/workflow. |
| US-026 | Pendiente | Independent PDF deliverable records and immutable versions exist; explicit technical/financial categories, stakeholder policy, and acceptance workflow remain incomplete. |
| US-027 | Pendiente | A deliverable due date can be stored; general project dates and deadline operations are absent. |
| US-028 | Pendiente | Project list shows basic state; progress and pending-action views are absent. |
| US-029 | Pendiente | No overdue detection. |
| US-030 | Pendiente | No controlled project-change workflow. |
| US-031 | Pendiente | No project-change review workflow. |
| US-032 | Pendiente | No project-change snapshots. |
| US-033 | Pendiente | No project-change history beyond activation and deliverable records. |
| US-034 | Pendiente | Re-review rules for project changes are absent. |
| US-035 | Pendiente | Outbox records exist for some E3 operations; no notification delivery worker. |
| US-036 | Pendiente | No approver notification delivery. |
| US-037 | Pendiente | No scheduled project deadline reminders. |
| US-038 | Pendiente | Due dates can be listed with project deliverables; no general upcoming/overdue date view. |
| US-039 | Pendiente | PI/coordinator resource checks exist for implemented routes; full role catalog and all-resource matrix are not implemented. |
| US-040 | Pendiente | CR-03 partner isolation is implemented; system-wide security coverage across all roles/resources is incomplete. |
| US-041 | Simulado | Synthetic bearer-token identity maps are used; production identity provider is not integrated. |
| US-042 | Pendiente | No operational reports. |
| US-043 | Pendiente | No institutional portfolio reporting. |
| US-044 | Pendiente | Proposal audit history and project activation event exist; full project activity history is incomplete. |
| US-045 | Pendiente | Some submissions, verification, decisions, activation, and partner accesses are recorded; full lifecycle audit coverage is absent. |
| US-046 | Pendiente | Search/filter across proposals and projects is absent. |
| US-047 | Pendiente | No project closure readiness check. |
| US-048 | Pendiente | Project closure transition is absent. |
| US-049 | Pendiente | Post-closure retention behavior is not implemented or validated. |

## Evaluation 4 / CR-03-specific capabilities

| Capability | Status | Evidence |
|---|---|---|
| Separate active partner identity and institution scope | Implementado | `authenticate_partner`; partner-sharing integration tests. |
| Explicit share/revoke of one proposal document | Implementado | `PartnerSharingService`; share, denial, cross-institution, and revocation tests. |
| Explicit share/revoke of one project-deliverable version | Implementado | Version-scoped grant table/API; `test_project_deliverable_has_independent_versions_and_explicit_partner_grant`. |
| Block internal note, unshared file, and other-institution access | Implementado | Partner routes and negative tests. |
| Sponsor-award-version-gated project activation | Simulado | Synthetic coordinator decision route; regression test verifies the version and activation audit event. |
| E3 proposal submission and historical-permission migration | Implementado | Regression and legacy account-grant migration tests. |
| Partner grant administration and project workspace in the browser UI | Pendiente | These workflows are exposed through the API docs; the browser UI is E3-focused. |

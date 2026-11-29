# Architecture and Design

This directory is the structured architecture package for DH-03. The source proposal is [`../Propuesta Entregable 2.pdf`](../Propuesta%20Entregable%202.pdf). Decisions and technical contracts in this package are proposed design, not evidence of implementation.

## Artifact map

| File or directory | Purpose |
| --- | --- |
| [architecture-and-design.md](architecture-and-design.md) | Executive summary, architectural approach, and implementation sequence |
| [requirements-and-drivers.md](requirements-and-drivers.md) | Scope, functional requirements, quality drivers, and constraints |
| [quality-scenarios.md](quality-scenarios.md) | Seven measurable quality attribute scenarios |
| [adr/](adr/) | AD-01 through AD-08 |
| [views/](views/) | Editable Mermaid context, container, and domain-model views |
| [design/](design/) | Domain/data, lifecycle/runtime, interface, and security contracts |
| [project-status.md](project-status.md) | Open questions, risks, assumptions, and backlog |
| [traceability.md](traceability.md) | Requirement-to-architecture mapping |
| [capability-status.md](capability-status.md) | Implementado/Simulado/Diseñado/Pendiente status for every US-001–US-049 and CR-03 capability |
| [../impact-analysis.md](../impact-analysis.md) | CR-03 impact, feedback disposition, and capability status |
| [adr/AD-08-scoped-partner-document-sharing.md](adr/AD-08-scoped-partner-document-sharing.md) | Institution-scoped partner sharing decision and trade-offs |
| [component-and-interface-view.md](views/component-and-interface-view.md) | CR-03 runtime components and HTTP interfaces |
| [partner-sharing-sequence-state.md](views/partner-sharing-sequence-state.md) | Positive grant, access denial, and revocation flows |
| [partner-data-runtime-view.md](views/partner-data-runtime-view.md) | CR-03 relational records and local runtime data path |
| [validation/test-plan.md](validation/test-plan.md) | Four priority PoC specifications; all not executed |
| [validation/findings.md](validation/findings.md) | Evidence status and findings register |

## Status conventions

- **Proposed**: architectural recommendation from the draft, not yet accepted or implemented.
- **Open**: requires stakeholder confirmation or evidence.
- **NOT EXECUTED**: no test result is claimed.
- **Maintained / Refined / Replaced**: ADR disposition for the CR-03 increment; see each ADR header.
- **Implementado / Simulado / Diseñado / Pendiente**: capability status in [impact analysis](../impact-analysis.md).

The root [README.md](../../README.md) is the submission manifest and top-level navigation.


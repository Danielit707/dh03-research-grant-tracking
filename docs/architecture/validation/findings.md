# Validation Findings and Evidence Register

## Current result

No production/institutional PoC is complete. Local application integration tests exist, including the synthetic award/version/activation and independent project-file path; those are not represented as production integration results.

## Findings register

| ID | Item | Status | Finding / evidence |
| --- | --- | --- | --- |
| VAL-01 | PoC 1 — Resource-based access control (AD-02) | NOT EXECUTED as full PoC | Local tests cover selected PI and partner resource boundaries; the full defined setup including list/search leakage and approved anti-enumeration policy is not evidenced. See [test specification](test-plan.md#poc-1--resource-based-access-control). |
| VAL-02 | PoC 2 — Document versioning and historical reconstruction (AD-03, AD-04) | NOT EXECUTED as full PoC | Local tests cover immutable proposal versions and project-deliverable versions; full storage failure/recovery and historical reconstruction criteria are not evidenced. See [test specification](test-plan.md#poc-2--document-versioning-and-historical-reconstruction). |
| VAL-03 | App-level award-to-project activation (AD-05, AD-07) | PARTIAL — local synthetic integration test | `test_verified_award_becomes_project_deliverable_shared_only_with_partner` tests no-award and superseded-award denial, exact submitted-version retention, and activation audit. Real sponsor award evidence, a sponsor connector, and production PoC acceptance remain unverified. |
| VAL-04 | PoC 4 — Notification reliability (AD-06) | NOT EXECUTED | No outbox/worker failure-recovery test evidence attached. See [test specification](test-plan.md#poc-4--notification-reliability). |
| VAL-05 | Candidate quality-scenario measures | NOT MEASURED | Thresholds in [quality scenarios](../quality-scenarios.md) are proposed for review, not measured targets or results. |
| VAL-06 | CR-03 shared-deliverable access, denial, revocation, versioning, and E3 continuity | PASS — local automated suite | Latest focused/full counts, source fingerprint, environment, and command output are in [CR-03 test evidence](../../evidence/cr03-test-run.md). This is local prototype evidence, not production verification. |

## Evidence update protocol

When a PoC is run, replace its `NOT EXECUTED` status only with a recorded result and include:

- execution date and responsible tester;
- tested commit/build and environment/configuration;
- test data/setup and exact steps;
- expected and actual assertion results;
- evidence location (logs, test output, hashes, screenshots where useful);
- defects, deviations, and follow-up owner;
- whether any ADR or open risk changed as a result.

Do not remove a failed or blocked result; preserve it and document remediation/retest evidence. “Not executed” is an honest status, not a passing result.

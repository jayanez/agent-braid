# Tasks — Single-host question pilot

## Acceptance tests
- [ ] T001 (REQ-001 / SC-001): Attach one of two sessions with identical questions; assert that only the attached session is listed.
- [ ] T002 (REQ-002 / SC-002): Offer a question, a permission form and an unrecognized form; only the question may expose Reply.
- [ ] T003 (REQ-003 / SC-003): Submit twice during a delayed response; inspect the request count and the host, session and form ids. An invalid option produces no request.
- [ ] T004 (REQ-004 / SC-004): Answer in the native client before submission and disconnect during submission. Reconcile from the host. A failed list keeps delivery unknown; a settled form cannot be resubmitted.
- [ ] T005 (REQ-005 / SC-005): Use a sentinel in question and reply, inspect application-controlled exports and logs, and attempt access with a Loom read credential. Require zero sentinel matches and refusal.
- [ ] T006 (REQ-006 / SC-006): Remove the strand mapping; verify question delivery still works and no branch navigation is shown.

## Release checklist
- [ ] Record the candidate revision, observed host version and failed or unexecuted tests.
- [ ] Record owner disposition and independent review before release.

## Verification matrix
| Requirement | Scenario | Procedure |
|---|---|---|
| REQ-001 | SC-001 | T001 |
| REQ-002 | SC-002 | T002 |
| REQ-003 | SC-003 | T003 |
| REQ-004 | SC-004 | T004 |
| REQ-005 | SC-005 | T005 |
| REQ-006 | SC-006 | T006 |

Verification method: with a connected native OpenCode session submit one answer, then observe the original session resume. Record only version, outcome and redacted identifiers.
Boundary test: inject a network failure between submit and confirmation; ensure that a failed list request does not re-enable reply.

- [ ] T007 (REQ-007): Verify SC-007 on the candidate.

- [ ] T008 (REQ-008): Verify SC-008 on the candidate.

- [ ] T009 (REQ-009): Verify SC-009 on the candidate.

## Dated notes

- 2026-12-24: [req005-inbox-exception-note-20261224.md](req005-inbox-exception-note-20261224.md) records an exception to REQ-005 that owner decision 18 authorized for the pending-attention inbox of SPEC-061. It changes no text of this specification and no task above; T005 and SC-005 are unchanged.

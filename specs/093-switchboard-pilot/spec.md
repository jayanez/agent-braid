# Switchboard single-host pilot
## Purpose and scope
An operator answers an explicit pending human question from a connected OpenCode session. The pilot targets OpenCode v2.1.4 and its session-scoped form protocol.
## Requirements and acceptance criteria
- REQ-001: The optional interactive client must list questions only for sessions explicitly connected by the operator. Given two sessions with identical question text, answering one must leave the other pending.
- REQ-002: The adapter must expose Reply exclusively for pending human questions.
  Negative cases: unknown form types, permission requests and grants have no reply action.
- REQ-003: Each reply must target exactly one connected host, session and form.
  Validate the answer against the current form before submission. Permit at most one concurrent submission per client for this target.
- REQ-004: A settled form must leave the queue after successful reconciliation. If delivery is uncertain, disable resubmission until a session-scoped read confirms the form is still pending. Absence alone must never identify the respondent or prove local delivery.
- REQ-005: Agent Braid must retain question content only in volatile memory.
  Exclude question text and answers from Loom, replay, telemetry, application logs and exports. Reject a Loom read credential at every interactive endpoint. Host-owned storage is outside this boundary.
- REQ-006: The pilot must work without linking questions to Loom strands. Only a verified session and strand association may enable navigation to a branch.
## Out of scope
Other hosts, automatic replies, permission decisions and host installation are excluded. The viewer remains read-only.
## Risks and assumptions
An API declaration establishes a possible route. Native delivery, resumption and reconciliation require a version-bound host receipt before pilot release.

Format: Spec Kit feature specification with linked plan and acceptance tasks.

## Terminology
Pending means present in the latest successful authoritative list for the connected session. Unknown delivery means the client sent a request but lacks confirmation.

## Open questions
- Can a question opened in the native client be answered through the documented local connection and resume the original session? Record the version and redacted native receipt before enabling reply.

## Verification
See [implementation plan](plan.md) and [acceptance tasks](tasks.md).

## Acceptance scenarios
**SC-001:** Given two sessions with identical question text, when only session A is connected, then the pending list contains zero questions from session B. Covers REQ-001.

**SC-002:** Given a pending permission form, when the adapter classifies it, then zero reply controls are offered for that form. Covers REQ-002.

**SC-003:** Given two clicks before the host responds, when the client submits, then at most one reply is in flight for that host, session and form. Covers REQ-003.

**SC-004:** Given a lost response followed by a failed list request, when the client reconciles, then delivery remains unknown and retry stays unavailable. Covers REQ-004.

**SC-005:** Given sentinel text in a question and answer, when the operator inspects Agent Braid logs, exports and telemetry, then zero matches occur outside volatile interactive state. Covers REQ-005.

**SC-006:** Given a valid question without a strand mapping, when the operator opens the question, then reply is available while branch navigation is absent. Covers REQ-006.

**SC-007:** Given a connected client, when the operator disconnects, then the process exits and drops its question cache. Covers REQ-007.

**SC-008:** Given two sessions, when one is explicitly attached, then the other session cannot be targeted by its form identifier. Covers REQ-008.

**SC-009:** Given a revoked session, when the next authoritative read fails, then the queue is cleared and submission is unavailable. Covers REQ-009.

## Non-functional requirements
- REQ-007: The interactive client must discard its volatile question cache on disconnect.
- REQ-008: An unconnected session must be inaccessible even if its form identifier is known.

## Exit criteria
Each scenario requires a recorded pass, failure or pending result with candidate revision. A pending native observation cannot count as a pass.

- REQ-009: The interactive adapter MUST protect session privacy by clearing its volatile form and answer cache when access to a session is revoked.

## Authorities and scientific boundaries
The Constitution, GOVERNANCE.md and ADR 0032 govern this pilot. The observer remains read-only. No speed, quality or scientific outcome is inferred from host transport checks.
## Security and privacy
Volatile question content and isolated credentials are covered by REQ-005. The pilot decision is documented in [the boundary proposal](boundary-proposal.md).
## Host evidence
See [the native transport probe](probe.md). A scripted question resumed a native agent turn with a loopback model fixture. The operator comparison with answering in the native client remains open.

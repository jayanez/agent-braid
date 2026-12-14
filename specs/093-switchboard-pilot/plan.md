# Implementation plan — Single-host question pilot

## Technical context
Use session-scoped form list and reply operations in OpenCode v2.1.4. The interactive surface owns its own session-scoped authority; the observer interface remains read-only.

## Dependencies and failure handling
Run the native round-trip probe before adapter implementation. Stop the pilot if the host cannot bind the interactive client to the intended session. No migration of Loom credentials.

## Validation plan
Use the cases in [tasks](tasks.md) against the [specification](spec.md). Synthetic checks and native observation have separate outcomes. Record pending evidence explicitly.

## Architecture
- The local adapter module uses session-scoped form identifiers.
- Dependency: REQ-004 relies on an authoritative list response. Fallback: keep the submission outcome unknown.
- Risk: REQ-003 can misroute answers if display labels serve as keys. Verify using two simultaneous sessions with identical question text.

## Local comparison pilot
From a checkout, run `python3 -m agent_braid.switchboard --port PORT --session SESSION_ID` in an interactive terminal. Repeat the session option to attach more sessions on the same local OpenCode server. Enter the OpenCode password at the hidden prompt. Enter refreshes the list. Choose a question, choose one or more listed options as applicable and explicitly confirm. Press q to disconnect. The first observed pending questions keep their order across successful refreshes. The terminal pilot supports native question-tool option lists, including multiple fields; other form shapes have no reply action. Custom free-text answers remain available in OpenCode. No session discovery or background submission runs.

Compare one session-scoped choice here with answering in the native client. Record whether the operator identified the destination, needed the native session for context and observed the turn continue. Release and an interactive milestone depend on that comparison.

# ADR 0051: Pending-attention inbox in the activity viewer (draft)

> Draft kept in the feature folder. It is **not** an adopted ADR and is not listed in `docs/adr/README.md`. It moves to `docs/adr/0051-inbox-observer.md` in the single pull request that refreshes the authority snapshots (SPEC-094 T003), after the independent review of SPEC-061 T089.

- **Status:** Proposed — the owner authorized the SPEC-061 amendment on 2026-12-24 (decision 18). That is not acceptance of this text or of the design details.
- **Date:** 2026-12-24
- **Deciders:** the owner (decision 18 of 2026-12-24). Drafted by the tech lead agent (model: Claude Fable 5.2) under the owner's delegation of the same date; the draft is evidence of authorship by a model, not a decision of the owner.
- **Constitutional articles:** 0, 6, 11, 13, 14, 19, 20, 21, 24
- **Specification:** SPEC-061 inbox amendment (`specs/061-activity-viewer/amendment-inbox-20261224.md`); SPEC-094 for the hooks

## Context

ADR 0032 decides that the viewer is read-only: hook routes accept only observational events and answer with empty bodies, and network use is limited to one module that binds to loopback. On that basis SPEC-061 REQ-005 refuses `PreToolUse`, `PermissionRequest`, `UserPromptSubmit` and `Stop` and drops question text.

The owner asked on 2026-12-24 for a panel that tells the user which agents wait for a question, a message, a decision or an approval, and authorized the viewer to receive those events "solo como observador" and to show the text of a question "únicamente en memoria y si el usuario lo activa". The first version notifies and does not answer. Neither the viewer nor the companion plugin grants permissions.

The events that say "an agent waits for a person" are the decision events ADR 0032 refuses. A Claude Code HTTP hook's response body is read like a command hook's output, which is why ADR 0032 refused them.

## Decision

This ADR amends ADR 0032 in three points and leaves the rest in force.

1. **Decision 2 of ADR 0032, extended.** The existing hook route keeps refusing decision events. A second ingest route, `/hook/pending`, accepts a closed, reduced envelope that a separate forwarder process derives from `Stop`, `PreToolUse`, `PermissionRequest` and `Notification` inputs. The host never reads the viewer's response: the forwarder runs as a background hook of the SPEC-094 companion, discards the response and prints nothing, and the route's body is always empty. The viewer therefore still takes no part in a host decision.
2. **Decision 3 of ADR 0032, extended.** Network use gains one client module, the forwarder, which connects only to `127.0.0.1`, to the port of a running viewer of the same user, with the existing ingest credential read from its owner-only file. It has no other destination, no retry and no queue.
3. **Data held, extended.** The inbox holds, in process memory only: row type, tool name, salted identifiers, branch name for registered workspaces, and waiting time. Question text is held only when the user has turned it on both at the source and at the viewer; it is returned only by the inbox read route and is never part of a Loom event, a recording, a replay, an export, telemetry or a log. With both switches on, any client that holds the Loom read cookie can read it. The read route answers with `Cache-Control: no-store`, and the page keeps the text out of web storage, the page title and system notifications, so that the browser does not write it to disk. Answers are never read. These categories are added to the deviation table of the UI, security and privacy contract for owner review.
4. **No control.** The inbox has no route or page control with an effect on a host. Answering from the panel is a later, separate decision that would reuse the SPEC-093 guarantees. Permission approvals stay in the host in every version.
5. **Honest absence.** A row is removed only by a later event that proves it is no longer pending; otherwise it stays pending or is marked unconfirmed, never answered. When no event can arrive, the panel says it has no connection or no report, never that nothing is pending.

`executionAuthorization` stays `false` on everything the viewer emits.

## Alternatives considered

- **Accept the decision events on the existing hook route.** Rejected: a synchronous HTTP hook's response is read by the host, so a defect in the viewer could become a decision. A forwarder that discards the response removes that path.
- **A terminal client like Switchboard for Claude Code.** Not chosen for the first version: the owner asked for a panel in Loom, and Switchboard covers one other host and answers questions, which this version does not do.
- **Queue events while the viewer is closed.** Rejected: it would store pending matters, and with text on, question content, on disk.
- **Hook the plan-exit tool for exact plan rows.** Rejected: naming that tool in a plugin matcher changes how `/plan` behaves in the host.
- **Show question text by default.** Rejected by decision 18.
- **Remove rows by age.** Rejected: an unanswered question is what the panel exists to show.

## Consequences

- Positive: a waiting agent becomes visible in one place across sessions.
- Negative: one more route, one more module that opens a connection, and a new in-memory data category. More rows end as unconfirmed when the user has not also set up the viewer's own hooks, because the companion is limited to four events.
- Uncertain: which later events prove that a matter was resolved; whether background plugin hooks fire for all four events. The SPEC-094 probe settles both. If a background hook does not fire for an event, that handler is removed and the row type is shown as not observable; it is not replaced by a synchronous hook. The host enforces no timeout on background hooks and stops them at the end of a non-interactive run, so such runs can lose events.
- Compatibility: additive. The Loom event contract, replay, recording and export do not change.
- Security: residual risk as in ADR 0032: a process that holds the viewer's port while the viewer is down and a stale owner file remains receives the envelope and the bearer token. The envelope carries no text unless the user enabled it.
- Relation to SPEC-093: its REQ-005 excludes question text from Loom. Decision 18 is a later and more specific decision of the owner, so showing the text in the inbox is an exception the owner authorized, not a new meaning of REQ-005. A separate proposal records it as a dated note in SPEC-093, limited to this inbox. The exception is weaker than REQ-005 in one point, the read cookie, and the note says so. If the independent check of SPEC-061 T089 refuses it, the inbox ships without text.
- Research: none. The inbox makes no claim about saved time.

## Validation

SPEC-061 scenarios SC-037 to SC-047, including the sentinel test for question text and the three-session host acceptance; a security review by an agent that wrote none of the code. The decision is revisited if the host changes how hook responses are read for background hooks, if the acceptance is not met, or when answering from the panel is proposed.

## References

- Owner decisions 16 and 18 of 2026-12-24, recorded in `docs/development/plans/beta-owner-delegation-20261224.md`
- SPEC-061 and its inbox amendment; SPEC-093; SPEC-094
- ADR 0032, ADR 0050 (draft)
- Claude Code documentation, hooks page, as read on 2026-12-24

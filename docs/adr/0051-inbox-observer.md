# ADR 0051: Pending-attention inbox in the activity viewer

- **Status:** Proposed — the owner authorized the SPEC-061 amendment on 2026-12-24 (decision 18) and accepted, on the same date, new ADRs that do not touch the constitution (decision 9). That is not acceptance of this text or of the design details. The details were decided by the tech lead agent under the owner's delegation ([record](../../specs/061-activity-viewer/evidence/delegated-decisions-inbox-20261224.md)).
- **Date:** 2026-12-24
- **Deciders:** the owner (decisions 9 and 18 of 2026-12-24). Drafted and corrected by Claude Fable 5.2 agents and decided in its details by the tech lead agent (model: Claude Opus 5.6) under the owner's delegation of the same date, after an independent review. That is evidence of authorship and decision by models, not a decision of the owner.
- **Constitutional articles:** 0, 6, 11, 13, 14, 19, 20, 21, 24
- **Specification:** [SPEC-061](../../specs/061-activity-viewer/spec.md), [inbox amendment](../../specs/061-activity-viewer/amendment-inbox-20261224.md); [SPEC-094](../../specs/094-companion-notices/spec.md) for the hooks

## Context

ADR 0032 decides that the viewer is read-only: hook routes accept only observational events and answer with empty bodies, and network use is limited to one module that binds to loopback. On that basis SPEC-061 REQ-005 refuses `PreToolUse`, `PermissionRequest`, `UserPromptSubmit` and `Stop` and drops question text.

The owner asked on 2026-12-24 for a panel that tells the user which agents wait for a question, a message, a decision or an approval, and authorized the viewer to receive those events "solo como observador" and to show the text of a question "únicamente en memoria y si el usuario lo activa". The first version notifies and does not answer. Neither the viewer nor the companion plugin grants permissions.

The events that say "an agent waits for a person" are the decision events ADR 0032 refuses. A Claude Code HTTP hook's response body is read like a command hook's output, which is why ADR 0032 refused them.

A host probe ran on 2026-12-24 with probe plugins on Claude Code 2.1.358 on macOS arm64 ([receipt](../../specs/094-companion-notices/evidence/probe-20261224.md)). It fixed which fields the envelope can carry and which later events can prove that a matter is no longer pending. The consequences are in the decision below.

## Decision

This ADR amends ADR 0032 in three points and leaves the rest in force.

1. **Decision 2 of ADR 0032, extended.** The existing hook route keeps refusing decision events. A second ingest route, `/hook/pending`, accepts a closed, reduced envelope that `hook-check`, the read-only hook command of the main plugin (ADR 0050), derives from `Stop`, `PreToolUse`, `PermissionRequest` and `Notification` inputs. Every response on that route has an empty body and a status that is 204 or a refusal status, and a raw hook payload posted there is refused as an invalid envelope. The host never reads the viewer's response: the sender runs as a background hook of the SPEC-094 companion, discards the response and prints nothing. The viewer therefore still takes no part in a host decision. Identifiers are salted with the same per-instance key and input form on both routes, so that an event received on the existing route can match an inbox row.
2. **Decision 3 of ADR 0032, extended.** Network use gains one client: handlers H3 to H6 of `hook-check`. It connects only to `127.0.0.1`, to the port of a running viewer of the same user, with the existing ingest credential read from its owner-only file. It has no other destination, no retry and no queue. (Note of 2026-12-29: it no longer connects to `127.0.0.1`. It connects to a socket file in the private runtime directory of the viewer and opens no network connection. While the queue of the viewer is full it asks again until its deadline; it still sends at most one request.) No `view` subcommand is added for this; the code that posts may be its own module. Because `hook-check` answers only for a registered workspace that contains the hook `cwd`, only sessions inside a registered workspace report to the inbox, and the panel says so.
3. **Data held, extended.** The inbox holds, in process memory only: row type, tool name, salted identifiers, branch name, and waiting time. Question text is held only when the user has turned it on both at the source and at the viewer; it is returned only by the inbox read route and is never part of a Loom event, a recording, a replay, an export, telemetry or a log. Text means the question strings of one `AskUserQuestion` call and nothing else. With both switches on, any client that holds the Loom read cookie can read it. (Note of 2026-12-29: no longer the cookie alone. It also takes the [view key](../../specs/061-activity-viewer/contracts/ui-security-privacy.md) of an opened link, and without it the read route gives no row.) The read route answers with `Cache-Control: no-store`, and the page keeps the text out of web storage, the page title and system notifications, so that the browser does not write it to disk. Answers are never read. These categories are added to the deviation table of the UI, security and privacy contract for owner review. Until the security review of the inbox has decided the stale owner-file case named under Security below, the envelope carries no text at all.
4. **No control.** The inbox has no route or page control with an effect on a host. Answering from the panel is a later, separate decision that would reuse the SPEC-093 guarantees. Permission approvals stay in the host in every version.
5. **Honest absence.** A row is removed only by a later event that proves it is no longer pending; otherwise it stays pending or is marked unconfirmed, never answered. Only events the probe saw count as proof: a `PostToolUse` with the same tool-use identifier for a question, and `SessionEnd` for every row. Both reach the viewer only through its own hooks. A turn end is not proof. When no event can arrive, the panel says it has no connection or no report, never that nothing is pending.

`executionAuthorization` stays `false` on everything the viewer emits.

## Alternatives considered

- **Accept the decision events on the existing hook route.** Rejected: a synchronous HTTP hook's response is read by the host, so a defect in the viewer could become a decision. A background sender that discards the response removes that path.
- **A separate forwarder command of the main plugin.** Refused by the record of SPEC-094 T001: owner decision 16 names one command that the hook path may call, `hook-check`. It can be restored by a dated amendment if the owner names a second one; the envelope and the routes would not change.
- **A terminal client like Switchboard for Claude Code.** Not chosen for the first version: the owner asked for a panel in Loom, and Switchboard covers one other host and answers questions, which this version does not do.
- **Queue events while the viewer is closed.** Rejected: it would store pending matters, and with text on, question content, on disk.
- **Hook the plan-exit tool for exact plan rows.** Rejected: naming that tool in a plugin matcher changes how `/plan` behaves in the host.
- **Show question text by default.** Rejected by decision 18.
- **Remove rows by age, or at the end of a turn.** Rejected: an unanswered question is what the panel exists to show, and in the one probe session that looked (Claude Code 2.1.358, one denial and one interrupt), none of `Stop`, `PreToolUse`, `PermissionRequest`, `Notification`, `PostToolUse` or `SessionEnd` was seen afterwards.

## Consequences

- Positive: a waiting agent becomes visible in one place across sessions.
- Negative: one more route, one more place that opens a connection, and a new in-memory data category. Without the viewer's own hooks, a question, approval, attention or form row can only become unconfirmed, and it leaves only when the viewer restarts; with those hooks it also leaves when the session ends. Sessions outside a registered workspace are not reported.
- What the probe selected, on Claude Code 2.1.358: background plugin hooks fired on all four events, so the four handlers stay background handlers. The `PermissionRequest` and `Notification` inputs carried no tool-use identifier, so an approval cannot be matched to a later event and leaves only at `SessionEnd`. Of the notification types, `permission_prompt` (6.0 s after a request) and `idle_prompt` (60.1 s after a turn end) were seen; the other types and the row types `form` and `finished` are shown as "not observed on this host version". After one denial and one interrupt, none of `Stop`, `PreToolUse`, `PermissionRequest`, `Notification`, `PostToolUse` or `SessionEnd` was seen; the probe looked at no other event. A sleeping background handler was still alive after 15 s (O4.8).
- From the Claude Code documentation, not observed: the host enforces no timeout on background hooks and kills them at the end of a `-p` run, so such runs can lose events.
- Uncertain: that the tool-use identifier of the `PreToolUse` for a question equals the one of its `PostToolUse`; the probe logged field names and did not compare values. A mismatch leaves the row in place. Later host versions are not observed.
- Compatibility: additive. The Loom event contract, replay, recording and export do not change.
- Security: residual risk as in ADR 0032: a process that holds the viewer's port while the viewer is down and a stale owner file remains receives the envelope and the bearer token. With text on it would also receive question content. So the envelope carries no text until the security review of the inbox (SPEC-061 T095) has decided that case. (Note of 2026-12-25: a running viewer now holds a lock on its owner file, and the sender uses no file without that lock, so a stale file no longer leads to a send. What is left is listed in the amendment, as input for T095.)
- Relation to SPEC-093: its REQ-005 excludes question text from Loom. Decision 18 is a later and more specific decision of the owner, so showing the text in the inbox is an exception the owner authorized, not a new meaning of REQ-005. SPEC-093 is not edited: decision 18 authorizes the amendment of SPEC-061 and no other. The exception is recorded in a separate [dated note](../../specs/093-switchboard-pilot/req005-inbox-exception-note-20261224.md) in the SPEC-093 folder, limited to this inbox. The exception is weaker than REQ-005 in one point, the read cookie, and the note says so. (Note of 2026-12-29: the cookie and the view key. Both are Loom read credentials, so the exception stays, and it is narrower.) If the owner says no, the text switch is removed.
- Research: none. The inbox makes no claim about saved time.

## Validation

SPEC-061 scenarios SC-037 to SC-047, including the sentinel test for question text and the three-session host acceptance; a security review by an agent that wrote none of the code. The decision is revisited if the host changes how hook responses are read for background hooks, if the acceptance is not met, or when answering from the panel is proposed.

## References

- Owner decisions 9, 16 and 18 of 2026-12-24, recorded in the [delegation record](../development/plans/beta-owner-delegation-20261224.md)
- [Record of SPEC-061 T089](../../specs/061-activity-viewer/evidence/delegated-decisions-inbox-20261224.md), [record of SPEC-094 T001](../../specs/094-companion-notices/evidence/delegated-decisions-20261224.md) and the [host probe receipt](../../specs/094-companion-notices/evidence/probe-20261224.md)
- SPEC-061 and its inbox amendment; SPEC-093; SPEC-094
- [ADR 0032](0032-activity-viewer-companion.md), [ADR 0050](0050-companion-notices.md)
- Claude Code documentation, hooks page, as read on 2026-12-24

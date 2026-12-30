# SPEC-093 REQ-005: dated note of an owner-authorized exception (2026-12-24)

**Status: records an exception authorized by owner decision 18; changes no SPEC-093 text.** The specification file of SPEC-093 is not edited, here or elsewhere, for this. The note was drafted and corrected by Claude Fable 5.2 agents and decided by the tech lead agent (model: Claude Opus 5.6) under the owner's delegation of 2026-12-24, in the [record of SPEC-061 T089](../061-activity-viewer/evidence/delegated-decisions-inbox-20261224.md), item 14. It is not an owner decision; the owner's decision is quoted below.

**History.** The first draft proposed a clarifying paragraph inside the specification. A first review (revision r1) narrowed it to an exception. The record of T089 then decided that even a dated paragraph inside `spec.md` goes beyond the owner's words: decision 18 authorizes the amendment of SPEC-061 and no other. So this file is a note beside the specification, and the paragraph below is kept here, not there.

## The conflict

SPEC-093 REQ-005 says:

> Agent Braid must retain question content only in volatile memory. Exclude question text and answers from Loom, replay, telemetry, application logs and exports. Reject a Loom read credential at every interactive endpoint. Host-owned storage is outside this boundary.

Owner decision 18 of 2026-12-24 says, about the Loom inbox:

> Autorizo la enmienda de SPEC-061 para que el visor reciba esos eventos solo como observador, y mostrar el texto de la pregunta únicamente en memoria y si el usuario lo activa.

Read literally, REQ-005 forbids question text in Loom, and the [SPEC-061 inbox amendment](../061-activity-viewer/amendment-inbox-20261224.md) shows question text in a Loom panel when the user turns it on. The inbox is a Loom panel in the owner's own words ("Bandeja de entregas en Loom"), so the two texts do conflict. This is an exception to REQ-005, not a clarification of what it meant.

## What was decided

1. **Decision 18 covers the display.** It is the owner's own decision, it is later than SPEC-093 REQ-005 and more specific, and it names exactly this: question text in the Loom inbox, in memory only, when the user turns it on.
2. **Decision 18 does not cover editing SPEC-093.** It authorizes the amendment of SPEC-061. The exception is therefore recorded in this note, and the inbox amendment and ADR 0051 point here.
3. **Decision 18 does not cover narrowing REQ-005.** The first draft began: "This requirement governs content that Agent Braid obtains through the Switchboard adapter." That sentence would have limited REQ-005 for every future path by which question content reaches Agent Braid. The owner decided nothing of the kind. The sentence is dropped, and no text may limit REQ-005 in that way (item 15d of the record).
4. **The exception is weaker than REQ-005 in one point, and this note says so.** REQ-005 rejects a Loom read credential at every interactive endpoint. In the inbox, with both switches on, the Loom read cookie returns question text from `GET /pending`. (2026-12-29: no longer the cookie alone. It also takes the [view key](../061-activity-viewer/contracts/ui-security-privacy.md#the-view-key) of the opened link. It is still a Loom read credential, so the exception stays, and it is narrower.)

## The exception

> Exception authorized by the owner on 2026-12-24 (decision 18), limited to the pending-attention inbox of SPEC-061 (amendment of 2026-12-24). That inbox may show the text of a question that a Claude Code hook of the same user sends to it, under that amendment's REQ-040: off by default, on only by two explicit switches, held only in process memory, and absent from Loom events, replay, recordings, telemetry, logs and exports. When both switches are on, a client that holds the Loom read cookie can read that text from the inbox read route. Answers stay excluded everywhere. This exception applies to nothing else: REQ-005 keeps governing every other way in which question content reaches Agent Braid, and a Loom read credential still gives no access to a Switchboard endpoint.

(2026-12-29, a remark that does not change the words above: the client now also needs the view key of an opened link, see point 4. The cookie alone gives no text.)

Two limits were added by the record of T089:

- Text means only the question strings of an `AskUserQuestion` call: no option labels, no header, never an answer, and at most 2,000 characters.
- No text travels until the security review of the inbox (SPEC-061 T095) has recorded its decision on the stale owner file of ADR 0032. Until then the question text of the inbox stays unbuilt in effect: the envelope never carries it. (2026-12-29: [decided](../../docs/development/plans/security-review-inbox-20261229.md). It is built, off by default, and no release has it.)

## What stays the same

- Every sentence of REQ-005, and its scope.
- Volatile memory only, for both products.
- No question text or answer in Loom events, replay, telemetry, logs or exports. The inbox text travels only in `GET /pending` responses and is not a Loom event.
- Switchboard content never reaches the inbox, and the inbox never answers.
- SC-005 of SPEC-093 is unchanged and must still pass.

## What the inbox amendment carries because of this

"Memory only" also binds the browser. The amendment's REQ-040 and SC-040 require: `Cache-Control: no-store` on the inbox read route; no web storage of any kind for inbox data; no question text in the page title or in a system notification, which the operating system stores on disk; and a search of the browser profile for the sentinel in the acceptance.

## For the owner

One line goes to the owner's final list: the inbox can show question text under decision 18 although SPEC-093 REQ-005 excludes it from Loom; if the owner says no, the text switch is removed.

## How to undo

Delete this note, remove `--inbox-text` at both ends and drop SPEC-061 T092. Nothing is stored, so there is nothing to migrate.

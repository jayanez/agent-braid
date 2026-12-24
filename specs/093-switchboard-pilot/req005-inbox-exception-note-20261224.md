# SPEC-093 REQ-005: proposed note of an owner-authorized exception (2026-12-24)

**Status: proposal. It changes nothing by itself:** `spec.md` of SPEC-093 is not edited here. It was drafted by the tech lead agent (model: Claude Fable 5.2) under the owner's delegation of 2026-12-24. It is not an owner decision; the owner's decision is quoted below.

**Revision r1 (2026-12-24).** A second Claude Fable 5.2 agent that wrote neither this proposal nor the inbox amendment reviewed the first draft. It agreed narrowly and refused part of it. This text is the narrower one. The dated record of that check is SPEC-061 T089 and is not written yet; until it is, the question text of the inbox stays unbuilt.

## The conflict

SPEC-093 REQ-005 says:

> Agent Braid must retain question content only in volatile memory. Exclude question text and answers from Loom, replay, telemetry, application logs and exports. Reject a Loom read credential at every interactive endpoint. Host-owned storage is outside this boundary.

Owner decision 18 of 2026-12-24 says, about the Loom inbox:

> Autorizo la enmienda de SPEC-061 para que el visor reciba esos eventos solo como observador, y mostrar el texto de la pregunta únicamente en memoria y si el usuario lo activa.

Read literally, REQ-005 forbids question text in Loom, and the [SPEC-061 inbox amendment](../061-activity-viewer/amendment-inbox-20261224.md) shows question text in a Loom panel when the user turns it on. The inbox is a Loom panel in the owner's own words ("Bandeja de entregas en Loom"), so the two texts do conflict. The first draft called its paragraph a clarification of what REQ-005 meant. It is not: it is an exception.

## What the review decided

1. **Decision 18 covers the exception.** It is the owner's own decision, it is later than SPEC-093 REQ-005 and more specific, and it names exactly this: question text in the Loom inbox, in memory only, when the user turns it on. It also covers a dated note in SPEC-093 that records the exception.
2. **Decision 18 does not cover narrowing REQ-005.** The first draft began: "This requirement governs content that Agent Braid obtains through the Switchboard adapter." That sentence would have limited REQ-005 for every future path by which question content reaches Agent Braid. The owner decided nothing of the kind. The sentence is dropped.
3. **The exception is weaker than REQ-005 in one point, and the note must say so.** REQ-005 rejects a Loom read credential at every interactive endpoint. In the inbox, with both switches on, the Loom read cookie returns question text from `GET /pending`.

## Proposed text

Add one dated paragraph under REQ-005, leaving its sentences as they are:

> Exception authorized by the owner on 2026-12-24 (decision 18), limited to the pending-attention inbox of SPEC-061 (amendment of 2026-12-24). That inbox may show the text of a question that a Claude Code hook of the same user sends to it, under that amendment's REQ-040: off by default, on only by two explicit switches, held only in process memory, and absent from Loom events, replay, recordings, telemetry, logs and exports. When both switches are on, a client that holds the Loom read cookie can read that text from the inbox read route. Answers stay excluded everywhere. This exception applies to nothing else: REQ-005 keeps governing every other way in which question content reaches Agent Braid, and a Loom read credential still gives no access to a Switchboard endpoint.

## What stays the same

- REQ-005's own sentences, and its scope.
- Volatile memory only, for both products.
- No question text or answer in Loom events, replay, telemetry, logs or exports. The inbox text travels only in `GET /pending` responses and is not a Loom event.
- Switchboard content never reaches the inbox, and the inbox never answers.
- SC-005 of SPEC-093 is unchanged and must still pass.

## What the inbox amendment must add because of this

"Memory only" was not secured on the browser side in the first draft. The amendment's REQ-040 and SC-040 now also require: `Cache-Control: no-store` on the inbox read route; no web storage of any kind for inbox data; no question text in the page title or in a system notification, which the operating system stores on disk; and a search of the browser profile for the sentinel in the acceptance.

## What is still open

The dated record of the independent check (SPEC-061 T089), which names both models. If that record refuses the exception, the conservative option applies: this proposal is dropped, SPEC-093 stays as it is, and the inbox ships **without question text** (SPEC-061 T092 is not built). Neither outcome delays the pilot.

## How to undo

Remove the dated paragraph and build the viewer without `--inbox-text`. No stored data exists to migrate, because the text is never written to disk.

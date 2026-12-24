# SPEC-093 REQ-005: proposed clarification (2026-12-24)

**Status: proposal. It needs an independent check before it is applied.** It changes nothing by itself: `spec.md` of SPEC-093 is not edited here. It was drafted by the tech lead agent (model: Claude Fable 5.2) under the owner's delegation of 2026-12-24. It is not an owner decision.

## The conflict

SPEC-093 REQ-005 says:

> Agent Braid must retain question content only in volatile memory. Exclude question text and answers from Loom, replay, telemetry, application logs and exports.

Owner decision 18 of 2026-12-24 says, about the Loom inbox:

> Autorizo la enmienda de SPEC-061 para que el visor reciba esos eventos solo como observador, y mostrar el texto de la pregunta únicamente en memoria y si el usuario lo activa.

The decision authorizes an amendment of SPEC-061 and does not name SPEC-093. Read literally, REQ-005 forbids question text in Loom, and the [SPEC-061 inbox amendment](../061-activity-viewer/amendment-inbox-20261224.md) shows question text in the Loom page when the user turns it on.

## Proposed text

Add one dated paragraph under REQ-005, leaving its sentences as they are:

> Clarification of 2026-12-24. This requirement governs content that Agent Braid obtains through the Switchboard adapter. The pending-attention inbox of SPEC-061 (amendment of 2026-12-24) may show the text of a Claude Code question that the user's own hooks send to it, under that amendment's REQ-040: off by default, on only by two explicit switches, held only in process memory, and absent from Loom events, replay, recordings, telemetry, logs and exports. Answers stay excluded everywhere. A Loom read credential still gives no access to a Switchboard endpoint.

## What stays the same

- Volatile memory only, for both products.
- No question text or answer in Loom events, replay, telemetry, logs or exports. The inbox text travels only in `GET /pending` responses and is not a Loom event.
- Switchboard content never reaches the inbox, and the inbox never answers.
- SC-005 of SPEC-093 is unchanged and must still pass.

## What the independent check must decide

1. Whether decision 18 covers this clarification, given that it names SPEC-061 only.
2. Whether "Loom" in REQ-005 means the Loom event stream, which the inbox text never enters, or the whole viewer page, which it does enter.
3. Whether the two-switch rule and the memory-only rule are at least as strict as REQ-005 intends.

The check is done by a Claude Fable agent that did not write this proposal or the amendment (SPEC-061 T089). If it refutes any point, the conservative option applies: this proposal is dropped, SPEC-093 stays as it is, and the inbox ships **without question text** (SPEC-061 T092 is not built). Neither outcome delays the pilot.

## How to undo

Remove the dated paragraph and build the viewer without `--inbox-text`. No stored data exists to migrate, because the text is never written to disk.

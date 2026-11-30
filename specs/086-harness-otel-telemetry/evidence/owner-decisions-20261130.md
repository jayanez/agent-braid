# SPEC-086 owner decisions (2026-11-30)

Answers to the owner questions and the owner confirmation of the T002 Codex triage
([`t002-codex-review.json`](t002-codex-review.json), `ownerQuestions` and
`ownerConfirmations`). The owner (jayanez, founder) answered in a Claude Code session
through guided questions, each with options, consequences and a recommendation; every
answer was the recommended option. Some questions were asked together, so one label
answers several. The transcript is not stored in the repository. Labels are quoted
verbatim. These are direction decisions, not a review, acceptance or release; no code
is authorized and `executionAuthorization` stays false.

| Question | Answer | Effect |
|---|---|---|
| OQ-2 (S86-010) delivery guarantee | "Mismos ids, el receptor deduplica (Recomendado)" | Same span ids on every retry, no resend after a success response, a batch stays pending without an acknowledgement; a receiver may see a duplicate and drop it by id. REQ-006 and SC-007 amended; procedure_007 adds a test listener that withholds the acknowledgement. |
| OQ-1 (S86-005, S86-015) audit route | "Cambio estrecho de esa ruta (Recomendado)" | A narrow change to the `telemetry audit-logs` route only: read-only read without the retention pass, structured refusal, `executionAuthorization: false` everywhere. |
| OQ-3 (S86-006) unbound attempts | "Hueco marcado, sin sustituto (Recomendado)" | A flagged conformance gap with no substitute value, as OD-3 reads; H1 identity retention over bound records only, with the unbound count beside it. |
| OQ-6 (S86-001, S86-011) REQ-005 and REQ-006 texts | "Enmendar ambos (Recomendado)" | Dated amendment of REQ-005 (retitled "Local first, explicit derivation consent": the explicit derivation command is its consent, per OD-2) and REQ-006 (refers to REQ-014's loopback limit), with the matching `assurance.json` update in the same change. |
| OQ-4 (S86-013) AT-2026-004 | "Aceptar las cinco (Recomendado)" | At T015, amend AT-2026-004's capability delta from ingest to egress, keeping OD-7. |
| OQ-5 (S86-018) SC-001 disposition | same answer as OQ-4 | SC-001 disposition recorded as "amended", with these answers. This record is that dated disposition. |
| Loopback confirmation (S86-011) | same answer as OQ-4 | Export only to the literal addresses `127.0.0.1` or `[::1]`; `localhost`, other names, IPv4-mapped addresses, name resolution and proxies are refused. |

"Aceptar las cinco (Recomendado)" was one combined question covering SPEC-085 OQ-5 and
OC-1 and SPEC-086 OQ-4, OQ-5 and the loopback confirmation.

Amended texts (spec.md and the `assurance.json` mirror): REQ-005, REQ-006, SC-007.
Plan, tasks (T008, T009, T012, T013, T015) and validation plan (procedure_001,
procedure_004, procedure_007, procedure_011) follow these answers. Still open: OD-8
and the REQ-009 overhead limit (decision 11 of 2026-11-30).

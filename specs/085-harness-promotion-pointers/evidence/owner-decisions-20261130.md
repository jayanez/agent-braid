# SPEC-085 owner decisions (2026-11-30)

Answers to the owner questions and the owner confirmation of the T002 Codex triage
([`t002-codex-review.json`](t002-codex-review.json), `ownerQuestions` and
`ownerConfirmations`). The owner (jayanez, founder) answered in a Claude Code session
through guided questions, each with options, consequences and a recommendation; every
answer was the recommended option. Some questions were asked together, so one label
answers several. The transcript is not stored in the repository. Labels are quoted
verbatim. These are direction decisions, not a review, acceptance or release; no label
is moved and `executionAuthorization` stays false.

| Question | Answer | Effect |
|---|---|---|
| OQ-1 (S85-001) merge boundary | "Check de CI obligatorio (Recomendado)" | A required CI check on every pull request that touches the journal: the base journal is a prefix of the head journal, exactly one record is appended chained to the base tip, and the gates are re-evaluated against the base; a stale pull request is refused. |
| OQ-2 (S85-002) "approved on every axis" | "Una decisión T013 que cubra estratos (Recomendado)" | One approved SPEC-049 T013 decision in the same-scope registry, matching candidate and scope, covering a required set of strata named in the move's evidence, with no revoked cited evidence. REQ-006 and SC-006 amended. |
| OQ-3 (S85-004) corpus hash and staleness | "Hash del repo y cuenta final (Recomendado)" | The script reads the corpus hash from the SPEC-082 record in the repository, never from the caller; the view marks each pointer's evidence fresh or stale. |
| OQ-4 (S85-008) typed count | same answer as OQ-3 | The owner types the hard-regression count that stands after the SPEC-083 confirmation trials, from one named field bound by the summary hash, with the initial count shown alongside. Follow-up outside this change: SPEC-083's "15 trials" is to become n + 10 (SPEC-083 is not edited here). |
| OQ-6 (S85-012) effect list of a move | "Hace Git y PR; solo terminal (Recomendado)" | The owner script itself creates the branch, commit, push and pull request, with those effects listed and monitored; SC-009 and its assurance mirror widen to that effect list plus the save's `.lock` file and temporary file. |
| OQ-7 (S85-009) how the count is read | same answer as OQ-6 | The count is read from the controlling terminal only; a non-interactive run is refused. |
| OQ-5 (S85-010) telemetry boundary | "Aceptar las cinco (Recomendado)" | With telemetry off the pointer view writes nothing; with `--telemetry local` it writes only the user-local telemetry store. SC-008 amended. |
| OC-1 (S85-017) divergence rule | same answer as OQ-5 | Confirmed as written: equal hashes are aligned, including both empty; any other pair, including one empty side, is divergent. |

"Aceptar las cinco (Recomendado)" was one combined question covering SPEC-085 OQ-5 and
OC-1 and SPEC-086 OQ-4, OQ-5 and the loopback confirmation.

Amended texts (spec.md and the `assurance.json` mirror): REQ-006, SC-006, SC-008,
SC-009. Plan, tasks (T005, T008, T009) and validation plan (procedure_004 to
procedure_006, procedure_008, procedure_009) follow these answers. Still open: OD-7.

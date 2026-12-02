# SPEC-084 owner decisions, 2026-12-02 (fourth round)

Later on 2026-12-02 the owner answered the T007 question that `evidence/owner-decisions-20261202c.md`
left open: what a T004 blocked by the provider terms means for T007. The question was asked through
the HAR orchestrator session with options (a), (b) and (c). The label below is the owner's chosen
answer, quoted verbatim.

This record authorizes no gate run, no container, no credential use and no quota use.
`executionAuthorization` stays false.

## T007 after a blocked T004

Answer: "(a) T007 abierto (Recomendado)"

The owner's reading of ADR 0045 point 4, which says the substrate is recorded as infeasible if any
gate fails "or its evidence is missing or inconclusive": a gate blocked by the provider terms is not
a gate whose evidence is missing or inconclusive. ADR 0045 point 4 therefore does not record the
substrate as infeasible because of the blocked T004. Option (a) in
`evidence/owner-decisions-20261202c.md` requires this reading; by choosing (a), the owner adopts it.

Effects:

- T007 stays open (pending). It records neither feasible nor infeasible while T004 is blocked.
- Harbor runs no job. ADR 0045 still requires every gate before Harbor is used for any job, and
  T004 has not passed.
- Evaluation continues on the current laboratory path.
- Options (b), infeasible under OD-6 (a), and (c), a third "blocked" outcome by amendment, were not
  chosen.
- `evidence/t004-outcome.json` now cites this record for T007.
- tasks.md is not ticked.

## Where the reading is recorded

ADR 0045 is not edited. Its file is hashed by the assurance files of 24 specs, including SPEC-084,
SPEC-090 and SPEC-091, and the SPEC-090 and SPEC-091 files must not be recomputed by this
change. The reading is therefore recorded here only, as the SPEC-084 owner record of how ADR 0045 point 4 applies to a gate blocked by the provider terms.

## Still open

- T007 stays open until T004 reopens and runs, or the owner later chooses option (b) or (c) of
  `evidence/owner-decisions-20261202c.md`.
- Reopening T004 needs a new owner decision on the provider terms, with a new terms check (see
  `evidence/owner-decisions-20261202c.md`).

## Limits

- The owner decides as owner, not as an independent reviewer.
- The reading covers a gate blocked by the provider terms. It does not change how ADR 0045 point 4
  treats a failed gate, or evidence that is missing or inconclusive for another reason.

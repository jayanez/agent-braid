# SPEC-084 owner decisions, 2026-12-02 (third round)

On 2026-12-02 the owner answered the provider-terms check drafted under Q6
(`evidence/t004-terms-check-draft.md`). The question was asked through the HAR orchestrator
session and offered options B (ask Anthropic, recommended), C and A from the draft. The owner first
asked for a clarification. A second question explained that B meant the owner contacting Anthropic.
The owner then chose C. The label below is the owner's chosen answer, quoted verbatim.

This record authorizes no gate run, no container, no credential use and no quota use.
`executionAuthorization` stays false.

## Q6 follow-up. The provider-terms check for OD-3 (a)

Answer: "C: cerrar T004 bloqueado"

Effects:

- T004 is closed as blocked. The reason is that the provider terms are unresolved for proxied
  subscription use of the OD-3 (a) route (the draft's "What is unclear" section, points 0 to 3;
  point 4 is a design question).
- "Closed as blocked" means the blocked outcome is recorded in `evidence/t004-outcome.json` and the
  gate attempt ends there. In tasks.md, T004 stays unticked (open), as Q6 and the draft's option C
  describe. It reopens only by a new owner decision on the terms, for example after an answer from
  Anthropic (the draft's option B).
- The provider-terms check that tasks.md T004 requires is now recorded, with the result
  "unresolved: not shown to allow the route". Reopening T004 needs a new check.
- `evidence/t004-outcome.json` records the outcome: status `blocked`, reason `terms-blocked`, no
  authentication attempted, no credential, quota or container used, decided 2026-12-02.
- A blocked T004 is an outcome, not a failure (Q6, `evidence/owner-decisions-20261202b.md`). No failed
  T004 record is written. The planned record `evidence/t004-credential.json` stays a plan.
- `python3 scripts/har_harbor_gates.py --gate T004 --run` now refuses with reason `terms-blocked` and
  records nothing.
- The terms draft's status is `owner-decided-blocked`.
- Options A and B were not chosen. Q8 (the go for the credential use) is not asked while T004 stays
  blocked; it applies again if T004 reopens.
- tasks.md T004 is not ticked.

## Still open: what a blocked T004 means for T007

tasks.md T007 decides feasible or infeasible after T003, T006, T005 and T004. spec.md and tasks.md
define no consequence of a blocked T004. This record does not decide it.

Under Q6 and the draft's option C, T007 is open for now. The question is whether that interim
state stays (a), turns into infeasible (b), or gets its own outcome (c). ADR 0045 point 4 says that
if any gate fails, or its evidence is missing or inconclusive, the substrate is recorded as
infeasible. A blocked T004 has no credential evidence, so the ADR as written points towards (b).

Options:

- **(a) T007 stays open (pending).** This is the current interim state. T007 records neither
  feasible nor infeasible while T004 is blocked. Harbor is not used for any job, because ADR 0045
  requires every gate first. Work continues on the current laboratory path. It needs a recorded
  owner reading of ADR 0045 point 4 that a blocked gate is not "missing evidence", or an ADR
  amendment.
- **(b) T007 closes infeasible under OD-6 (a).** This is consistent with ADR 0045 point 4
  (missing evidence means infeasible). A blocked gate is treated like a failed one for the
  substrate: Harbor is recorded as infeasible for now, and evaluation stays on the current
  laboratory path. A later spec could reopen it. It revises Q6 ("an outcome, not a failure") and
  the option C wording ("T004 and T007 stay open").
- **(c) A third T007 outcome, "blocked".** An amendment to ADR 0045, spec.md and tasks.md that adds
  "blocked" next to feasible and infeasible, with its own consequence and reopening rule.

Recommendation (not a decision): (a). It keeps the Q6 meaning (blocked is not a failure) and needs
only a short owner reading of ADR 0045 point 4, not a spec amendment. It changes nothing in
practice, since Harbor already cannot run a job without T004. It leaves (b) or (c) for when the
owner wants to close the substrate question.

## Limits

- The owner decides as owner, not as an independent reviewer.
- The terms draft is research by the orchestrator, not legal advice.

## Later the same day

The owner answered the T007 question with option (a): `evidence/owner-decisions-20261202d.md`.

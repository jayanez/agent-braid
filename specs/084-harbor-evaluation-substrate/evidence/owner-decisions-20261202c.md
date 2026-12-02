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
  subscription use of the OD-3 (a) route (the draft's unclear points 0 to 2).
- `evidence/t004-outcome.json` records the outcome: status `blocked`, reason `terms-blocked`, no
  authentication attempted, no credential, quota or container used, decided 2026-12-02.
- A blocked T004 is an outcome, not a failure (Q6, `evidence/owner-decisions-20261202b.md`). No failed
  T004 record is written. The planned record `evidence/t004-credential.json` stays a plan.
- `python3 scripts/har_harbor_gates.py --gate T004 --run` now refuses with reason `terms-blocked` and
  records nothing.
- The terms draft's status is `owner-decided-blocked`.
- Options A and B were not chosen. Q8 (the go for the credential use) is moot while T004 stays
  blocked.
- tasks.md T004 is not ticked.

## Still open: what a blocked T004 means for T007

tasks.md T007 decides feasible or infeasible after T003, T006, T005 and T004. spec.md and tasks.md
define no consequence of a blocked T004. This record does not decide it.

Options:

- **(a) T007 stays open (pending).** T007 records neither feasible nor infeasible while T004 is
  blocked. Harbor is not used for any job, because every gate must pass first (ADR 0045). Work
  continues on the current laboratory path. T004 reopens only if the terms question is answered.
- **(b) T007 closes infeasible under OD-6 (a).** A blocked gate is treated like a failed one for the
  substrate: Harbor is recorded as infeasible for now, and evaluation stays on the current
  laboratory path. A later spec could reopen it.
- **(c) Amend the spec with a third T007 outcome, "blocked".** A spec and tasks amendment that adds
  "blocked" next to feasible and infeasible, with its own consequence and reopening rule.

Recommendation (not a decision): (a). It keeps the Q6 meaning (blocked is not a failure) without
amending the spec. It changes nothing in practice, since Harbor already cannot run a job without T004.
It leaves (b) or (c) for when the owner wants to close the substrate question.

## Limits

- The owner decides as owner, not as an independent reviewer.
- The terms draft is research by the orchestrator, not legal advice.

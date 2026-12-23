# HAR.4 parents: delegated decision of 2026-12-23

Decided by the tech lead agent under the owner's delegation of 2026-12-22
([delegation record](../../../docs/development/plans/har-owner-delegation-20261222.md), sections 1
and 2). Models: decision, Claude Fable 5.2; transcription and evidence collection, Claude Opus 5.6.
The pull request that carries this record needs an independent review before it merges. A first review
on 2026-12-23, by a model agent, had no blocking finding. It added procedure_008 to the reopen condition of
SPEC-086, which had named only procedures 004 and 009.

This is a decision of a model agent. It is not an answer, review or approval by the owner, the founder
or any other person. `executionAuthorization` stays false.

It applies condition 4 of
[HAR4-close-scope](../../../docs/development/plans/har-closure-order-20261222.md#har4-close-scope-what-har4-closes-with)
to the parents of SPEC-085, SPEC-086 and SPEC-092. This file is the only full copy. It is in SPEC-086
because that spec has the largest gap.

| Spec | Decision | State after the evidence was collected |
|---|---|---|
| SPEC-085 (#1589) | Closes only if one missing check passes; otherwise it moves to Deferred | The check did not pass. Moves to Deferred, state open |
| SPEC-086 (#1602) | Not closed. Moves to Deferred, state open | Unchanged |
| SPEC-092 (#1964) | Closes only if the `quick` profile and the seven named modules pass on the candidate and are recorded | See the dated run record in the SPEC-092 evidence folder. If it is absent or red, the parent is not closed |

## Reason

The closure order says that the exit criteria of a spec have to be true before its parent is written as
closed. The delegation says: "No rebajes un criterio, no ajustes contra datos ya medidos y no marques
como hecho algo que no se ejecutó."

A check that the named evidence files exist is needed but not enough: the validation plans and the exit
criteria name almost no file. So every procedure was read against its record.

## SPEC-085

Eleven of the twelve procedures have a record whose content meets the Pass column. One clause of
procedure_003 had none: each repository-controlled request for a move "states when, where and the exact
command". The decision asked for a repository search, with a fixed result in advance: if one request
lacks any of the three, the check fails, SPEC-085 goes to Deferred with its 12 ticked tasks pinned to
HAR.4, and no document is edited to make it pass inside the closing chain.

The search is in
[procedure-003-requests-20261223.json](../../085-harness-promotion-pointers/evidence/procedure-003-requests-20261223.json).
It did not pass, so the fallback applies. The
[evidence index](../../085-harness-promotion-pointers/evidence/evidence-index-20261223.md) lists every procedure.

The pending owner run on a real terminal is not the reason. No procedure and no scenario asks for a real
`/dev/tty`, push or pull request. Those three were not exercised, and the owner run stays pending.

**Reopen condition.** Each request that the search lists states when, where and the exact command, or
the owner decides on record which texts count as a request; then a new dated record of procedure_003
passes.

One question is only for the owner, and the exit package (step 7 of the closure order) has to list it: which
repository texts count as a request for a pointer move under procedure_003.

## SPEC-086

The exit criteria ask for obtained evidence for procedures 001 to 016. Missing:

1. **procedure_004.** Its Pass column asks for "at least one timed `execute_tool` child (a synthetic
   timed fixture if committed events have no times)", and it lists "a converter that emits only attempt
   spans" as a failure. The v0.1 converter emits no `execute_tool` span. `tests/test_harness_otel.py`
   asserts that there is none, [t012-h1-fixtures.json](t012-h1-fixtures.json) says that no fixture could
   meet the requirement, and the [measurement of 2026-12-17](h1-real-measurement-20261217.json) counts 0.
2. **procedure_009.** No obtained record names it as run. [t010.json](t010.json) says that T006 covers
   it, and `evidence/t006.json` was never committed. Tests exist in `tests/test_harness_otel.py`.
3. **procedure_008.** No record or test was found for a fixed v4 batch file compared with emission on
   and off. [t007.json](t007.json) and [t010.json](t010.json) cover only the route and the store. This item is
   secondary and does not carry the decision, but the exit criteria need it.
4. `evidence/t006.json` and `evidence/t018-launch.json`, planned in `tasks.md`, do not exist. The launch
   evidence of T018 is in the measurement of 2026-12-17.
5. The `quick` step of T010 was not run locally ([t010.json](t010.json), limits).

Clause zero does not cover item 1. It makes a negative H1 result a valid close under REQ-011. H1 was
measured and holds on the supplied records, and the owner adopted the mapping. Clause zero says nothing
about a procedure whose pass condition is not met.

The 18 tasks stay ticked and are pinned to HAR.4. The owner's adoption decision and ADR 0047 are not
changed.

**Reopen condition.** Reopen when procedure_004 is met, by converter support for timed tool events and a
synthetic timed fixture under a new owner authorization of code, or is amended by the owner in a dated
record; and procedure_009 has a record; and procedure_008 has a record of the fixed v4 batch comparison
with emission on and off, or a dated record names the test that covers it.

The HAR.4 closing pull request puts the same words in the Deferred description and in `docs/STATUS.md`, and step 4 posts
them as a comment on #1602.

## SPEC-092

All 17 procedures have a record and the capability report is in the repository. The exit criteria also
ask that seven named test modules "and the `quick` profile pass on the candidate", and
[t012.json](../../092-harness-integrity-guards/evidence/t012.json) says that `quick` was not run. It is an
offline command, so it is run and recorded. By the rule of the script itself, `quick` escalates here to the
effective profile `sensitive`, which includes the full test suite. The seven modules must also be
green in the CI of the pull request, with none skipped.

If the run fails for a cause that is not fixed and reviewed again before the merge, the parent is not
closed: it moves to Deferred with its 12 ticked tasks pinned to HAR.4.

## Alternatives discarded

- Closing the three parents on the file check and listing the gaps as known. It writes SPEC-086 as
  verified while a pass condition is not met, and SPEC-092 as passing a profile that was not run.
- Closing SPEC-086 under clause zero. It misreads clause zero and lowers procedure_004.
- Adding `execute_tool` spans now. That is new code without an owner authorization.
- Parking SPEC-085 for the pending owner run. No criterion asks for that run.
- Parking SPEC-092 without running `quick`. The evidence can be obtained and changes no criterion.
- Taking a green CI as the `quick` run. The criterion names the profile, so the command itself is run.

## Risk

- "Request for a move" is not defined in the validation plan. The search record states the reading used
  for each text.
- HAR.4 closes with two more specs outside its list of implemented specs.

## How to undo it

- SPEC-092: set its state to `open` in `docs/development/github-tracking.json` and apply.
- SPEC-085 or SPEC-086: when the reopen condition holds, a tracking pull request sets the milestone back
  to HAR.4 and the state to `closed` and removes the pins; the parent issue is moved back by hand.
- The evidence records are new files. A revert removes them.

## What forces a review

- The `quick` run or one of the seven modules fails, or a boundary sub-check is skipped.
- The search finds a request for a move without when, where or the exact command. This happened on
  2026-12-23; the fallback above is applied and the independent review must check the reading.
- A reviewer finds another procedure without evidence in SPEC-085 or SPEC-092.
- The owner amends procedure_004, authorizes the converter change, or says that the run on a real
  terminal is a condition for closing.
- A second agent disagrees. Then the more conservative option, Deferred, applies to the spec in dispute.

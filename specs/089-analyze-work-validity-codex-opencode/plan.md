# SPEC-089: Implementation plan

Written on 2026-12-29 with the [T001 record](evidence/t001-owner-decisions.md), which has the decisions and their reasons. This plan
gives the order and who writes what. It authorizes no session.

## Technical context and scope

The measurement reads `analyze-work` calls out of the event streams of three hosts and scores them with `scripts/spec069_scoring.py`, unchanged. The
product, the guidance, the tool texts and the frozen files of SPEC-069, SPEC-078 and SPEC-079 are not edited (REQ-003).

| Part | File | Where it is made |
|---|---|---|
| Decisions | `evidence/t001-owner-decisions.md` | this specification, T001 |
| Driver with the ledger, the preflight, the five checks around the scorer and the package check | `scripts/beta_measurement.py`, `tests/test_beta_measurement.py` (planned names) | a separate change, T002 |
| Protocol and author brief | `measurement-protocol.md`, `author-brief.md` | T003 |
| Prompts and references | outside the repository until the last session of the cycle; only hashes before | T004 |
| Freeze records, route trials, results | `evidence/` | T005 to T009 |

## Constitution check before research

- Articles 13 and 14: a declared result is not evidence. Every figure comes from a kept, redacted stream with its hash (REQ-006, REQ-012).
- Articles 19 and 20: the claim is limited to the domain in the specification, and negatives are published (REQ-004, REQ-006).
- Article 0 and clause zero: no execution authority; `executionAuthorization` stays false (REQ-007).
- No conflict with a MUST was found.

## Alternatives discarded

| Alternative | Why not |
|---|---|
| The rate over 30 sessions (24 of 30) as the first-attempt number | looser than the prompt count of the scorer |
| "Every repetition meets both numbers" alone | looser: three prompts could each miss once |
| Changing the scorer for the clause on all hosts | the scorer is frozen and pinned by other records; a check around it is enough |
| Loading the skill as the explicit invocation | it differs by host and gives the model the guidance |
| The prompts in the repository at the freeze | a public prompt can be read by whoever edits the product |
| The Lightning runner | needs SPEC-088, and adds nothing to this measurement |

## Design and compatibility

The order follows the beta plan: driver, prompts, protocol and scoring are fixed by hash, then the candidate, then the sessions.

1. T001 is not refuted and SPEC-079 T010 has converged.
2. T002 and T003 can go side by side. T004 writes the set.
3. T005 needs the owner's sign-ins. It pins the hosts and makes the first freeze record; then the candidate is fixed and published, the package check runs on
   it, and its record is made.
4. T006 authorizes and runs the route trials and makes the second record. Then come the authorization of the cycle, the preflights and the sessions (T007).
5. T008 scores and publishes. T009 is a second cycle, only if its conditions hold.

If a dependency fails: without SPEC-079 T010 no prompt is written; without a route a host is `unobserved` (REQ-005) and the threshold is not met (REQ-009);
with a failed package check there is no session.

## Validation strategy

The [validation plan](validation-plan.md) has one procedure for each scenario. The checks of T002 run on synthetic streams and fake hosts and start no
model. Negative controls are in every procedure.

## Human review and unresolved decisions

`human_review` is pending. The independent refutation of T001 is a check by an agent. The sign-ins, the terms of the providers and the reading of AXM-07 for an
API route are the owner's.

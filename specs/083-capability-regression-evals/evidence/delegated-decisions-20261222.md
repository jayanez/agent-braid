# SPEC-083: delegated decisions on T009 and T010 (2026-12-22)

Decided by the tech lead agent under the owner's delegation of 2026-12-22. The delegation, its
limits and the approved plan readings are in
`docs/development/plans/har-owner-delegation-20261222.md` (sections 1 to 6).

| Role | Model |
|---|---|
| Decision (tech lead agent) | Claude Fable 5.2 |
| Independent refutation (second agent) | Claude Fable 5.2, separate session |
| Transcription | Claude Opus 5.6 |

Label: `model`. These are delegated decisions. They are not an approval, a review or an answer of
the owner, the founder or any person. This record seals no registration, spends no ledger use, runs
nothing, ticks no task and closes no issue; `executionAuthorization` stays false. Where the two
agents differed, the more conservative option is the one written here, as the delegation requires.

Paths are relative to this spec folder unless they start with `docs/`, `agent_braid/`, `schemas/` or
`specs/`. Line numbers were checked on 2026-12-22.

| Decision | Subject | Second agent | Applied |
|---|---|---|---|
| S083-D5 | T009: parameters, and whether to seal | amend | with its amendments |
| S083-D6 | Claims that stay forbidden | amend | with its amendments |
| S083-D7 | T010: source of trials, or closure without them | amend | with its amendments |

S08x-D4 (amendment), S08x-D8 (stale issues) and S08x-O4 (open tasks move to Deferred with their
issues) also touch this spec. They are in
`specs/082-harness-task-qa-infra-controls/evidence/delegated-decisions-20261222.md`. Their effect
here: the T009 note of 2026-12-22 says that sealing and the ledger entry are not delegated; SPEC-083
moves whole to Deferred, where #1571, #1572, #1573 and the parent #1563 stay open, with T008 unticked
and not done; and a later dated line says that SPEC-082 OD-31 supersedes the SPEC-082 OD-14 wording of
the T009 note of 2026-12-15.

The acts below (files, issue moves, dated lines) happen in later pull requests of the plan. Each
one gets an independent review and is merged by the orchestrator agent under the owner's
authorization, by squash (`docs/development/plans/har-owner-delegation-20261222.md`, section 3 and
reading 1), without auto-merge (`docs/development/plans/har-closure-wave-plan-20261222.md`, "Waves").

## S083-D5: T009 is not sealed

**Question.** What does T009 seal, with which value and reason for each parameter, and is it sealed
now?

**Decision as applied.** T009 is not sealed and its box stays unticked. End state: "blocked on owner
act (seal and ledger entry); moved to Deferred, not done". #1572 stays open and moves to Deferred with
SPEC-083; it is not closed by hand (S08x-O4).

A dated line under T009 will say that the owner decision of 2026-12-13, to seal descriptive-only
after the SPEC-082 freeze, is neither carried out nor revoked by this cycle. Sealing and the ledger
entry are the owner's acts.

A later pull request writes `evidence/t009-preseal-parameters-20261222.json`, titled "proposal for
the owner's seal", with label `model`, the text "not a registration, not sealed, binds nothing" and
`executionAuthorization` false. It has no `sealSha256` and no `sealedAt`. It also says: "the owner
may change any non-fixed value at seal; a change made after any trial outcome exists should be
recorded with its reason".

Values fixed by the contract and the code (`contracts/regression-protocol.md:28-64`,
`agent_braid/harness_regression.py:44-53`):

| Field | Value |
|---|---|
| `format`, `class`, `split` | `braid-harness-regression-registration/v0.1`, `regression`, `private-holdout` |
| `margin`, `alpha` | `"0.10"`, `"0.05"` one-sided |
| `estimand`, `uncertaintyMethod`, `clusterLevel` | `mean-task-difference-v0.1`, `task-clustered-t-with-jeffreys-floor-v0.1`, `task` |
| `missingOutcomeRule` | `worst-case-primary-v0.1` |
| `confirmationRule` | `maxTasks` 5, `extraTrialsPerArm` 10, `dropThreshold` `"0.4"` |
| `infrastructure` | `maxArmRate` `"0.10"`, `maxArmDifference` `"0.05"`, `maxReruns` 2 |
| `sensitivity` | bootstrap with 10000 resamples and generator `pcg64-v0.1`; lineage `lineage-mean-t-v0.1` |

Proposed values, which the owner may change at seal:

| Field | Proposal | Reason |
|---|---|---|
| `registrationId` | `s083-reg-0001` | First registration |
| `tasks` | Every member of the private split (7 in batch 1), by `privateCommitment`; the `lineage` of each task is written "owner-supplied at seal" | No selection; the public repository holds only `lineageCount` 5 and no lineage per private task |
| `trialsPerArm` | 5 on every task | The minimum that REQ-010 names; more trials cannot give a verdict at 7 tasks |
| `reportedK` | `[1, 2, 3, 4, 5]` | Reporting every k leaves no room for selective reporting |
| `stoppingRules` | `d6-condition`, `quota-cap`, `infrastructure-threshold` | An unregistered stop refuses the analysis |
| `sensitivity.bootstrap.seed` | The first 128 bits, as an unsigned integer, of `sha256('braid-regression-bootstrap-seed/v0.1\|' + registrationId + '\|' + corpusManifestSha256 + '\|' + taskListSha256)`, given as a formula and not a value, because `taskListSha256` depends on the lineages | Nobody picks the seed |
| `powerAssumption` | `taskDifferenceSd` `"0.3"`, `margin` `"0.10"`, `alpha` `"0.05"`, `tasks` 7 | An assumption, not data; no power is claimed at 7 tasks, and the recorded 57 % is for 30 |
| `corpusManifestSha256` | The SHA-256 of the manifest frozen by SPEC-082 T016; unset while the status is `draft` | Contract field |
| `splitManifestSha256` | Suggestion only: `digest` of the `privateHoldout` object of the frozen manifest without `useCount` | The value that the private ledger uses is the only valid one |
| `pinnedProfileSha256` | Unset until a venue exists | It is the hash of the requested configuration |
| `baselineSha256`, `candidateSha256` | Unset; named in a variant record written before any trial of either variant on split tasks | They must differ |

The sheet lists two separate groups:

- (A) Prerequisites that follow from the contract and the code: baseline and candidate hashes that
  differ; the lineage of each task, supplied by the owner; a `pinnedProfileSha256`; a
  `splitManifestSha256` that the private ledger binds; task
  references that are members of that split; fewer than 5 uses and no `suspected-leak` or `refresh`
  entry; `sealedAt` before any attempt; the ledger `use` entry appended.
- (B) Recommendations to the owner, not conditions: seal only when a venue can run trials, because a
  use is spent even if nothing runs; build the private tasks first, because the present commitments
  are placeholders.

Open item for the comment on #1563: registration v0.1 has no field for the whole, analysis and clean
subsets, and the private tasks have no gap labels, so the subset reporting that SPEC-082 OD-31 asks
for has no place in the format yet.

**Reason.** The ledger entry lives in the private store, which the delegation does not open, and
section 6 of the delegation record leaves the seal with the owner. Sealing now would also spend one
of five uses of the split on a run that cannot happen, with placeholder commitments and no named
variants. Writing the free values down in public before any data makes a later change visible. It
does not have the force of a pre-registration.

**Alternatives discarded.**

- Seal now as descriptive-only: needs a write in the private store, spends a use, and has no
  variants, profile or runnable trial.
- Seal with public holdout tasks as split members: REQ-004 takes gate tasks from the private split
  only.
- More than 5 trials per arm: 70 trials already, with no verdict possible.
- A shorter `reportedK`: leaves room for selective reporting.
- A hand-picked seed: a chosen seed is a free parameter.
- A subset of the stopping rules: an unregistered stop refuses the analysis.

**Risk.** The sheet could be mistaken for a sealed registration. The suggested split hash may differ
from the one the private ledger uses. The owner decision of 2026-12-13 stays pending.

**How to undo it.** Delete the sheet and the dated lines and undo the move as S08x-O4 says. Nothing is sealed, so no
use is spent.

**What forces a review.** SPEC-084 is unblocked, or a laboratory path for SPEC-082 tasks is admitted
after 2027-01-14; the private split reaches 20 `qa-passed` tasks; the owner decides to seal; or the
private ledger shows another split hash.

**Checks.** `evidence/registration/` does not exist; the sheet has neither `sealSha256` nor
`sealedAt`; every fixed value equals the one in `harness_regression.FIXED`, and `sensitivity`, which is
not in that table, meets the check in `validate_registration`; every k is at most 5;
`powerAssumption.tasks` equals the number of listed tasks; the sheet has no lineage for a private commitment and no value for
`taskListSha256` or the seed; `useCount` in the SPEC-082 manifest is
still 0; T009 is unticked and #1572 is open in Deferred.

**Evidence.** `tasks.md:84-96` (T009 and its notes); `contracts/regression-protocol.md:28-64`
(fields and refusals) and `:66-83` (ledger); `agent_braid/harness_regression.py:33-58` (constants),
`:96-138` (`validate_registration`), `:151-155` (seal time), `:172-175` (`check_can_seal`) and
`:366-367` (`unledgered-use`); `spec.md:177-184` (REQ-010), `:295-297` and `:314-315` (power note);
`evidence/owner-decisions-20261213.md`; `specs/082-harness-task-qa-infra-controls/spec.md:470-479`
(SPEC-082 OD-31); `specs/082-harness-task-qa-infra-controls/evidence/t006-partition.json:127`
(placeholder commitments). The private ledger was not opened or looked for.

**What the second agent changed.** The first draft listed seven conditions that all had to hold
before a seal, one of which (an admitted venue) is in neither the spec nor the contract. A delegate
cannot add conditions to an owner act, so the list was split into (A) and (B). It also made the
sheet a proposal that binds nothing, marked the split hash rule as a suggestion, and asked for the
line on the owner decision of 2026-12-13.

## S083-D6: claims that stay forbidden

**Question.** Which claims does a descriptive registration on this corpus forbid, and which stay
forbidden after the SPEC-082 closure?

**Decision as applied.** The 20 items below are the `forbiddenClaims` list. They go, as
byte-identical lists dated and bound to the manifest SHA-256, into
`specs/082-harness-task-qa-infra-controls/evidence/t016-freeze.json` and into the pre-seal sheet,
and they are copied into the alpha exit packet.

For SPEC-082 batch 1:

1. That any task is `qa-passed`, or that H1 is met. The yield is 0 of 20.
2. That the 27 tasks are verified against exploits. The exploit agent is `not-run`.
3. That a private held-out split has been built, reviewed or checked for contamination. 7 tasks are
   pending.
4. That the holdout is identity-blind. It is private in content only.
5. That the tasks postdate any model's knowledge cutoff or are contamination-free. Every relation is
   "cutoff not stated".
6. Any statement about continuity or coordination work. The corpus is 37 of 37 `repair`.
7. That the adjudication is an independent review. The owner ruled as owner, and models drafted.
8. That the manifest passes full record validation. Two entries have no record.

For any descriptive SPEC-083 registration or report:

9. The words "noninferior", "inferior", "inconclusive", "pass", "no regression" or "regression
   detected" as a result. `descriptive-only` is not a verdict.
10. `promotionEligible` true, or any use of the numbers to activate, promote or select a harness
    variant.
11. A comparison of an interval with the 0.10 margin as a gate outcome.
12. Any power statement for fewer than 20 tasks.
13. Conclusions on the whole, analysis or clean subset. The format has no field for them and the
    private tasks have no gap labels.
14. That a descriptive report closes T010 or meets the exit criteria of SPEC-083.
15. Tuning a parameter, the task list or k after seeing descriptive numbers and reusing the same
    split without a new registration and ledger use.
16. That SPEC-049 T014 or SPEC-086 H1 data are SPEC-083 trials.

For this cycle:

17. That the owner froze the corpus, or that a manifest status `frozen` records an owner act. Any
    freeze in this cycle is a delegated decision labelled `model`.
18. That SPEC-082 T008, T012 or T013 are complete, ticked or approved. Their private scope is moved,
    not done.
19. That a closed issue or a closed milestone means approval, activation or an alpha exit.
20. That `t009-preseal-parameters-20261222.json` is a registration or a preregistration with force.
    It is an unsealed proposal.

**Reason.** Each item denies a claim that a recorded limit already rules out. One list in the freeze
record and the exit packet keeps a closed milestone from being read as a validated one.

**Alternatives discarded.** Leave the limits spread over several evidence files (a reader of the
freeze record would not see them); a shorter list with the verdict words only (misses contamination,
identity and exploit limits).

**Risk.** The list can go out of date if a later batch changes the facts. It is dated and bound to
the manifest hash for that reason.

**How to undo it.** Remove the `forbiddenClaims` blocks. No other record depends on them.

**What forces a review.** A task reaches `qa-passed`; the private split reaches 20 built and
reviewed tasks from a source outside the public inventory; or the owner records model cutoffs.

**Checks.** The two lists are byte-identical and have 20 items. No new file in this cycle has a key
named `result`, `verdict` or `promotionEligible` whose value is `noninferior`, `inferior`,
`inconclusive`, `invalid`, `blocked`, `descriptive-only` or true. "This cycle" means the closure of
SPEC-082 and SPEC-083.

**Evidence.** `spec.md:323-327` (`descriptive-only` does not close T010) and `:234-240` (descriptive
results only); `contracts/regression-protocol.md:204-225` (decision table);
`agent_braid/harness_regression.py:510-513`;
`specs/082-harness-task-qa-infra-controls/evidence/t006-partition.json:124` (private in content
only); `specs/082-harness-task-qa-infra-controls/evidence/t007-private-split.json:55` and
`specs/082-harness-task-qa-infra-controls/evidence/t013-contamination.json:15` (limits);
`specs/082-harness-task-qa-infra-controls/evidence/owner-decisions-20261213.md:110` (the owner decides
as owner, not as an independent reviewer).

**What the second agent changed.** It added items 17 to 20, the claims that this cycle itself makes
possible, and replaced a text search that could never pass (words such as "qa-passed" must appear in
the records) with the check on keys above.

## S083-D7: T010 ends without trials

**Question.** Where do the T010 trials come from, or how does it end without them, and what is the
exact end state?

**Decision as applied.** T010 ends without trials. End state: blocked (no admissible trial source
and no sealed registration), moved to Deferred, no verdict. The box stays unticked. #1573 stays open and
moves to Deferred with SPEC-083; it is not closed by hand (S08x-O4).

- No report in the format `braid-harness-regression-report/v0.1` is made, and nothing is written
  under `evidence/verdicts/`.
- A later pull request writes `evidence/t010-not-run-20261222.md`. It says that zero trial records
  exist; that T009 is unsealed; that SPEC-084 is blocked at T007; that the laboratory cannot run
  SPEC-082 tasks, because its Claude host allows only `Glob`, `Grep` and `Read` and that file is a
  SPEC-065 hash input, not to change before 2027-01-14T14:51:03Z; that SPEC-049 T014 and SPEC-086 H1
  data are not admissible; and that SPEC-083 therefore does not meet its exit criteria. The alpha
  exit packet repeats that last point.
- Development sessions and Codex spend for T010: 0.
- Recommendation to the owner, not a rule, on the order of trial sources: first SPEC-084, once its
  T007 block is lifted; second a laboratory bridge for SPEC-082 tasks, which needs a host change
  after the issuance lapses and a new SPEC-065 qualification that only the founder can issue. Either
  one also needs built private tasks, run ids issued by the run-id register and a seal strictly
  before the first attempt. A verdict also needs 20 informative private tasks.
- Dated note on REQ-011, in these words: "Open conflict for owner review (SPEC_KIT.md Authority):
  REQ-011 says a stopped run is inconclusive or invalid; contract §5 puts descriptive-only (step 3)
  before the quota stop (step 4), and the code follows the contract. This cycle changes neither text
  and states no precedence; no run exists to which the conflict applies."

**Reason.** The only way to get a verdict word now is to seal a registration and analyse zero
trials, which returns `invalid`. That would be a verdict made to close a task: it measures nothing,
spends a ledger use and needs a write in the private store. Recording the task as blocked and moved
keeps the criterion intact.

**Alternatives discarded.**

- Seal and compute `invalid` over zero trials: a manufactured verdict, outside the limits of the
  delegation.
- Record `blocked` as the verdict: in the contract that word means a recorded violation, and none
  occurred.
- Submit `not-attempted` records for every trial: fabricates trial records and gives
  `descriptive-only`, which does not close T010.
- Run trials on public holdout tasks: REQ-004 restricts gate tasks to the private split, and
  `qa-incomplete` tasks are not handed to regression use.
- Let the Claude host edit files now: its module is a SPEC-065 hash input while the qualification is
  in force.
- Tick T010 on a descriptive report: the exit criteria say that it does not close the task.

**Risk.** HAR.4 closes without the central deliverable of SPEC-083, and the exit packet has to say
so plainly. The parked tasks depend on two outside blocks (SPEC-084 and a new SPEC-065
qualification) that may not clear.

**How to undo it.** Undo the move as S08x-O4 says and delete the not-run record. Nothing was sealed, run or spent.

**What forces a review.** SPEC-084 T007 is unblocked; a laboratory bridge is admitted after
2027-01-14 with a new qualification issued by the founder; or the owner seals a registration and
trial records appear.

**Checks.** `evidence/verdicts/` does not exist; nothing under `evidence/` holds a record of the
format `braid-harness-trial-record/v0.1` other than the T004 synthetic fixtures, and no new file in
this cycle has that format; T010 is unticked with a dated line "blocked; moved to Deferred with its
issue #1573 open; no verdict"; no
commit in this cycle touches `agent_braid/harness_host_claude.py`.

**Evidence.** `tasks.md:97-103` (T010); `spec.md:190-193` (REQ-011) and `:321-327` (exit criteria);
`contracts/regression-protocol.md:204-218` (decision order); `agent_braid/harness_regression.py:40`
(what `blocked` means), `:349-350` (`trial-count-mismatch`), `:366-367` (`unledgered-use`), `:477`
(`interim-analysis`) and `:505-513` (`invalid` before `descriptive-only`);
`agent_braid/harness_host_claude.py:38-39` (allowed and denied tools);
`docs/development/plans/har-owner-packet-20261213.md:98-108` (SPEC-065 paths);
`specs/082-harness-task-qa-infra-controls/tasks.md:143-146` (SPEC-084 T007 closed "blocked");
`docs/development/SPEC_KIT.md:11-12` (conflicts need review, not an invented precedence rule).

**What the second agent changed.** The first draft said that the contract and the code govern until
the owner aligns the texts. That is an invented precedence rule, so the note above only records the
conflict. The second agent also replaced a text search that was already false on the day (the format
name also appears in SPEC-082 `evidence/t003.json`).

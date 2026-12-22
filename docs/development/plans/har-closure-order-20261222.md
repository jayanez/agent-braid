<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# HAR closure: order and conditions (2026-12-22)

Decided by the tech lead agent under the owner's delegation of 2026-12-22
([delegation record](har-owner-delegation-20261222.md), sections 1 to 5). Models: decision, Claude Fable 5.2; independent
refutation, Claude Fable 5.2 in a separate session; transcription, Claude Opus 5.6. Where the second agent asked for a
change, the more conservative option is the one applied, except where a reading the owner approved (section 5 of the
delegation record) settles the point.

These are decisions of a model agent. They are not an answer, review or approval by the owner, the founder or any other
person.

**Follow-up decisions of the same day.** Decisions O2 to O5 answer questions that the first version left open. They were
made under the same delegation and with the same models, before the first T021 session, and the more conservative text of the
second agent applies. Their effect is written in the steps below. "O2" to "O5" in this file mean these decisions and not the
dated obligations of the [alpha exit matrix](alpha-exit-matrix-20261222.md).

| Id | Subject | Record of the spec | Second agent |
|---|---|---|---|
| O2 | End state of every SPEC-080 task for each way cycle 2 can stop ([Step 5](#step-5-har3)) | [S080-D7](../../../specs/080-harness-skill-every-host/evidence/delegated-decisions-20261222.md) | amended |
| O3 | SPEC-080 moves whole to Deferred, with pins, if any of its tasks is unticked ([Step 5](#step-5-har3)) | [S080-D8](../../../specs/080-harness-skill-every-host/evidence/delegated-decisions-20261222.md) | stands, one addition |
| O4 | SPEC-082 and SPEC-083 move whole to Deferred with their open issues ([HAR4-close-scope](#har4-close-scope-what-har4-closes-with)) | [S08x-O4](../../../specs/082-harness-task-qa-infra-controls/evidence/delegated-decisions-20261222.md) | amended |
| O5 | The SPEC-050 delta model review is not run (step 2) | [S050-O5](../../../specs/050-braid-harness-adaptation/evidence/delegated-decisions-20261222.md) | refuted; its conservative option applies |

**Closing is tracking, not approval.** A closed issue, parent or milestone says that its end state is recorded with
evidence on `develop`. It approves, reviews, qualifies, activates, promotes and releases nothing, and it declares no exit
from research alpha. Every closing pull request says: "closure is tracking, not approval; executionAuthorization false".

The [wave plan](har-closure-wave-plan-20261222.md) says who works on what. This record says in what order the results merge
and what must be true first.

## Rules for every step

- One concern per pull request. Before the merge: an independent review of the diff by Claude Fable 5.2, in a session that
  neither decided nor implemented it, with no blocking finding; important findings fixed and reviewed again; every CI check of
  the pull request green (`validate`, CodeQL and, when its paths trigger it, the tracking source check); no conflicts. The
  orchestrator agent merges by squash under the owner's authorization (delegation record, section 3). **Auto-merge is never
  used.**
- Every pull request cites the delegation record by path. Nothing of this plan merges before that record is on `develop`.
- No pull request touches a file under `docs/adr`, `docs/theory`, `docs/architecture` or `schemas`, or one of the
  [twelve frozen SPEC-065 paths](har-owner-packet-20261213.md#3-pull-requests-and-merge-order) before 2027-01-14T14:51:03Z.
- Every tracking apply follows the same path: merge first; a read-only audit from a clean `develop` checkout; an apply with
  `--confirm-repository` and the `--plan-sha256` printed by that audit on the same commit; a second audit with no operation
  left. Only scoped applies are used until step 0 has merged. The full plan is not applied: on 2026-12-22 it held 99
  operations, among them reopening HAR.1, #611 and #865.
- Issues that change milestone are moved by hand before the apply. Milestone descriptions are edited by hand on GitHub,
  from the repository text, and read back.
- Each closing pull request adds exactly one title to `closed_milestones`.
- A red CI run is diagnosed before any retry.
- Codex spend outside SPEC-080 T021 and T023 is EUR 0.

## CLOSE-5-order. Order and conditions

**Question.** In what order, and under what conditions, are HAR.3, HAR.4 and the parent issues closed?

**Decision as applied.** The merge order below is fixed. Work on a later step may be prepared before, but it merges only
when its conditions hold.

| Step | Pull request | Conditions before it merges |
|---|---|---|
| Entry | The delegation record, the plan and the decision records | None of the later steps merges first |
| 0 | Tracking reconciliation: SPEC-048 and SPEC-065 to `closed`, HAR.1 added to `closed_milestones`, SPEC-048 out of `project_review_pending`, the test updated | It cites the owner records: [owner packet](har-owner-packet-20261213.md) decision 12 and section 5, and the HAR.1 row of [STATUS](../../STATUS.md) (line 266). It says that leaving `project_review_pending` follows from the closed issue and records no review. A closure without an owner record is listed as blocked, not inferred |
| 1 | SPEC-084: correction of the T007 record; literal re-read of the terms | [S084-1 and S084-2](../../../specs/084-harbor-evaluation-substrate/evidence/delegated-decisions-20261222.md) |
| 2 | SPEC-050: offline refresh, then the disposition record | [S050-T012](../../../specs/050-braid-harness-adaptation/evidence/delegated-decisions-20261222.md); the disposition record merges after the refresh. The delta model review is not run, with Codex or with Claude Code (O5): the laboratory host is the machine that holds the laboratory account, and the agent has no host outside it. The disposition record lists it under "Not obtained", and nothing is installed |
| 3 | SPEC-084 moves whole to Deferred, without task pins | S084-3 and S084-4 in the SPEC-084 record; step 1 merged |
| 4 | HAR.4 closing | [HAR4-close-scope](#har4-close-scope-what-har4-closes-with) below; #37 shows 0 open issues, apart from those that this pull request moves. It does not wait for HAR.3 |
| 5 | HAR.3 closing | [Step 5](#step-5-har3) below; #23 shows 0 open issues, apart from the SPEC-050 and SPEC-080 issues that this pull request moves |
| 6 | One documentation pull request for the HAR text that is still stale | Steps 4 and 5 merged. Known places: `ROADMAP.md` lines 631 to 664, `docs/tooling/HARNESSING.md`, `docs/development/SPEC_MILESTONE_INDEX.md` |
| 7 | Exit package, prepared as a draft | Each task listed as done, negative, inconclusive, blocked or moved, plus the owner-only items. No verdict is declared |

Step 0 has more to reconcile than those states. The audit of 2026-12-22 also reports that SPEC-065 T016, SPEC-080 T016 to
T023 and SPEC-086 T018 have no issue, and that #1529 (SPEC-080 T010) and #1555 to #1557 (SPEC-082 T009 to T011) are open
while their tasks are ticked. They are fixed by scoped applies, with one `--new-record-key` for each missing issue.

### Step 5: HAR.3

The HAR.3 closing pull request opens only when all of this holds:

1. Every open SPEC-080 task has a recorded end state. The start conditions, the budget and the release rule are in the
   [SPEC-080 record](../../../specs/080-harness-skill-every-host/evidence/delegated-decisions-20261222.md). The readings
   approved by the owner settle these cases:
   - T021 and T023 start on checkable conditions, without an owner line per batch and without the `/dev/tty` line.
   - Three passing batches, one per host, on one unchanged pair of skill and CLI count as the one confirmation iteration.
   - If T023 meets the fixed rule, the owner has accepted that exact candidate (same hashes) in advance and authorizes the
     alpha.10 tag, the pre-release and the `plugin-dist` push. The publication checks of the project must still pass. One of
     them is gate P-079 of the SPEC-080 record (S080-D6): SPEC-079 T009 and T010, which are owner acts, are closed with their
     evidence. The SPEC-079 tool change stays in the measured candidate and is not excluded; while either task is open,
     alpha.10 is not published.
   - If T021 uses up its iterations or sessions on scored results, T012 is recorded "not shipped" from the T021 stop
     record, and T013 and T015 follow.
   - If money or a provider limit stops T021, that is not a result. T012, T013, T015, T022 and T023 move to Deferred,
     unticked.

   Every other case has its end state in [the table below](#end-states-of-spec-080-o2).
2. **Stop rule.** If a SPEC-080 task has no end state for any other reason, HAR.3 is not closed. The task is listed as
   "blocked" in the exit package with the missing act named, and nothing is moved or relabeled to reach 0 open issues.
   Superseded on 2026-12-22 by O2 for the cases named in the table below: these cases now have a pre-declared end state and
   move with the spec. The stop rule still applies to any stop whose cause is not exactly one row of that table, while a batch
   is in flight, if T015 is blocked by a publication check that no row names, and if publication stopped part-way (a tag, a pre-release or a `plugin-dist` push exists without the other
   two and without a T015 record that says exactly what is public). The supersession counts only if it is on `develop` before
   the first T021 session. Otherwise cases A, E, F and J and the milestone of T018 and T021 keep the stop rule as first
   written.
3. The parent #879 (SPEC-067) is closed, through an earlier tracking pull request. Its 13 tasks are ticked, and the owner's
   approval of 2026-11-22 is recorded. Its `spec.md` still says that T012 and T013 are open (lines 9, 328 and 361). Those
   lines are **not** edited: the owner decided on 2026-12-13 (decision 11) not to edit that spec, because an edit would
   void the bound approval. The closing pull request lists them as known stale text.
4. SPEC-050 is parked in the same pull request, with its eleven pins and its carried text (S050-carry in the SPEC-050
   record).
5. #23 shows 0 open issues, apart from the SPEC-050 and SPEC-080 issues that this pull request moves, listed by number in it.
6. If every SPEC-080 task is ticked (cases G and I below), the spec stays in HAR.3 and its parent closes through the earlier
   tracking pull request. If any task is unticked, the spec moves whole in this pull request, as
   [the move below](#move-of-spec-080-o3) says.

#### End states of SPEC-080 (O2)

A task is ticked only when it ran to an end defined in its own text and its evidence file exists. A task that did not run, or
that stopped for money, a provider limit, a defect or a block, stays unticked with a dated line that names the state and the
stop record. T019 and T020 are ticked before any of these cases can start.

| Case | Ticked | Unticked, with this state |
|---|---|---|
| A. Driver or scorer defect after the T020 freeze | none | T021 "blocked (driver or scorer defect)"; T022 and T023 "not run"; T012, T013, T015 with nothing recorded; T018 "held-out leakage check not possible: no set" |
| B. Codex budget check, before or during T021 | none | T021 "blocked on the Codex cap"; the rest as A |
| C. Two voided batches in a row | none | T021 "inconclusive (declared limit)"; the rest as A |
| D. Cap used on scored batches | T021 "negative (development stop rule not met at cap)"; T012 "not shipped" from the T021 stop record; T013, T015 | T022 and T023 "not run: T021 freeze not reached"; T018 as A |
| E. T021 passed; T022 blocked (brief overlap, no session shown to be without tools, or rounds used up) | T021 | T022 "blocked" with the class and count only; T023 "not run"; T012, T013, T015 with nothing recorded; T018 as A |
| F. T021 and T022 done; the reserve is not covered before the T023 probe | T018, T021, T022 (set frozen and unspent) | T023 "blocked on the Codex cap"; T012, T013, T015 with nothing recorded |
| G. T023 ended by a probe finding, or the measured run started and S1 to S5 do not all hold (complete or not; a declared limit or budget stop in the measured run is "inconclusive") | all; T023 with its class, T012 "not shipped" | none |
| H. S1 to S5 hold, but a publication condition does not (SPEC-079 T009 or T010 open, or T013 cannot be completed without an edit of a digest input) | T018, T021, T022, T023; T012 "ship in alpha.10; publication blocked" | T013 and T015, "blocked" with the check named |
| I. S1 to S5 hold and alpha.10 is published | all; T013 only under the docstring rule of the SPEC-080 record, otherwise the case is H | none |
| J. T021 and T022 done; the T023 probe cannot start because a launcher condition other than the Codex reserve fails (C2, C5, C6 or C8) and is not cleared when this pull request would open | T018, T021, T022 (set unspent) | T023 "blocked (launcher condition `<id>`)"; T012, T013, T015 with nothing recorded |

- If the T023 reserve is not covered before T022, no author session starts and no set is written. T022 is then unticked, "not
  run: T023 reserve not covered", and T018 and the rest are as in case E.
- In cases F and J nobody runs a prompt of the frozen set, and no version, hash or condition is changed to make T023 start. The
  set stays usable only while every hash equals `evidence/t022.json`.
- In cases A, B, C, E, F, H and J the stop record and the Deferred row say: "the default build packages an unreleased harness
  skill; no build of develop is published until the owner decides". No third cycle, higher cap, new driver freeze or
  replacement T022 is decided under this delegation.
- Reopen condition for the Deferred row. A: an owner decision on a driver re-freeze or a new cycle. B and F: the owner raises
  the Codex cap, or a recorded price reading lowers the first-batch price or the reserve. C: an owner decision to run again when
  the provider limit is lifted. D: the owner opens a new cycle. E: the owner names an author or a new brief. H: the named check
  passes (for SPEC-079, T009 and T010 ticked) and the digests still equal `evidence/t022.json`. J: the named launcher condition
  holds again and every C2 hash still equals `evidence/t022.json`.

#### Move of SPEC-080 (O3)

Nothing moves when a stop happens; the issues stay open in HAR.3 with the stop record linked in a comment. If at least one task
is unticked, the HAR.3 closing pull request does this:

1. `docs/development/github-tracking.json` gives SPEC-080 the milestone `Deferred` and the state `open`, and pins each ticked
   SPEC-080 task to HAR.3 in the same change that adds HAR.3 to `closed_milestones`. There is no override for an open task, no
   state override and no cancellation record.
2. `tests/test_github_tracking.py` raises the pinned count by exactly the number of pins added, computed from `tasks.md` at the
   head of the pull request. It adds assertions: SPEC-080 is in Deferred, its pinned keys are exactly its ticked tasks and point
   to HAR.3, and every unticked task resolves to Deferred and open. The loop over the pinned keys is not edited.
3. The Deferred description, the parked-work table of `docs/STATUS.md` and the SPEC-080 row of
   `docs/development/SPEC_MILESTONE_INDEX.md` change in the same pull request.
4. After the merge, the open SPEC-080 issues and the parent are moved to Deferred by hand and read back. Then come the scoped
   audits of #23 and #24, the apply with the printed digest, and a second audit with no operation.

#### What the pull request writes

The pull request adds HAR.3 to `closed_milestones`, updates the HAR.3 rows of STATUS (lines 67 and 268) and rewrites the
milestone description: offline implementation complete; nothing qualified or activated; T012 human gates parked; the
SPEC-080 result exactly as recorded and, if the spec moved, that its open tasks are parked and not done. The HAR.2 row (line
267) gets at most a dated addition.

**Reason.** The correction of the SPEC-084 evidence goes early because later records cite it. The tracking drift is fixed
first because the current full plan would reopen closed work. HAR.4 does not depend on the alpha.10 measurement. HAR.3
does, and that measurement is the longest path and may end negative, so HAR.3 goes last. Small pull requests can be
reverted one at a time.

**Alternatives discarded.** Closing both milestones in one pull request (no partial revert); closing HAR.3 first (it waits
for SPEC-080); one full apply (it reopens closed issues); correcting HAR.1 inside another closing pull request (another
milestone, which needs its own cited decision); editing ADR text to remove stale status lines (it stales the assurance
records of 24 specs).

**Risk.** The dispositions of SPEC-080, SPEC-082 and SPEC-083 are decided in their own records and gate steps 4 and 5. The
tracking audit that runs on each push to `develop` fails today, so it is no signal until the drift is fixed.

**How to undo it.** Each step reverts on its own. A closed milestone or parent is reopened by removing its entry, or
setting the state to `open`, and applying. Issues moved by hand are moved back by hand.

**What forces a review.** A closure in step 0 without an owner record; a scoped audit with an unexpected operation (a
reopen, or a new issue that no `--new-record-key` names); a SPEC-080 task without an end state; or a CI failure that the
pull request does not explain.

**What the second agent changed.** It required the delegation record on `develop` before anything else, moved the four
SPEC-084 pins from step 3 to step 4 (the test fails otherwise), cited the owner records for step 0, removed auto-merge from
step 1 (this plan removes it from every step) and added the stop rule of step 5. It also asked that the owner merge the
delegation record and that missing owner lines for T021 and T023 block HAR.3. The approved readings 1 to 3 and 5 settle
those two points, and the stop rule covers what is left. On O2 it widened case G, added case J, tied T013 to the docstring rule
and required the dated supersession of the stop rule. On O3 it added the milestone index. On O5 it refuted the first answer,
which read "laboratory host" as the laboratory account only and would have run the review on the same machine.

**What the check against the repository changed.** The decision asked to correct the stale lines of the SPEC-067 `spec.md`
before closing #879. That contradicts owner decision 11 of 2026-12-13, so the lines stay and are listed. It also asked for
0 open issues before a closing pull request opens while that same pull request closed the parents. The parents now close
in an earlier tracking pull request, and the only exception is the SPEC-050 and SPEC-080 issues that move in the closing pull
request itself.

## HAR4-close-scope. What HAR.4 closes with

**Question.** How does HAR.4 close with its real scope once SPEC-084 is parked?

**Decision as applied.** HAR.4 closes with its actual scope, as HAR.2 did in #1642, in its own pull request after step 3.
That pull request changes only `docs/STATUS.md`, `docs/development/github-tracking.json`,
`docs/development/SPEC_MILESTONE_INDEX.md` and `tests/test_github_tracking.py`. It cites the delegation record and says "closed by the tech lead agent under delegation;
tracking closure, not approval; human_review pending; executionAuthorization false".

**Conditions before it opens.**

1. #37 shows 0 open issues, apart from the issues of the unticked SPEC-082 and SPEC-083 tasks and their two parents, listed by
   number in the pull request (O4).
2. Every open task of SPEC-082 and SPEC-083 has its own recorded disposition
   ([SPEC-082](../../../specs/082-harness-task-qa-infra-controls/evidence/delegated-decisions-20261222.md),
   [SPEC-083](../../../specs/083-capability-regression-evals/evidence/delegated-decisions-20261222.md)). Their
   parents #1546 and #1563 stay open in Deferred.
3. SPEC-083 T008 stays unticked, with the owner's record of
   [2026-12-01](../../../specs/083-capability-regression-evals/evidence/t008-not-done-20261201.md). Its issue #1571 stays open
   and moves to Deferred with the spec. It is not closed by hand, by a state override or by a cancellation record: the owner
   said "not done", not "cancelled".
4. The parents #1589 (SPEC-085), #1602 (SPEC-086) and #1964 (SPEC-092) become `closed` in a tracking pull request before
   this one, because their issues close only after a merge and an apply, and condition 1 needs them closed. They become
   `closed` only if a mechanical check finds every evidence file that the validation plan and the exit criteria of each
   spec name. SPEC-092 also needs its seven named test modules green in the CI of that pull request, and its capability
   report. Their closing note says "tracking closure; human_review pending; not approved". A parent that fails the check is
   not closed. It moves to Deferred, with its closed tasks pinned to HAR.4 and the missing item named.
5. #1574 (SPEC-084) stays open in Deferred.

**How SPEC-082 and SPEC-083 move (O4).** No issue is closed as not planned and no successor issue is created. This replaces the
closing steps of S082-D1, S083-D5, S083-D7 and item 2 of S08x-D8; their task states and evidence files stand.

- `docs/development/github-tracking.json` gives both specs the milestone `Deferred` and the state `open`, and pins every ticked
  task of both to HAR.4. On 2026-12-22 that is 12 tasks of SPEC-082 (13 if T016 is ticked by then) and 7 of SPEC-083.
- `tests/test_github_tracking.py` raises the pinned count by exactly the pins added. It asserts that both specs are in Deferred
  and that every task unticked at the head of the pull request, read from `tasks.md`, resolves to Deferred and open.
- After the merge and before the apply, these issues are moved by hand and read back: #1554, #1558, #1559 (SPEC-082 T008, T012,
  T013), #1562 if T016 is unticked, #1571, #1572, #1573 (SPEC-083 T008, T009, T010) and the parents #1546 and #1563. Then come
  the scoped audits of #37 and #24, the apply with the printed digest, and a second audit with no operation. T016 is not ticked
  to avoid the move.
- Each moved task issue gets one comment: "Moved to Deferred, not done. The task is unticked in tasks.md. End state: `<state>`.
  Record: `<path>`. Reopen condition: `<condition>`. Tracking move by the tech lead agent under the owner's delegation of
  2026-12-22; not an approval; executionAuthorization false." The states are "private scope moved, not done; public scope done"
  (#1554, #1558, #1559), "not done by owner decision of 2026-12-01" (#1571), "blocked on owner act (seal and ledger entry)"
  (#1572) and "blocked: no admissible trial source and no sealed registration; no verdict" (#1573). If #1562 moves, its state is
  the one S082-D3 gives: "freeze recorded; tick awaits the owner's confirmation of the dependency reading", or "corpus freeze
  not recorded".
- What the successor issues would have held goes in one comment on each parent, the Deferred description and the parked-work
  table of `docs/STATUS.md`.
- #1555, #1556 and #1557 have ticked tasks and close through the scoped apply.

**What the pull request does.** It adds HAR.4 to `closed_milestones` and pins SPEC-084 T001, T002, T003 and T007 to HAR.4
in the same change, next to the SPEC-082 and SPEC-083 pins. It rewrites the HAR.4 rows of STATUS (lines 81 and 269) with dated counts. It writes the milestone
description only after the checks, from their results, in this form:

> Closed `<date>` with its actual scope (delegated tracking closure, not approval). Implemented offline, nothing promoted,
> activated or human-reviewed:
> `<each of SPEC-082, 083, 085, 086, 092 with tasks closed / tasks moved, naming every task moved or not done>`. For
> SPEC-084: reviewed spec, ADR 0045 accepted, one passed gate (runtime and pinning). Not delivered: Harbor containers with
> a macOS shadow. No Harbor job, adapter, ATIF ingestion, negative control, shadow run, agreement result or report exists;
> the substrate is blocked by provider terms, two gates were never run, and the work is parked in Deferred.

SPEC-082 and SPEC-083 are named as moved to Deferred, each with its open tasks (T016 among them if it moved), and only their
ticked tasks count as implemented. A parent that failed its check is named as moved to Deferred, not in the list of implemented
specs. The first draft of the
description said "delivered"; this one does not, because "delivered: promotion pointers" could be read as a pointer that
moved.

**Reason.** The current description promises "Harbor containers with a macOS shadow". Closing without a rewrite would claim
something that does not exist. The exit criteria of a spec have to be true before its parent is written as closed.

**Alternatives discarded.** Keeping HAR.4 open until Harbor is feasible (nothing bounds that date); closing without a new
description (it overstates the scope); closing the three parents on ticked boxes alone (nobody has checked their evidence);
closing with open issues (it hides work).

**Risk.** Nobody has yet checked the evidence lists of SPEC-085, SPEC-086 and SPEC-092 or run their tests for this purpose.
Descriptions on GitHub are edited by hand and can drift from the repository.

**How to undo it.** Remove the title from `closed_milestones`, restore the description, apply, and reopen the milestone on
GitHub. A parent is reopened with state `open`.

**What forces a review.** A SPEC-082 or SPEC-083 disposition is still missing, a parent fails its check, or the scoped
audit shows an open issue in #37 that the pull request does not list as moved.

**Conditions that can be checked after the merge.** The description on GitHub equals the repository text and contains "Not
delivered: Harbor containers with a macOS shadow"; no key in `project_review_pending` belongs to a closed issue; the STATUS
anchors that `ROADMAP.md` links still resolve; the audits of #37 and #24 end with no operation.

**What the second agent changed.** The description is written after the checks and not before; the closing pull request
must cite the delegation; the pins of SPEC-084 land here; SPEC-083 T008 keeps its owner record. On O4 it replaced a fixed list of
issues by every unticked task at the head of the pull request, because SPEC-082 T016 (#1562) can still be open.

## Tracking limits that the closing pull requests must respect

`tests/test_github_tracking.py` lines 163 to 167 accept a milestone override outside two named sets only for a **closed**
task in a **closed** milestone. This record therefore moves whole specs to Deferred (SPEC-084, SPEC-082, SPEC-083, SPEC-050
and, if a task is unticked, SPEC-080) and pins their closed tasks when the milestone closes. No single open task is moved by an
override and no named set is added to the test. The existing assertions are not relaxed.

The source record decides the state of an issue. An issue closed by hand while its task stays unticked is reopened by the
next apply, unless a state override (the test fixes those at three) or a cancellation adopted by the owner is on record. A
task that is "moved, not done" therefore keeps its issue open in Deferred. It is not closed by hand.

## Evidence

Repository, checked at `ba7588d4`:

- `docs/development/github-tracking.json`: lines 26 and 43 (descriptions of HAR.2 and HAR.4), 30 (Deferred), 48 to 78
  (`closed_milestones`, without HAR.1), 272 to 275 and 320 to 323 (SPEC-048 and SPEC-065 still `open`), 397 to 400, 438 to
  442, 559 to 572.
- `tests/test_github_tracking.py`: lines 163 to 167 and 227. `scripts/sync_github_tracking.py`: lines 31 to 71 and 334 to
  338.
- [GITHUB_TRACKING.md](../GITHUB_TRACKING.md): lines 99 to 110 and 126 to 157.
- [Owner packet](har-owner-packet-20261213.md): lines 59, 61, 62, 126 to 144 and 180 to 194.
- [STATUS](../../STATUS.md): lines 23, 65, 67, 81 and 266 to 269.
- Exit criteria: [SPEC-085](../../../specs/085-harness-promotion-pointers/spec.md) lines 268 to 273,
  [SPEC-086](../../../specs/086-harness-otel-telemetry/spec.md) lines 340 to 345,
  [SPEC-092](../../../specs/092-harness-integrity-guards/spec.md) lines 332 to 340.
- [SPEC-067](../../../specs/067-assurance-profiles/spec.md): lines 5 to 11, 328 and 361.
- Commit `ffd65ecd` (#1642), the closing of HAR.2.

GitHub API, read on 2026-12-22: HAR.1 (#21) closed with 0 open issues; HAR.3 (#23) 8 open and 35 closed; Deferred (#24) 61
open and 34 closed; HAR.4 (#37) 27 open and 61 closed; #611 and #865 closed.

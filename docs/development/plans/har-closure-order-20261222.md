<!-- SPDX-License-Identifier: CC-BY-SA-4.0 -->
# HAR closure: order and conditions (2026-12-22)

Decided by the tech lead agent under the owner's delegation of 2026-12-22
([delegation record](har-owner-delegation-20261222.md), sections 1 to 5). Models: decision, Claude Fable 5.2; independent
refutation, Claude Fable 5.2 in a separate session; transcription, Claude Opus 5.6. Where the second agent asked for a
change, the more conservative option is the one applied, except where a reading the owner approved (section 5 of the
delegation record) settles the point.

These are decisions of a model agent. They are not an answer, review or approval by the owner, the founder or any other
person.

**Additions by the transcription.** The two changes under "What the check against the repository changed" in CLOSE-5-order and the
Stop rule of O6 in Step 0 were confirmed on 2026-12-23, the Stop rule in a tighter wording; see the dated lines there. A second
agent checked them the same day.

**Follow-up decisions of the same day.** Decisions O2 to O6 answer questions that the first version left open. They were
made under the same delegation and with the same models, before the first T021 session, and the more conservative text of the
second agent applies. Their effect is written in the steps below. "O2" to "O6" in this file mean these decisions and not the
dated obligations of the [alpha exit matrix](alpha-exit-matrix-20261222.md).

| Id | Subject | Record of the spec | Second agent |
|---|---|---|---|
| O2 | End state of every SPEC-080 task for each way cycle 2 can stop ([Step 5](#step-5-har3)) | [S080-D7, with S080-D11 to S080-D20](../../../specs/080-harness-skill-every-host/evidence/delegated-decisions-20261222.md) | amended |
| O3 | SPEC-080 moves whole to Deferred, with pins, if any of its tasks is unticked ([Step 5](#step-5-har3)) | [S080-D8](../../../specs/080-harness-skill-every-host/evidence/delegated-decisions-20261222.md) | stands, one addition |
| O4 | SPEC-082 and SPEC-083 move whole to Deferred with their open issues ([HAR4-close-scope](#har4-close-scope-what-har4-closes-with)) | [S08x-O4](../../../specs/082-harness-task-qa-infra-controls/evidence/delegated-decisions-20261222.md) | amended |
| O5 | The SPEC-050 delta model review is not run (step 2) | [S050-O5](../../../specs/050-braid-harness-adaptation/evidence/delegated-decisions-20261222.md) | refuted; its conservative option applies |
| O6 | The ten tracking issues that step 0 creates ([Step 0](#step-0-creation-of-the-ten-missing-issues-o6)) | this file | stands; the Stop rule was rewritten, then confirmed in a tighter wording by the tech lead agent on 2026-12-23; amended by the second agent (commit and text reading, `completed` reason) |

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
- The pull requests of the T021 and T023 batches form one serial chain, and their branches are not deleted before the HAR.3
  closing pull request merges (S080-D9 in the SPEC-080 record).
- The delegation record is not edited after it merges. The launcher refuses to start a batch if it
  changed, and no note reopens batches: only restoring its bytes does (S080-D15).

## CLOSE-5-order. Order and conditions

**Question.** In what order, and under what conditions, are HAR.3, HAR.4 and the parent issues closed?

**Decision as applied.** The merge order below is fixed. Work on a later step may be prepared before, but it merges only
when its conditions hold.

| Step | Pull request | Conditions before it merges |
|---|---|---|
| Entry | The delegation record, the plan and the decision records | None of the later steps merges first |
| 0 | Tracking reconciliation: SPEC-048 and SPEC-065 to `closed`, HAR.1 added to `closed_milestones`, SPEC-048 out of `project_review_pending`, the test updated | It cites the owner records: [owner packet](har-owner-packet-20261213.md) decision 12 and section 5, and the HAR.1 row of [STATUS](../../STATUS.md) (line 266). It says that leaving `project_review_pending` follows from the closed issue and records no review. A closure without an owner record is listed as blocked, not inferred. New issues only under [O6](#step-0-creation-of-the-ten-missing-issues-o6) |
| 1 | SPEC-084: correction of the T007 record; literal re-read of the terms | [S084-1 and S084-2](../../../specs/084-harbor-evaluation-substrate/evidence/delegated-decisions-20261222.md) |
| 2 | SPEC-050: offline refresh, then the disposition record | [S050-T012](../../../specs/050-braid-harness-adaptation/evidence/delegated-decisions-20261222.md); the disposition record merges after the refresh. The delta model review is not run, with Codex or with Claude Code (O5): the laboratory host is the machine that holds the laboratory account, and the agent has no host outside it. The disposition record lists it under "Not obtained", and nothing is installed |
| 3 | SPEC-084 moves whole to Deferred, without task pins | S084-3 and S084-4 in the SPEC-084 record; step 1 merged. The pull request also changes the SPEC-084 row of `docs/development/SPEC_MILESTONE_INDEX.md` to Deferred |
| 4 | HAR.4 closing | [HAR4-close-scope](#har4-close-scope-what-har4-closes-with) below; #37 shows 0 open issues, apart from those that this pull request moves. It does not wait for HAR.3 |
| 5 | HAR.3 closing | [Step 5](#step-5-har3) below; #23 shows 0 open issues, apart from the SPEC-050 and SPEC-080 issues that this pull request moves |
| 6 | One documentation pull request for the HAR text that is still stale | Steps 4 and 5 merged. Known places: `ROADMAP.md` lines 631 to 664, `docs/tooling/HARNESSING.md`, `docs/development/SPEC_MILESTONE_INDEX.md` |
| 7 | Exit package, prepared as a draft | Each task listed as done, negative, inconclusive, blocked or moved, plus the owner-only items. No verdict is declared |

Step 0 has more to reconcile than those states. The audit of 2026-12-22 also reports that SPEC-065 T016, SPEC-080 T016 to
T023 and SPEC-086 T018 have no issue, and that #1529 (SPEC-080 T010) and #1555 to #1557 (SPEC-082 T009 to T011) are open
while their tasks are ticked. They are fixed by scoped applies, with one `--new-record-key` for each missing issue.
The #37 apply closes #1555 to #1557, so the comments of
[S08x-D8](../../../specs/082-harness-task-qa-infra-controls/evidence/delegated-decisions-20261222.md) item 1 are posted on them in
this step, before that apply.

### Step 0: creation of the ten missing issues (O6)

**Question.** The scoped audits need ten issues that do not exist. May this plan create them?

**Decision as applied.** Yes, with a narrow scope. Decided by the tech lead agent under the owner's delegation of 2026-12-22,
section 1 (model: Claude Fable 5.2). The owner's quoted authorizations (section 3) name closing and moving issues, not creating
them, and `AGENTS.md` says that no command authorizes remote issue creation. This is therefore a decision of the agent and not an
owner authorization.

**Confirmed 2026-12-23** by the tech lead agent under the owner's delegation of 2026-12-22, section 1 (model: Claude Fable 5.2):
the Stop rule admits text and title updates of existing task issues, in the wording below, which names each admitted operation.
The first rule admitted no update and could never be met. Read-only scoped audits of 2026-12-23, taken from the branch of this
record and not from `develop` after step 0, showed 3 `update_task_text` in #21, 4 in #23, and 10 `update_task_text` and 1
`update_title` (SPEC-082/T001) in #37, none with a trace change. The #21 audit also showed two `set_state` from closed to open and
one `set_milestone_state`; they come from the tracking state that step 0 corrects, and the apply stops if the audit of the day
still shows them. The plan digest does not cover the text that `update_task_text` writes, so the rule fixes the commit and
requires that the text be read. A second agent re-ran the three audits on 2026-12-23 from the same branch, found the same counts,
and added the commit and reading requirement and the `completed` reason. This is a decision of a model agent, not an owner
authorization.

- Scope: exactly SPEC-065/T016 (HAR.1, #21), SPEC-080/T016 to T023 (HAR.3, #23) and SPEC-086/T018 (HAR.4, #37).
- Path: only `scripts/sync_github_tracking.py`, in one scoped apply per milestone, with one `--new-record-key` per missing ID,
  `--confirm-repository` and the `--plan-sha256` of the reviewed audit, from a clean `develop` after the step 0 pull request has
  merged. No issue is created by hand and no other issue is created.
- Stop: each scoped plan (#21, #23, #37) may hold only these operations: `create_issue` for the ten IDs of the scope above;
  `link_subissue` for an issue created here; `set_state` from open to closed, with no `state_reason` other than `completed`, for a
  task whose box is ticked in the merged `tasks.md`; `update_task_text` without a trace change; and `update_title` of a task
  issue. The last two copy the merged `tasks.md` text to an issue that already exists and change nothing else. Any other operation
  stops the apply, among them another creation, a `set_state` from closed to open, a `set_state` that changes only the reason, a
  `set_state` or `update_title` on a spec issue, an `update_task_text` that carries `trace_from`, `update_milestone`,
  `update_state_basis`, `review_body`, `review_orphan` and any milestone operation. So does a set of scoped audits of that day
  that does not show exactly these ten as missing in #21, #23 and #37. The plan digest covers the key of an `update_task_text` and
  not its text. So each audit and its apply run on the same commit of `develop`, the record names that commit, and before the
  apply the new Task text of every `update_task_text` key is read against the issue and against `tasks.md` at that commit; if
  `develop` has moved, the audit is taken again. The record of each apply lists the commit, the number of operations of each kind
  and the key of every `update_task_text` and `update_title`. The full audit of 2026-12-22 shows four more missing issues
  (SPEC-061/T087, SPEC-061/T088, SPEC-090/T024 and SPEC-091/T024); they belong to other milestones and are not created here.

**Reason.** All ten tasks are in HAR milestones, and a scoped audit fails closed on a selected task without an issue, so the
closures that the owner authorized cannot run without them. The issues copy task lines that are already public; they approve,
activate and spend nothing. Section 1 sends every approval that this plan needs to the tech lead agent, and none of the limits of
section 2 covers issue creation.

**Alternatives discarded.** Creating nothing and recording the gap (steps 0, 4 and 5 could not be applied). Creating them by hand
(no reviewed digest and no managed markers). The full plan (it reopens closed work). Unregistering the tasks (hides open work).

**Risk.** This may read section 1 more widely than the owner meant. Issues are public and their numbers are permanent.

**How to undo it.** Close each created issue with a comment that cites this record. The tool cannot delete an issue; the owner can,
on GitHub.

**What forces a review.** The owner says that issue creation was not delegated. Then nothing more is created, the gap is recorded
here, and steps 0, 4 and 5 are listed as blocked on the owner's yes for issue creation. A stop of the apply also forces a review.

**Evidence.** Delegation record, sections 1 to 3; `AGENTS.md:14-15`; [GITHUB_TRACKING.md](../GITHUB_TRACKING.md) lines 91 to 108;
`scripts/sync_github_tracking.py:639-649`; the ten tasks in the three `tasks.md` files. Not checked again: the live list of issues,
which comes from the audit of 2026-12-22.

**What the second agent changed.** Nothing. It tried to refute the authority and did not succeed. It noted that the count of ten has
to be confirmed by the audit of the day and that the apply for #21 runs only after the step 0 merge. A later review of the same day
rewrote the Stop rule; the tech lead agent confirmed it in a tighter wording on 2026-12-23. The second agent checked that text on
2026-12-23 and amended it: the audit and the apply run on one named commit, the new Task text is read before the apply, and a
closure has no reason other than `completed`.

### Step 5: HAR.3

The HAR.3 closing pull request opens only when all of this holds:

1. Every open SPEC-080 task has a recorded end state. The start conditions, the budget and the release rule are in the
   [SPEC-080 record](../../../specs/080-harness-skill-every-host/evidence/delegated-decisions-20261222.md). The readings
   approved by the owner settle these cases:
   - T021 and T023 start on checkable conditions, without an owner line per batch and without the `/dev/tty` line.
   - Three passing batches, one per host, on one unchanged pair of skill and CLI count as the one confirmation iteration.
   - If T023 meets the fixed rule, the owner has accepted that exact candidate (same hashes) in advance and authorizes the
     alpha.10 tag, the pre-release and the `plugin-dist` push. The publication checks of the project must still pass. One of
     them is gate P-079 of the SPEC-080 record (S080-D6 item 2, the only full text). It needs SPEC-079 T009 and T010 ticked,
     owner acts, and cannot hold under this delegation: alpha.10 is not published, case I cannot occur and a pass ends in case H.
     The SPEC-079 tool change stays in the measured candidate and is not excluded. If the docstring edit of S080-D11 does not
     merge before the T020 freeze, the check "T013 docstring is a digest input" blocks publication too.
   - If T021 uses up its iterations or sessions on scored results, T012 is recorded "not shipped" from the T021 stop
     record, and T013 and T015 follow.
   - If money or a provider limit stops T021 (a cap reached after a declared limit voided or left incomplete a batch counts as
     one, case C), that is not a result. T012, T013, T015, T022 and T023 stay unticked
     and move to Deferred with the whole spec, in the closing pull request.

   Every other case has its end state in [the S080-D7 table](#end-states-of-spec-080-o2).
2. **Stop rule.** If a SPEC-080 task has no end state for any other reason, HAR.3 is not closed. The task is listed as
   "blocked" in the exit package with the missing act named, and nothing is moved or relabeled to reach 0 open issues.
   Superseded on 2026-12-22 by O2 for the cases named in the S080-D7 table: these cases now have a pre-declared end state and
   move with the spec. The stop rule still applies to any stop whose cause is not exactly one row of that table (its rule 11 counts as one), while a batch
   is in flight, if T015 is blocked by a publication check that no row names, and if publication stopped part-way (a tag, a
   pre-release or a `plugin-dist` push exists without the other
   two and without a T015 record that says exactly what is public), or if the publication acts are done and an "after publication" step
   has no evidence (S080-D7, rule 7). The supersession counts only if it is on `develop` before
   the first T021 session. Otherwise cases A, E, F, J and K, the state of rule 11 of S080-D7 and the milestone of T018 and T021 keep the stop rule as first
   written. HAR.3 is also not closed, and no issue is moved, while the delegation record on `develop` differs from the bytes
   first merged (S080-D7, rule 9).
3. The parent #879 (SPEC-067) is closed, through an earlier tracking pull request. Its 13 tasks are ticked, and the owner's
   approval of 2026-11-22 is recorded. Its `spec.md` still says that T012 and T013 are open (lines 9, 328 and 361). Those
   lines are **not** edited: the owner decided on 2026-12-13 (decision 11) not to edit that spec, because an edit would
   void the bound approval. The closing pull request lists them as known stale text.
4. SPEC-050 is parked in the same pull request, with its eleven pins and its carried text (S050-carry in the SPEC-050
   record). Its row in `docs/development/SPEC_MILESTONE_INDEX.md` changes to Deferred there too.
5. #23 shows 0 open issues, apart from the SPEC-050 and SPEC-080 issues that this pull request moves, listed by number in it.
6. If every SPEC-080 task is ticked (case G), the spec stays in HAR.3 and its parent closes through the earlier
   tracking pull request. If any task is unticked, the spec moves whole in this pull request, as
   [the move below](#move-of-spec-080-o3) says.

#### End states of SPEC-080 (O2)

The table and rules of [S080-D7](../../../specs/080-harness-skill-every-host/evidence/delegated-decisions-20261222.md)
are the only copy. They give the tick or the state of every cycle 2 task in cases A to K and in rule 11, what happens to an unspent set, the
sentence that the stop record carries and the reopen condition for the Deferred row. T019 and T020 are ticked before any of
these cases can start. Case G (T023 ended without a pass) leaves every task ticked. Case I (alpha.10 is published) cannot occur
under this delegation. Every other case, H included (the rule is met and publication is blocked), leaves at least one unticked.

#### Move of SPEC-080 (O3)

Nothing moves when a stop happens; the issues stay open in HAR.3 with the stop record linked in a comment. If at least one task
is unticked, the HAR.3 closing pull request moves the spec as
[S080-D8](../../../specs/080-harness-skill-every-host/evidence/delegated-decisions-20261222.md)
says: tracking file, test, Deferred description, parked-work table and `docs/development/SPEC_MILESTONE_INDEX.md` row in that
pull request, then the hand moves, the scoped audits of #23 and #24, the apply and a second audit.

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

**What forces a review.** A closure in step 0 without an owner record; a scoped audit with an unexpected operation (a reopen other
than the one of SPEC-080/T021 that S080-D17 expects, or a new issue that no `--new-record-key` names); a SPEC-080 task without an
end state; or a CI failure that the pull request does not explain.

**What the second agent changed.** It required the delegation record on `develop` before anything else, moved the four
SPEC-084 pins from step 3 to step 4 (the test fails otherwise), cited the owner records for step 0, removed auto-merge from
step 1 (this plan removes it from every step) and added the stop rule of step 5. It also asked that the owner merge the
delegation record and that missing owner lines for T021 and T023 block HAR.3. The approved readings 1 to 3 and 5 settle
those two points, and the stop rule covers what is left. What it changed on O2 to O5 is in the records of
the specs; O6 is in Step 0.

**What the check against the repository changed.** The decision asked to correct the stale lines of the SPEC-067 `spec.md`
before closing #879. That contradicts owner decision 11 of 2026-12-13, so the lines stay and are listed. It also asked for
0 open issues before a closing pull request opens while that same pull request closed the parents. The parents now close
in an earlier tracking pull request, and the only exception is the SPEC-050 and SPEC-080 issues that move in the closing pull
request itself.

Both changes confirmed as written by the tech lead agent (Claude Fable 5.2) on 2026-12-23, under the owner's delegation of
2026-12-22. Not an owner approval. A second agent checked both the same day: the first stands, and so does the reordering of the
second.

## HAR4-close-scope. What HAR.4 closes with

**Question.** How does HAR.4 close with its real scope once SPEC-084 is parked?

**Decision as applied.** HAR.4 closes with its actual scope, as HAR.2 did in #1642, in its own pull request after step 3.
That pull request changes only `docs/STATUS.md`, `docs/development/github-tracking.json`,
`docs/development/SPEC_MILESTONE_INDEX.md` and `tests/test_github_tracking.py`. It cites the delegation record and says
"closed by the tech lead agent under delegation;
tracking closure, not approval; human_review pending; executionAuthorization false".

**Conditions before it opens.**

1. #37 shows 0 open issues, apart from the issues of the unticked SPEC-082 and SPEC-083 tasks and their two parents, listed by
   number in the pull request (O4), and, if a parent failed the check of condition 4, that parent, listed by number.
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

**How SPEC-082 and SPEC-083 move (O4).** Both specs move whole to Deferred with the issue of every unticked task open, as
[S08x-O4](../../../specs/082-harness-task-qa-infra-controls/evidence/delegated-decisions-20261222.md)
says. That record is the only copy of the issue list, the comment on each issue, the text for the parents and the order of the
hand moves, audits and apply. No issue is closed as not planned and no successor issue is created. T016 is not ticked to avoid
the move.

**What the pull request does.** It adds HAR.4 to `closed_milestones` and pins SPEC-084 T001, T002, T003 and T007 to HAR.4
in the same change, next to a pin for every ticked task of SPEC-082 (12 on 2026-12-22, or 13 if T016 is ticked by then) and of
SPEC-083 (7). It gives SPEC-082 and SPEC-083 the milestone Deferred and changes their `SPEC_MILESTONE_INDEX.md` rows. If a parent
failed the check of condition 4, the same change gives that spec the milestone Deferred with state open, pins each of its ticked
tasks to HAR.4, raises the pinned count by that number and changes its `SPEC_MILESTONE_INDEX.md` row where one exists (SPEC-092
has none); the parent issue is moved by hand before the apply. It rewrites
the HAR.4 rows of STATUS (lines 81 and 269) with dated counts. It writes the milestone description only after the checks, from
their results, in this form:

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
must cite the delegation; the pins of SPEC-084 land here; SPEC-083 T008 keeps its owner record.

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

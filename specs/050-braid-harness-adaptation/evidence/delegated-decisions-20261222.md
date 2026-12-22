# SPEC-050: delegated decisions of 2026-12-22

Decided by the tech lead agent under the owner's delegation of 2026-12-22
([delegation record](../../../docs/development/plans/har-owner-delegation-20261222.md), sections 1, 4
and 5). Models: decision, Claude Fable 5.2; independent refutation, Claude Fable 5.2 in a separate
session; transcription, Claude Opus 5.6. Where the second agent asked for a change, the more
conservative option is the one applied and written here.

These are decisions of a model agent. They are not an answer, review or approval by the owner, the
founder or any other person. This record starts no model session, qualifies and activates nothing, and
leaves `executionAuthorization` false. Earlier records in this folder and in the feature folder stay as
written. Later pull requests apply these decisions in the order of the
[closure order](../../../docs/development/plans/har-closure-order-20261222.md).

| ID | Subject | Result | Second agent |
|---|---|---|---|
| S050-T012 | How T012 ends | Unticked; "moved to Deferred, partially obtained", after the offline parts are done | amended |
| S050-carry | Where the gaps stay visible | Tracking, STATUS and the exit package, with the same text | amended |

Two gaps stay open and visible: **no Luna review exists, and no person has made the usability
observation (D6).** A model review or a simulated walkthrough replaces neither.

## S050-T012. How T012 ends

**Question.** How does T012 end without the Luna review and without the human usability observation?

**Decision as applied.** T012 is not ticked and gets no state override. It ends as "moved to Deferred,
partially obtained", after these steps.

1. **Offline refresh** (one pull request). Run the combined portfolio controls again on current `develop`.
   Add `evidence/t012-refresh-<date>.json` and `evidence/integration/portfolio-<date>.json`.
   `evidence/t012.json` and `evidence/integration/portfolio-20261112.json` are not overwritten.
   `capability-report.md` and `../048-harness-variant-laboratory/capability-coverage.md` receive dated
   additions only. The stale statements to answer in the report are at lines 94 to 96, 119 to 122, 128, 141
   to 146 and 151. SPEC-049 T014 is cited as descriptive only. Source and licence deltas are recorded. The
   `pr`-profile result comes from CI `validate` on the head of that pull request. `assurance.json` is not
   touched. A control that fails is recorded as a negative result; the control is not changed to pass.
2. **Delta model review** (after step 1 merges). Write `review/delta-packet-<date>.md`, bound to the `develop`
   commit that step 1 produced. It gives the SPEC-065 state as "issuance of 2026-12-15, expires
   2027-01-14T14:51:03Z; no native session is part of this review". Run exactly one independent model session
   that receives no context from the author:
   - The session runs outside the laboratory host, and Codex is not installed on that host. If no other host
     is available, the review is not run and is recorded as not obtained.
   - Codex is used only with subscription authentication and no API key in the environment, and the review
     record says so. Otherwise one Claude Code session is used, and its weaker independence is stated.
   - Codex spend for this review is EUR 0. The exception up to EUR 10 covers SPEC-080 T021 and T023 only. The
     session counts against the session cap of the plan.
   - The result goes to `evidence/review/delta-<model>-<date>.json`, in the format of
     `gpt6-d5-20261124.json`, with every finding triaged.
   - Its label is "independent model review run by the tech lead agent under delegation; not run by the owner;
     not Luna; not human review; whether it meets D5 is OQ-3 (founder)".
3. **Disposition record**, `evidence/t012-disposition-<date>.json`:

   | Obtained (only what steps 1 and 2 really produced) | Not obtained |
   |---|---|
   | Offline portfolio refresh | The Luna review |
   | `pr`-profile result | The D6 human usability observation |
   | GPT-6 review of 2026-11-24 | Human review and founder approval of the portfolio (OQ-4) |
   | Delta model review, if it ran | The founder's answer on whether a delegated delta review meets D5 (OQ-3) |
   | | Owner decision 14 of 2026-12-13, sending the packet to Luna again, run by the owner: not fulfilled; it stays with the owner unless the owner withdraws it |
   | | OQ-11 to OQ-18 |

4. **Progress line.** `tasks.md` gets a dated "Progress (task stays open)" line under T012. The exit criteria in
   `spec.md` do not change. No file states that D5 is met.

There is one exception. If `develop` already holds, when the HAR.3 closing pull request is opened, a D6 record
made by a person with the published alpha.10 skill, a founder review and approval of the portfolio, and the other
items that the exit criteria name, T012 is ticked in the normal way. Nobody waits for that.

**Reason.** The exit criteria close T012 only when the delta model review, human review and founder approval, D6
and a `pr` result are recorded, and they forbid closing a task by relabeling. Two of those are acts of people. A
model may not simulate them. Moving the task unticked lowers no criterion. The owner ruled that the independent
model review is not omitted, so it is run and not carried. The offline evidence dates from 2026-11-12 and has to
describe the current tree before it is carried.

**Alternatives discarded.**

- Tick T012 as "validated offline with explicit gaps" and pass the human gates to a new task. T004 closed that way
  on an owner answer. Here the exit criteria name the human items for T012 itself.
- A `task_state_overrides` entry. The three existing ones are exceptions with their own record, and a test fixes
  the set.
- An agent walkthrough recorded as D6. A simulation is not an observation by a person.
- Skip the delta model review because the task moves anyway. The owner's answer says that it is not omitted.
- Leave the November evidence as it is. The gap record would describe a tree that no longer exists.

**Risk.** A Claude Code review of work written with Claude models is less independent than the GPT-6 review. If
SPEC-080 T023 does not meet its rule, alpha.10 does not ship and D6 has no venue. `evidence/t012.json` and
`portfolio-20261112.json` hold the current SHA-256 of `capability-coverage.md` as an input, so after the dated
addition they describe the earlier bytes; the refresh records carry the new hash. No script or test was found that
compares the old hash with the tree.

**How to undo it.** Revert the refresh and disposition pull requests. T012 was never ticked. A review that ran stays
as history.

**What forces a review.** The owner or founder supplies D6 and the portfolio approval before HAR.3 closes; the delta
review leaves a P1 finding unresolved (then the state is "moved, with open review findings", listed in the exit
package); or a refresh control fails.

**Conditions that can be checked.**

- T012 stays `- [ ]` unless every record that the exit criteria name is on `develop`.
- `assurance.json`, `evidence/t012.json` and `evidence/integration/portfolio-20261112.json` are byte-identical to
  `ba7588d4`.
- The delta record names the model, the session date, the bound commit and "independent model, not human". The packet
  cites the commit of step 1.
- The disposition record lists every item of the "Not obtained" column.
- No file says "approved" or "usability observed" for T012 without a record made by a person.
- CI `validate` is green on the head of each pull request.

**Evidence.** [spec.md](../spec.md) lines 120, 121 and 191; [tasks.md](../tasks.md) lines 18 and 42 to 44;
[owner-decisions-20261126.md](owner-decisions-20261126.md) lines 11, 20 and 22;
[luna-packet-20261213.md](../review/luna-packet-20261213.md) lines 3 to 11 and 108 to 110;
[gpt6-d5-20261124.json](review/gpt6-d5-20261124.json);
[owner packet](../../../docs/development/plans/har-owner-packet-20261213.md) line 64 (decision 14);
[owner decisions of 2026-11-30](../../../docs/development/FOUNDER_DECISIONS_20261130.md), decision 12;
[re-qualification packet](../../../docs/development/plans/har-065-requal-packet-20261222.md) lines 3 and 119;
`docs/development/github-tracking.json` lines 438 to 442; `tests/test_github_tracking.py` line 227.

**What the second agent changed.** The first draft regenerated `evidence/t012.json` in place; the applied decision only
adds dated files. It corrected the date of the issuance, which is 2026-12-15 (2027-01-14 is its expiry). It added the
laboratory host rule, the checkable form of EUR 0, the label of the review and the open owner decision 14.

## S050-carry. Where the gaps stay visible

**Question.** Where are the open SPEC-050 items carried so that they stay visible?

**Decision as applied.** In three places, changed in the pull request that closes HAR.3:

1. **Tracking.** SPEC-050 gets the milestone `Deferred` and the state `open`. T001 to T011 are pinned to HAR.3 in the
   same change that adds HAR.3 to `closed_milestones`, and not before, because the tracking test accepts a pin only in
   a closed milestone. #653 (T012) and #641 (parent) stay open in Deferred. SPEC-050 stays in
   `project_review_pending`.
2. **Deferred description and the parked-work table of `docs/STATUS.md`.** Both carry the text below. The HAR.3 row of
   STATUS (line 268) is rewritten with dates. The HAR.2 row (line 267) is a closed record and gets at most a dated
   addition.
3. **Exit package.** The same text goes in the section "owner-only, not obtained", next to the open SPEC-084 question.
   The package is prepared; it declares nothing.

> SPEC-050 T012 (portfolio validation), task open, not approved. Recorded: offline portfolio refresh, pr result, GPT-6
> review of 2026-11-24 (accepted by the owner as the first half of D5) and a delta model review run by the tech lead
> agent under delegation. Open, owner-only: (a) D6 human usability observation, 20-30 guided minutes by a person,
> schedulable when alpha.10 with the SPEC-080 harness skill is published; if alpha.10 is not published it has no venue;
> (b) human review and founder approval of the portfolio (OQ-4); (c) the founder's answer to OQ-3, whether the model
> reviews meet D5 as amended; the Luna review was never obtained and owner decision 14 (re-send to Luna) is not
> fulfilled. None of this is approval.

The words "recorded" cover only what exists when the text is written. If the delta review did not run, the text says so.
On OQ-3, the owner accepted the 2026-11-24 review as the first half of D5 on 2026-11-30 (decision 12); `spec.md` line 120
still shows the question as fully open. What is left for the founder is the second half.

The native helper remainder of T004, already carried as SPEC-084 T015, is parked with SPEC-084 and named in the same
table.

**Reason.** The gaps are acts of people with a concrete trigger, which is what Deferred is for. In a document alone they
would drop out of tracking. In tracking alone they would be missing from the package on which the exit is decided.

**Alternatives discarded.** A new SPEC-080 task for D6 (it is an exit criterion of SPEC-050); carrying the items in HAR.4
(it closes too); leaving #641 and #653 under a closed HAR.3 (less visible than a parked row); dropping the Luna gap as
settled by the D5 amendment (the acceptance text of T012 still names Luna, and OQ-3 is not fully answered).

**Risk.** Deferred had 61 open issues on 2026-12-22, so two more can be overlooked. The exit package repeats them for that
reason.

**How to undo it.** Revert the tracking change, move #641 and #653 back to HAR.3 by hand and run the guarded apply.

**What forces a review.** alpha.10 is published, which makes D6 schedulable, or the portfolio approval is recorded.

**Conditions that can be checked.** `python3 scripts/sync_github_tracking.py source` passes with SPEC-050 still in
`project_review_pending`; the pinned count in `tests/test_github_tracking.py` rises by eleven and its assertions are not
relaxed; the scoped audits of HAR.3 (#23) and Deferred (#24) end with no operation; the text is the same in the repository
file, on GitHub and in the exit package.

**Evidence.** `docs/development/github-tracking.json` lines 30, 280 to 283 and 559 to 572; `tests/test_github_tracking.py`
lines 163 to 167; `scripts/sync_github_tracking.py` lines 334 to 338; [STATUS](../../../docs/STATUS.md) lines 267 and 268;
[tasks.md](../tasks.md) lines 18 and 44; [spec.md](../spec.md) lines 120, 121 and 191. Issue counts: GitHub API, read on
2026-12-22.

**What the second agent changed.** The first draft said that the Luna review "was replaced" by model reviews, which answers
OQ-3 for the founder. The applied text leaves that question open. It also protected the closed HAR.2 row and tied the
eleven pins to the closing pull request.

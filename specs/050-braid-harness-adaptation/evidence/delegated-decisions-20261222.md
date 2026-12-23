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
| S050-O5 | Where the delta model review may run | Not run: no host outside the laboratory machine is available to the agent | refuted; its conservative option is applied |
| S050-carry | Where the gaps stay visible | Tracking, STATUS and the exit package, with the same text | amended |

Three gaps stay open and visible: **no Luna review exists, no person has made the usability observation
(D6), and the delta model review is not run.** A model review or a simulated walkthrough replaces neither
of the first two.

## S050-T012. How T012 ends

**Question.** How does T012 end without the Luna review and without the human usability observation?

**Decision as applied.** T012 is not ticked and gets no state override. It ends as "moved to Deferred,
partially obtained", after these steps.

1. **Offline refresh** (one pull request). Run the combined portfolio controls again on current `develop`.
   Add `evidence/t012-refresh-<date>.json` and `evidence/integration/portfolio-<date>.json`.
   `evidence/t012.json` and `evidence/integration/portfolio-20261112.json` are not overwritten.
   `capability-report.md` and `../048-harness-variant-laboratory/capability-coverage.md` stay unchanged (owner
   decision 11, after step 4). The refresh record answers the stale statements of the report at lines 94 to 96,
   119 to 122, 128, 141 to 146 and 151. SPEC-049 T014 is cited as descriptive only. Source and licence deltas
   are recorded. The
   `pr`-profile result comes from CI `validate` on the head of that pull request. `assurance.json` is not
   touched. A control that fails is recorded as a negative result; the control is not changed to pass.
2. **Delta model review: not run** (S050-O5). The review must run outside the laboratory host, and the agent has
   no such host, so it is recorded as not obtained. Only the packet is prepared, after step 1 merges:
   `review/delta-packet-<date>.md`, bound to the `develop` commit that step 1 produced. It gives the SPEC-065
   state as "issuance of 2026-12-15, expires 2027-01-14T14:51:03Z; no native session is part of this review".
   If the owner supplies another host, or the founder records the reading that S050-O5 leaves open, exactly one
   independent model session may run. It receives no context from the author, and these conditions hold:
   - Nothing is installed on the laboratory host, Codex included.
   - Codex is used only with subscription authentication and no API key in the environment, and the review
     record says so. Otherwise one Claude Code session is used, and its weaker independence is stated.
   - Codex spend for this review is EUR 0. The exception up to EUR 10 covers SPEC-080 T021 and T023 only. The
     session counts against the session cap of the plan.
   - The result goes to `evidence/review/delta-<model>-<date>.json`, in the format of
     `gpt6-d5-20261124.json`, with every finding triaged.
   - Its label is "independent model review run by the tech lead agent under delegation; not run by the owner;
     not Luna; not human review; whether it meets D5 is OQ-3 (founder)".
3. **Disposition record**, `evidence/t012-disposition-<date>.json`, with the two open items of S050-O5, the
   open item on owner decision 11 below and this table:

   | Obtained (only what step 1 really produced, and the earlier review) | Not obtained |
   |---|---|
   | Offline portfolio refresh | The Luna review |
   | `pr`-profile result | The D6 human usability observation |
   | GPT-6 review of 2026-11-24 | Human review and founder approval of the portfolio (OQ-4) |
   | | Delta model review: not run; no host outside the laboratory machine was available to the agent (S050-T012 step 2) |
   | | The founder's answer to OQ-3 |
   | | Owner decision 14 of 2026-12-13, sending the packet to Luna again, run by the owner: not fulfilled; it stays with the owner unless the owner withdraws it |
   | | OQ-11 to OQ-18 |

4. **No edit of the frozen documents.** `tasks.md` and `spec.md` do not change, and T012 stays unticked there. The
   disposition record holds its state. No file states that D5 is met.

**Owner decision 11 of 2026-12-13** ("No, solo el informe": report only, no edit of the frozen SPEC-048, SPEC-050,
SPEC-065 and SPEC-067). Whether it also bars dated additions to `capability-report.md`, `capability-coverage.md` and
`tasks.md` is **not decided here**. The question was put to neither deciding agent; an earlier text of this record answered it
without them, and the review of the pull request found that. Until the owner answers, the conservative option applies:
those three files stay unchanged, and T012 results go only into new files of this spec. The disposition record lists this
open item for the owner:

> "Does decision 11 of 2026-12-13 allow dated T012 additions, with no existing line changed, to `capability-report.md`,
> SPEC-048 `capability-coverage.md` and SPEC-050 `tasks.md`? Until the answer, their stale statements stay as written and are
> answered only in the refresh record."

Items 20 and 21 of the [alpha exit matrix](../../../docs/development/plans/alpha-exit-matrix-20261222.md) stay open.

There is one exception. If `develop` already holds, when the HAR.3 closing pull request is opened, a D6 record
made by a person with the published alpha.10 skill, a founder review and approval of the portfolio, and the other
items that the exit criteria name, T012 is ticked in the normal way. Nobody waits for that.

**Reason.** The exit criteria close T012 only when the delta model review, human review and founder approval, D6
and a `pr` result are recorded, and they forbid closing a task by relabeling. Two of those are acts of people. A
model may not simulate them. Moving the task unticked lowers no criterion. The owner ruled that the independent
model review is not omitted, so it stays required and is carried as not obtained; it is not waived. The offline evidence dates from 2026-11-12 and has to
describe the current tree before it is carried.

**Alternatives discarded.**

- Tick T012 as "validated offline with explicit gaps" and pass the human gates to a new task. T004 closed that way
  on an owner answer. Here the exit criteria name the human items for T012 itself.
- A `task_state_overrides` entry. The three existing ones are exceptions with their own record, and a test fixes
  the set.
- An agent walkthrough recorded as D6. A simulation is not an observation by a person.
- Drop the delta model review because the task moves anyway. The owner's answer says that it is not omitted.
- Leave the November evidence as it is. The gap record would describe a tree that no longer exists.

**Risk.** The delta review may stay missing for a long time. If it runs later with Claude Code, a review of work
written with Claude models is less independent than the GPT-6 review. If
SPEC-080 T023 does not meet its rule, alpha.10 does not ship and D6 has no venue. A reader of the report or
of `tasks.md` alone does not see the refresh; the tracking text and the disposition record do.

**How to undo it.** Revert the refresh and disposition pull requests. T012 was never ticked. A review that ran stays
as history.

**What forces a review.** The owner or founder supplies D6 and the portfolio approval before HAR.3 closes; a delta
review runs later and leaves a P1 finding unresolved (then the state is "moved, with open review findings", listed in the exit
package); the owner answers the open item on decision 11; or a refresh control fails.

**Conditions that can be checked.**

- T012 stays `- [ ]` unless every record that the exit criteria name is on `develop`.
- `assurance.json`, `evidence/t012.json` and `evidence/integration/portfolio-20261112.json` are byte-identical to
  `ba7588d4`.
- `capability-report.md`, `capability-coverage.md`, `tasks.md` and `spec.md` are byte-identical to `ba7588d4`, unless a
  dated owner answer on decision 11 is on `develop`. The tick of the exception above is the only other change allowed.
- The disposition record carries the open item on decision 11, word for word.
- No `evidence/review/delta-*.json` exists unless the owner supplied a host or the founder recorded the reading. If
  one exists, it names the model, the session date, the bound commit and "independent model, not human". The packet
  cites the commit of step 1.
- The disposition record lists every item of the "Not obtained" column.
- No file says "approved" or "usability observed" for T012 without a record made by a person.
- CI `validate` is green on the head of each pull request.

**Evidence.** [spec.md](../spec.md) lines 120, 121 and 191; [tasks.md](../tasks.md) lines 18 and 42 to 44;
[owner-decisions-20261126.md](owner-decisions-20261126.md) lines 11, 20 and 22;
[luna-packet-20261213.md](../review/luna-packet-20261213.md) lines 3 to 11 and 108 to 110;
[gpt6-d5-20261124.json](review/gpt6-d5-20261124.json);
[owner packet](../../../docs/development/plans/har-owner-packet-20261213.md) lines 61 and 180 to 194 (decision 11) and 64
(decision 14);
[owner decisions of 2026-11-30](../../../docs/development/FOUNDER_DECISIONS_20261130.md), decision 12;
[re-qualification packet](../../../docs/development/plans/har-065-requal-packet-20261222.md) lines 3 and 119;
`docs/development/github-tracking.json` lines 438 to 442; `tests/test_github_tracking.py` line 227.

**What the second agent changed.** The first draft regenerated `evidence/t012.json` in place; the applied decision only
adds dated files. It corrected the date of the issuance, which is 2026-12-15 (2027-01-14 is its expiry). It added the
laboratory host rule, the checkable form of EUR 0, the label of the review and the open owner decision 14.

## S050-O5. Where the delta model review may run

**Question.** What is the "laboratory host" of step 2, and can the review run, and where, or is it recorded as not
obtained?

**Decision as applied.** The laboratory host is the machine that holds the laboratory account, as the Luna packet
("outside this host") and the SPEC-048 founder record ("the founder's host") use the term. The tech lead agent has no
host outside it. The delta model review is not run, with Codex or with Claude Code, and the disposition record lists it
under "Not obtained": "delta model review: not run; no host outside the laboratory machine was available to the agent
(S050-T012 step 2)". Nothing is installed. No SPEC-048 or SPEC-065 file is edited.

The disposition record lists two open items for the founder or owner:

1. "SPEC-048 records say Codex is absent (not re-checked since 2026-11-13); on 2026-12-22 a Codex CLI is present on the
   operator account of the laboratory machine (Node global install and ChatGPT.app). The Codex profile stays refused by
   record. Re-check is the founder's."
2. "Whether a read-only review session on the operator account of the laboratory machine counts as outside the laboratory
   host is the founder's reading; if recorded, the delta packet can be run once under P1 to P7 of the withdrawn O5 text."

**The withdrawn text.** The first draft read the laboratory host as the dedicated laboratory account and its roots only,
and let the review run on the operator account. That reading is **not in force**. Its conditions are kept here in short
form, only because item 2 names them:

- P1: the session runs under a user id that differs from the one of the laboratory account, checked against the SPEC-065
  records, and is not started by the laboratory launcher or an `agent-braid harness` command. If this cannot be checked,
  the review does not run.
- P2: it works in a fresh clone of `develop` at the commit of the refresh, outside every laboratory root.
- P3: nothing is installed, upgraded or linked, and nothing is written under the laboratory account or its roots. The path,
  version and SHA-256 of an already present Codex binary are recorded.
- P4: Codex shows subscription sign-in and no provider key is set in the environment. Otherwise Codex is not used.
- P5: the session is read-only, has no network tools, and its first message is the packet byte for byte.
- P6: it starts only after SPEC-080 T021 has a recorded end state, and only if fewer than 60 sessions of that host are used.
  It counts as one more session and is not a development session. If Codex has none left or P4 fails, one Claude Code session
  runs under the same rule, with its weaker independence stated. If neither is possible, the review is not obtained.
- P7: the record says that it ran on the operator account of the machine that also holds the laboratory account, and that
  Codex was already installed there.

**Reason.** The rule comes from the Luna packet, which places the review outside the host where the packet was written. That
is the operator account of this machine. The SPEC-048 statement also describes this machine as seen from the operator's
PATH. A definition limited to the laboratory account would place the review on the host that the packet excludes, and it
was written after finding that the condition could not be met. Step 2 already fixed the outcome for this case. A Claude Code
session on the same machine fails the same condition.

**Alternatives discarded.** Run the review on the operator account (above); install Codex somewhere for the review (the
packet forbids it); use an API-key route (Codex spend for this review is EUR 0).

**Risk.** D5 stays without its second half until an owner or founder act.

**How to undo it.** Nothing ran and nothing was installed. A later review adds its own record.

**What forces a review.** The owner supplies another host, or the founder records the reading of item 2.

**Conditions that can be checked.** The disposition record carries the "Not obtained" line and both open items, word for word;
the diff has no file under `specs/048-harness-variant-laboratory/evidence/` or `specs/065-native-claude-containment/`.

**Evidence.** [luna-packet-20261213.md](../review/luna-packet-20261213.md) lines 9 to 11;
[SPEC-048 founder review](../../048-harness-variant-laboratory/evidence/founder-review-20261031.json) lines 36 and 44;
[SPEC-048 founder decisions](../../048-harness-variant-laboratory/evidence/founder-decisions-20261215.json) line 83;
[SPEC-065 account survey](../../065-native-claude-containment/evidence/session-context-survey-20261113.json) (two user ids).
On 2026-12-22 `command -v codex` found a binary on the operator's PATH, and ChatGPT.app contains another. No session was
started.

**What the second agent changed.** It refuted the draft. The more conservative option is the decision above.

## S050-carry. Where the gaps stay visible

**Question.** Where are the open SPEC-050 items carried so that they stay visible?

**Decision as applied.** In three places, changed in the pull request that closes HAR.3:

1. **Tracking.** SPEC-050 gets the milestone `Deferred` and the state `open`. T001 to T011 are pinned to HAR.3 in the
   same change that adds HAR.3 to `closed_milestones`, and not before, because the tracking test accepts a pin only in
   a closed milestone. #653 (T012) and #641 (parent) stay open in Deferred. SPEC-050 stays in
   `project_review_pending`. The SPEC-050 row of `docs/development/SPEC_MILESTONE_INDEX.md` changes to Deferred.
2. **Deferred description and the parked-work table of `docs/STATUS.md`.** Both carry the text below. The HAR.3 row of
   STATUS (line 268) is rewritten with dates. The HAR.2 row (line 267) is a closed record and gets at most a dated
   addition.
3. **Exit package.** The same text goes in the section "owner-only, not obtained", next to the open SPEC-084 question.
   The package is prepared; it declares nothing.

> SPEC-050 T012 (portfolio validation), task open, not approved. Recorded: offline portfolio refresh, pr result, GPT-6
> review of 2026-11-24 (accepted by the owner as the first half of D5). Not run: the delta model review; no host outside
> the laboratory machine was available to the agent. Open, owner-only: (a) D6 human usability observation, 20-30 guided minutes by a person,
> schedulable when alpha.10 with the SPEC-080 harness skill is published; if alpha.10 is not published it has no venue;
> (b) human review and founder approval of the portfolio (OQ-4); (c) a host for the delta model review, or the founder's
> reading of what counts as outside the laboratory host; (d) the founder's answer to OQ-3, whether the 2026-11-24 review
> meets D5 as amended; the Luna review was never obtained and owner decision 14 (re-send to Luna) is not fulfilled; (e) the
> founder's re-check of the SPEC-048 statement that Codex is absent; (f) whether owner decision 11 of 2026-12-13
> allows dated additions to the frozen reports and task list. None of this is approval.

The word "recorded" covers only what exists when the text is written. If a delta review has run by then (S050-O5), the text
says so.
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

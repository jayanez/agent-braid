# SPEC-082: delegated decisions on the corpus closure (2026-12-22)

Decided by the tech lead agent under the owner's delegation of 2026-12-22. The delegation, its
limits and the approved plan readings are in
`docs/development/plans/har-owner-delegation-20261222.md` (sections 1 to 6).

| Role | Model |
|---|---|
| Decision (tech lead agent) | Claude Fable 5.2 |
| Independent refutation (second agent) | Claude Fable 5.2, separate session |
| Transcription | Claude Opus 5.6 |

Label: `model`. These are delegated decisions. They are not an approval, a review or an answer of
the owner, the founder or any person. This record runs nothing, ticks no task and closes no issue;
`executionAuthorization` stays false. Where the two agents differed, the more conservative option is
the one written here, as the delegation requires.

Additions by the transcription: the correction of the supplementary Codex pass in S082-D2
("Correction found at transcription") and the reading of condition (d) in S08x-D4 ("Transcription
note"). Both were confirmed on 2026-12-23, with a dated line in the decision.

Paths are relative to this spec folder unless they start with `docs/`, `schemas/`, `agent_braid/`,
`tests/` or `specs/`. Line numbers were checked on 2026-12-22.

| Decision | Subject | Second agent | Applied |
|---|---|---|---|
| S082-D1 | T008, T012 and T013 without the 7 private tasks | amend | with its amendments |
| S082-D2 | Remaining disagreements | amend | with its amendments and one factual correction |
| S082-D3 | T016 freeze | amend | with its amendments and approved reading 6; the tick waits for the owner |
| S08x-D4 | Amendment that admits a delegated freeze | amend | with its amendments |
| S08x-D8 | Record contradictions and stale issues | amend | with its amendments |
| S08x-O4 | Open tasks move to Deferred with their issues | amend | with its amendments |

S083-D5, S083-D6 and S083-D7 are in
`specs/083-capability-regression-evals/evidence/delegated-decisions-20261222.md`. S083-D6 also fixes
the `forbiddenClaims` list that `evidence/t016-freeze.json` must carry.

The acts below (files, issue closures and moves, manifest status) happen in later pull requests of the plan.
Each one gets an independent review and is merged by the orchestrator agent under the owner's
authorization, by squash (`docs/development/plans/har-owner-delegation-20261222.md`, section 3 and
reading 1), without auto-merge (`docs/development/plans/har-closure-wave-plan-20261222.md`, "Waves").

## S082-D1: closing T008, T012 and T013 without the private tasks

**Question.** How do T008, T012 and T013 close without the 7 `private-holdout` tasks?

**Decision as applied.** Split each task by scope with a dated line in `tasks.md`. No box is ticked,
because each task text names the private store and T012 says it is not ticked until the private
reviews exist.

| Task | Public scope | Private scope |
|---|---|---|
| T008 | Done: 28 of 30 built; `pr-1074` and `pr-1084` rejected as not expressible | Moved, not done |
| T012 | Done: 27 blind Claude reviews, 27 blind Codex reviews, 27 and 27 critiques, 27 adjudication entries, `unresolved` empty | Moved, not done |
| T013 | Done with a limit: 28 rows, every cutoff relation "cutoff not stated" | Moved, not done; the model knowledge cutoffs move too |

- "Moved" means that the task moves to Deferred (24) with SPEC-082 and with its own issue, #1554,
  #1558 or #1559. Each issue stays open and is not closed by hand. S08x-O4 has the mechanism and the
  comment text.
- The comment on the parent #1546 says that private-holdout batch 1 (construction, QA, reviews,
  contamination rows, model cutoffs) is owner-only, and that any private construction or new
  commitment goes into a new manifest version, not into the batch-1 manifest.
- The private section of `corpus/manifest.json` stays byte-identical: 7 pending, placeholder
  commitments, `useCount` 0. The 7 tasks are not marked `withdrawn`; that status means the private
  store was deleted, which is not established.
- The tech lead agent does not fill in knowledge cutoffs. They stay an owner input, required before
  any registration that names agents under test.
- No existing evidence file is edited. `evidence/t008-tasks.json` and
  `evidence/t013-contamination.json` keep their `pending` entries and `evidence/t012-reviews.json`
  keeps its `scopeNotMet` entry. The gap is restated only in the `tasks.md` lines and in
  `evidence/t016-freeze.json`.

**Reason.** The tech lead agent may not open the private store, so the private half cannot be done,
verified or declared withdrawn. Ticking would lower a stated criterion; leaving the issues in HAR.4
would leave the milestone without an end state. An unticked task with a dated "not done" record
already has a precedent (SPEC-083 T008). Seven private tasks could not support a verdict anyway (the
minimum is 20), and the owner already accepted descriptive-only results for this corpus.

**Alternatives discarded.**

- Tick the three tasks on the public half: lowers the criterion in the task text.
- Mark the 7 tasks `withdrawn` or empty the private section: asserts a deletion that is not
  established.
- Have models build or review substitute private tasks: would publish or simulate private content.
- Leave the issues open as blocked inside HAR.4: no end state.
- Close the issues as not planned while the tasks stay unticked: the next tracking apply reopens them.
- Fill in cutoffs from vendor pages: T013 asks for stated cutoffs and the agents under test are not
  named.

**Risk.** The parked issues may never be picked up, which would leave batch 1 without a private half.

**How to undo it.** Undo the move as S08x-O4 says and delete the dated lines. No corpus file changes.

**What forces a review.** The owner supplies private construction, review or contamination records,
deletes the private store, or states model cutoffs.

**Checks.** `tasks.md` still shows `- [ ]` for T008, T012 and T013, each with a dated line that
names the end state and its open issue; the `privateHoldout` section is unchanged; #1554, #1558 and
#1559 are open in Deferred and carry the S08x-O4 comment; `python3 -m scripts.validate_spec_kit` passes.

**Evidence.** `tasks.md:68-79` (T008), `tasks.md:148-152` (T012), `tasks.md:183-191` (T013);
`spec.md:527-529` and `spec.md:589-590` (`withdrawn`); `evidence/t008-tasks.json:123`,
`evidence/t013-contamination.json:23` (`pending`); `evidence/t012-reviews.json:42` (`scopeNotMet`);
`corpus/manifest.json` `privateHoldout`; `evidence/owner-decisions-20261201b.md` (item 2);
`specs/083-capability-regression-evals/tasks.md:79-80` (precedent). The private store was not opened
or looked for.

**What the second agent changed.** It named the destination milestone, so that the move can be checked,
and removed a step that would have edited committed evidence files. The first applied text closed the
three issues in favour of a successor issue; S08x-O4 replaced that.

## S082-D2: remaining disagreements

**Question.** How is each remaining disagreement recorded without calling it an owner adjudication?

**Decision as applied.** No new adjudication is written for the 27 public tasks.
`corpus/reviews/adjudication/adjudication.json` stays byte-identical: label `human`, adjudicator
`owner`, 27 entries, `unresolved` empty. The tech lead agent adds nothing to it and signs nothing in
it.

- A disagreement that appears later (private tasks or a new review) is recorded as unresolved in the
  sense of REQ-008 until the owner rules. The task stays `qa-incomplete`.
- The tech lead agent may write `corpus/reviews/delegated-dispositions/<taskId>.json`. It carries
  label `model`, the author "tech-lead-agent (delegation 2026-12-22)", the model id and version, the
  hashes of both blind reviews and both critiques, a working disposition, and the line "not an
  adjudication under REQ-008; cannot support qa-passed".
- That file is advisory only. It changes no `qaStatus`, no entry of `corpus/gap-classes.json` and no
  membership of the clean or analysis subset. It may only add the task to a list named "unresolved,
  owner ruling needed".
- It may be written only while no trial outcome exists for that task. Once one exists, only the
  owner may record anything about subset membership.

Housekeeping, with no receipt rewritten:

- (a) `corpus/reviews/cross-critiques/claude-on-codex/index.json` stays byte-identical. Its summary
  counts describe the critiques of 2026-12-14, so the T016 freeze record lists it as an erratum: it
  cites the index's own fields (`summary.codexVerdicts` 22 reject and 5 accept,
  `liveDispositionCounts` 26 `accept` and 1 `needs-owner`) and gives any live count as recomputed
  from the 27 per-task critique files at freeze time, with the command. The freeze binds per-task
  review hashes, not the index.
- (b) No further Codex session is spent on the supplementary pass. REQ-008 does not require it. See
  the correction below.
- (c) The 28 QA records keep empty `blind`, `critiques` and `adjudications` lists. Linking them
  belongs to the later task that could make a task `qa-passed`; none can reach it without an
  exploit-agent venue.
- (d) The sentence at `tasks.md:179-181`, which says that the adjudication and the labels are still
  to be written, is out of date. It gets a dated correction line; the old text stays.

**Correction found at transcription.** Both agents described the supplementary Codex pass as stopped
at 13 of 27, with 14 records missing. The index says otherwise. The pass stopped twice, was resumed
under two owner amendments, and then ran its last 15 tasks without a stop
(`corpus/reviews/codex-supplementary/index.json:234-255`);
`evidence/owner-decisions-20261213.md:117` records it as 27 of 27. It shows 13 live records because
the other 14 describe statements that were later rebuilt and were moved, unedited, to the
`superseded-20261216/` and `superseded-20261216b/` folders. The index calls the pass a one-off that
is not rerun on the rebuilt tasks. The applied text of (b) is therefore: "supplementary pass run on
27 of 27 tasks; 13 records live, 14 superseded by rebuilt statements; not rerun; not required by
REQ-008". The effect is the same: no session is spent.

Confirmed as written by the tech lead agent (Claude Fable 5.2) on 2026-12-23; counts re-read in the
tree: 13 live, 14 superseded, `notRun` empty. A second agent checked it the same day and it stands.

**Reason.** REQ-008 names the owner as the one who settles disagreements and refuses a model review
labelled human, and the delegation does not let a simulation count as a human review. In the public
half nothing is unresolved, so the correct act is to add nothing. Leaving the receipts untouched
keeps the hash chain.

**Alternatives discarded.**

- Write entries into `adjudication.json`, or a new record labelled `human`: a simulated human
  review.
- Amend REQ-008 to admit a model adjudicator: lowers a criterion.
- Let the majority of the two models decide: REQ-008 says a majority is not a consensus.
- Regenerate the outdated critique index: changes a review file after adjudication for no gain.
- Spend Codex sessions on the supplementary pass: no requirement asks for it.

**Risk.** A delegated disposition could later be misread as an adjudication. The outdated index
stays in the tree and can mislead a reader who does not see the erratum.

**How to undo it.** Delete the `delegated-dispositions` folder, if any file was written, and the
dated correction line. The adjudication record is never touched.

**What forces a review.** An owner ruling, which goes into the human-labelled record by the owner's
own act; or a recomputation that finds an entry whose cited hashes no longer match.

**Checks.** The SHA-256 of `adjudication.json` is still `1598d83c…`, the value that
`evidence/t012-reviews.json` binds; no file labelled `human` has a model as author; no
`corpus/qa/pr-*.json` has `qaStatus` `qa-passed`; the freeze record carries the erratum of (a).

**Evidence.** `spec.md:152-165` (REQ-008, SC-008); `spec.md:470-479` (OD-31);
`corpus/reviews/adjudication/adjudication.json`; `corpus/gap-classes.json`;
`corpus/reviews/cross-critiques/claude-on-codex/index.json:36` and `:673`. A recount of the 27 live
critique files at transcription gave 21 reject and 6 accept for the Codex verdicts, and 26 `accept`
and 1 `needs-owner` for the dispositions.

**What the second agent changed.** The first draft placed an unresolved task outside the clean and
analysis subsets by default. The second agent removed that, because it would let a model change a
subset the owner preregistered before any trial. It also required the erratum counts to be
recomputed instead of copied.

## S082-D3: the T016 freeze

**Question.** How does T016 close with open private halves, 0 `qa-passed` tasks and a manifest that
lists two tasks that were never built?

**Decision as applied.** The freeze has two parts.

*Part A: the freeze record.* Write `evidence/t016-freeze.json` with label `model`, the words
"delegated decision", `decidedBy` "tech-lead-agent under owner delegation 2026-12-22" and
`executionAuthorization` false. It contains:

1. The manifest SHA-256 before the change (`7455b3b9…`) and after it; the hashes of
   `corpus/gap-classes.json` (`31b8555d…`), `corpus/contamination.json` (`21bee503…`),
   `corpus/reviews/adjudication/adjudication.json`, `evidence/t009-ablation.json` (`98a79c97…`) and
   each task record.
2. Counts per partition (15 discovery, 15 holdout, 7 private-holdout), per stratum (all `repair`)
   and per lineage, and the QA status per task (27 `qa-incomplete`, 3 `rejected`, 7 private
   `pending`).
3. The H1 line, in these words: "H1 not met in batch 1: 0 qa-passed of 20; cause: exploit agent
   not-run because no venue exists; 27 tasks passed the local checks; this is a feasibility result,
   not evidence that the tasks fail QA".
4. The `private-holdout` count: 0 `qa-passed` of 20; 7 assigned, 7 pending.
5. The OD-13 ablation, descriptive only: 239 hunks, 163 graded, 55 ungraded, 20 graded-by-import, 1
   run-error; median 0.20, maximum 0.50.
6. The OD-14 and OD-31 labels: 1 `clean`, 26 `with-gap`; an analysis subset of 16 (7 discovery and 9
   holdout, over 6 lineages).
7. Record validation reported per entry, with the loop described: 28 match; `pr-1074` and `pr-1084`
   are `record-missing` because they were never built. The record notes that `validate_manifest`
   itself stops at the first missing record.
8. A statement that the 7 private commitments are placeholders over inventory entries and that real
   commitments go into a new manifest version.
9. `scopeNotMet` for the private 7; the errata (the index of S082-D2, with recomputed counts, and
   the owner-packet figures 56 and 0.222, superseded by 55 and 0.20).
10. `regressionEligibleTasks` empty, with the reason that `qa-incomplete` tasks are not handed to
    SPEC-083 regression use.
11. A statement that this freeze does not by itself start the owner decision of 2026-12-13 to seal
    SPEC-083 T009 after the freeze. Sealing stays an owner act.
12. The dependency "T009–T015" as an open point: T012 and T013 are open, so it is not met as written.
    The reading "each of T009 to T015 has a recorded end state" is listed for the owner to
    confirm. Its basis is `spec.md:568-571`: evidence "passing or failing". The freeze does not rest
    on that reading; the T016 tick does.
13. The result of each condition (a) to (h) of the T016 amendment, and the 20 `forbiddenClaims` of
    S083-D6.

*Part B: the status change and the handoff.* Done only when both hold:

- the delegation record is in the repository and cited. It is
  `docs/development/plans/har-owner-delegation-20261222.md`; its reading 6 admits a delegated freeze
  that is labelled as such;
- conditions (a) to (h) of the T016 amendment in `tasks.md` hold. Condition (h) needs the six named
  suites with 0 failures, 0 errors and 0 skipped tests, with `jsonschema` installed, and their run counts
  or the CI `validate` run in the freeze record.

Then exactly one field changes in `corpus/manifest.json`, `status` from `draft` to `frozen`, and a
dated line in the `tasks.md` of SPEC-083 and of SPEC-084 hands over the manifest hash and says that
zero tasks are eligible for gate use. If either point is missing, T016 ends as "freeze record written,
status flip awaiting owner".

*The T016 box.* Part B does not tick it. T016 stays `- [ ]` with the dated line "freeze recorded; tick
awaits the owner's confirmation of the dependency reading". It is ticked only when the owner has
confirmed the reading of item 12 on record, or when T012 and T013 are ticked. If neither has happened
when HAR.4 closes, T016 moves to Deferred with its issue #1562 open (S08x-O4).

No record is invented for `pr-1074` or `pr-1084`, and the validator does not change.

**Reason.** The spec says that a yield below 20 `qa-passed` tasks completes verification as a
feasibility result and that verification is complete only when the freeze record exists. Every
figure that SC-013 asks for can be stated truthfully today. No trial outcome exists, so the step
stays reversible. Reporting the two `record-missing` entries is more exact than hiding them.

**Alternatives discarded.**

- Remove `pr-1074` and `pr-1084` from the manifest, or add placeholder records: changes the frozen
  assignment or fabricates records.
- Change the validator to skip rejected entries first: a rule change made so that the current data
  passes.
- Wait for the private half before the freeze: blocks the freeze, which the owner admitted as a
  delegated act, on work that the tech lead agent cannot do.
- Tick T016 on the delegate's own reading of the dependency: reading 6 of the delegation admits the
  freeze, not a change of what the task depends on, and S082-D1 keeps T012 and T013 open on their text.
- Report 27 as the yield: `qa-passed` needs the exploit agent and the full review chain; the count
  is 0.
- Write the record and leave the status `draft` for good: the handoff is defined as a frozen
  manifest by hash. This remains the fallback when a condition fails.

**Risk.** The frozen manifest still fails full record validation for two entries. The freeze is made
by a model where the schema text names the owner; the amendment makes that visible, but the owner
may object. The change of manifest hash can confuse a record that cites `7455b3b9…`; none did before
this one (`git grep`, 2026-12-22).

**How to undo it.** Revert the single commit that changes the status and adds the freeze record and
the handoff lines. Nothing depends on the new hash unless SPEC-083 T009 is later sealed against it.

**What forces a review.** A named suite fails; `corpus/manifest.json` turns out to be a SPEC-065
hash input; the owner objects to a delegated freeze; or a recount differs from a figure above.

**Checks.** The diff of `corpus/manifest.json` is one line; `validate_manifest` passes with status
`frozen` and no records; `regressionEligibleTasks` is empty; the counts equal the manifest; T016 is
unticked unless the owner's confirmation is on record or T012 and T013 are ticked.

**Evidence.** `tasks.md:212-220` (T016) and the amendment after it; `spec.md:216-226` (REQ-013,
SC-013); `spec.md:566-573` (exit criteria); `plan.md:24-27` and `validation-plan.md:21`
(`qa-incomplete` tasks are not handed to regression use);
`schemas/0.3.0-experimental/harness-corpus-manifest.schema.json:28-34` (the owner freezes);
`agent_braid/harness_task_corpus.py:281-284` (`record-missing`) and `:302-320` (the after-outcome
guard); `corpus/manifest.json:737` (status), `:847-855` and `:874-882` (the two unbuilt tasks);
`evidence/owner-decisions-20261213.md:11` and `:45`; `evidence/t006-partition.json:127` (placeholder
commitments); `docs/development/plans/har-owner-packet-20261213.md:72` (superseded figures) and
`:98-108` (the twelve SPEC-065 paths; the manifest is not one of them). The hashes and counts of
items 1, 2, 5, 6 and 7 were recomputed at transcription and match. The six suites were not run for
this record.

**What the second agent changed.** It split the freeze into two parts and made the status change
depend on a delegation record in the repository, which now exists. It replaced "negative feasibility
result" with the H1 wording above, because the exploit agent did not run and no task failed for that
reason. It added two suites that read the committed corpus, the per-entry validation loop, the note
on placeholder commitments and item 11.

**What the independent review of the pull request changed.** The first applied text ticked T016 in
Part B while item 12 was still waiting for the owner. The tick now waits too. Condition (h) asked only for
0 failures, which a suite skipped for lack of `jsonschema` meets; it now also excludes errors and skips.

## S08x-D4: the amendment that admits a delegated freeze

**Question.** Which dated amendment admits a delegated decision where SPEC-082 and SPEC-083 require
the owner?

**Decision as applied.**

- One dated amendment under T016 in `tasks.md`, with conditions (a) to (h). The text there is the
  rule; it is not repeated here. It was added together with this record.
- Under SPEC-083 T009, one note only: sealing and the ledger entry are not delegated.
- No text of a requirement or success criterion changes in either `spec.md`.

**Reason.** The delegation asks for a dated amendment with checkable conditions wherever a spec
needs an owner "yes". Condition (e) draws the line where the limits of the tech lead agent are.

**Alternatives discarded.**

- Rely on the delegation without amending the task: the repository would say "owner" where a model
  acted.
- Replace "owner" with "owner or delegate" throughout: also covers REQ-008 adjudication and sealing.
- Amend requirements in `spec.md`: not needed, and that file is bound by hash in
  `corpus/reviews/adjudication/adjudication.json`.
- Put the same amendment under SPEC-083 T009: a seal can never meet the conditions.

**Risk.** The amendment is written by the delegate. If the owner's delegation is narrower than read
here, the freeze would lack authority.

**How to undo it.** Remove the two dated lines and revert the T016 freeze, the only act taken under
them.

**What forces a review.** The owner narrows or withdraws the delegation, or a condition proves false
for the freeze.

**Checks.** `evidence/t016-freeze.json` cites the amendment and gives the result of each condition;
no file made under it is labelled human or owner; the diff of the cycle touches no requirement text.

**Evidence.** `docs/development/plans/har-owner-delegation-20261222.md` (sections 1, 4, 5 and 6);
`schemas/0.3.0-experimental/harness-corpus-manifest.schema.json:28-34`; `GOVERNANCE.md:13-14`
(structural checks are not founder approval);
`specs/083-capability-regression-evals/contracts/regression-protocol.md:66-83` (the ledger is kept
with the private split and a use counts whether or not the run completes).

**What the second agent changed.** The first draft put the same amendment in both specs. The second
agent limited it to T016, asked for a repository record that quotes the owner's delegation, named
the suites of condition (h) and added the exclusion of SPEC-083 sealing and any ledger entry. That
record is the plan-level delegation record, not a second copy in this folder.

**Transcription note.** Condition (d) read "no measured outcome of the affected tasks". Taken
literally it would count the T009 and T010 QA runs, which T016 requires to exist. The amendment says
that the outcome meant is a trial outcome, the sense in which REQ-004 and REQ-009 use the word
(`spec.md:98-100`, `:167`, `:530`).

Confirmed as written by the tech lead agent (Claude Fable 5.2) on 2026-12-23. A QA run of a
reference or exploit solution is not a trial outcome; any candidate trial outcome of an affected
task makes (d) false. A second agent checked it the same day and it stands.

## S08x-D8: record contradictions and stale issues

**Question.** How are the remaining record contradictions and stale issues of SPEC-082 and SPEC-083
handled at closure?

**Decision as applied.** Dated lines and issue comments only; earlier text is never edited, and no
line is added to either `spec.md`.

1. #1555 and #1556 (T009, T010) close with their evidence files cited and "public scope only; all 27
   remain qa-incomplete". #1557 (T011) closes with "exploit agent not-run: no venue (SPEC-084 T007
   blocked); every task recorded qa-incomplete as the task text allows; not an exploit
   verification".
2. #1571 stays open and moves to Deferred with SPEC-083 (S08x-O4). Its comment cites
   `specs/083-capability-regression-evals/evidence/t008-not-done-20261201.md`. SPEC-083 T008 stays
   unticked and is not done. Closing it as not planned would need a cancellation record that the owner
   adopted; the agent does not write one.
3. `plan.md:103-107` and `specs/083-capability-regression-evals/tasks.md:93` get a line that OD-31
   supersedes the OD-14 wording.
4. The freeze record notes that `evidence/t006-partition.json` expects T008 to replace the
   placeholder commitments, while the validator refuses that change after an outcome. The rule is:
   new commitments go into a new manifest version.
5. OQ-1 stays open and undecided (owner). It is listed in the comment on #1546; `spec.md` and
   `agent_braid/harness_verification.py` are not edited.
6. The subset-reporting gap and the REQ-011 wording conflict of SPEC-083 (S083-D5 and S083-D7) are
   listed in the comment on #1563 as owner items.

**Reason.** These fixes make the records agree and change no measurement. Added lines keep the
history readable.

**Alternatives discarded.** Rewrite the old sentences (destroys the record of what was believed
when); implement OQ-1 now (an undecided owner question on a verification module); leave ticked tasks
with open issues (the milestone count stays wrong).

**Risk.** Closing #1555 to #1557 together can hide that 27 tasks are still `qa-incomplete`; the fixed comment
texts are there to prevent it.

**How to undo it.** Reopen #1555 to #1557, undo the move of #1571 and remove the dated lines.

**What forces a review.** `scripts.validate_spec_kit` refuses the added lines, or the owner answers
OQ-1.

**Checks.** #1555, #1556 and #1557 close with the stated text and #1571 is open in Deferred; the diff shows added lines only in
`tasks.md` and `plan.md`; `agent_braid/harness_verification.py` is unchanged; SPEC-083 T008 is still
`- [ ]`.

**Evidence.** `tasks.md:101-147` (T009 to T011 ticked); `evidence/t011-exploit-agent.json`;
`specs/083-capability-regression-evals/tasks.md:79-80`; `plan.md:103-107`; `spec.md:470-479` (OD-31)
and `:493-495` (OQ-1); `evidence/t006-partition.json:127`;
`agent_braid/harness_task_corpus.py:318-320`. On 2026-12-22 the issues #1555, #1556, #1557 and #1571
were open in HAR.4 (read-only query).

**What the second agent changed.** The first draft closed OQ-1 as not done; a delegate cannot close
an owner question, so it stays open. #1557 got its own comment, because its result is that the
exploit agent did not run.

## S08x-O4: open tasks move to Deferred with their issues

**Question.** S082-D1, S083-D5, S083-D7 and item 2 of S08x-D8 first closed six issues as not planned
while their tasks stay unticked, and the tracking apply reopens such an issue. Which mechanism keeps
them truthful and lets milestone #37 reach 0 open issues?

**Decision as applied.** SPEC-082 and SPEC-083 move whole to Deferred (milestone 24). The issue of
every unticked task stays open there, and so do the parents #1546 and #1563. No issue is closed as
not planned or by hand, no successor issue is created, and no state override or cancellation record is
written. This replaces the closing steps of those four decisions. Their task states and evidence files
stand.

1. The HAR.4 closing pull request gives `082-harness-task-qa-infra-controls` and
   `083-capability-regression-evals` the milestone `Deferred` and the state `open` in
   `docs/development/github-tracking.json`. It pins every ticked task of both specs to
   "HAR.4 — Harness evaluation platform", next to the four SPEC-084 pins, in the same change that adds
   HAR.4 to `closed_milestones`: 7 for SPEC-083, and 12 for SPEC-082, or 13 if T016 is ticked by then.
   `tests/test_github_tracking.py` raises the pinned count by exactly that number. It also asserts that
   both specs are in Deferred and that every unticked task of both, read from `tasks.md` at the pull
   request head and not from a fixed list, resolves to Deferred with state `open`. The rows of SPEC-082
   and SPEC-083 in `docs/development/SPEC_MILESTONE_INDEX.md` change in the same pull request.
2. After the merge and before the apply, the issue of every unticked SPEC-082 and SPEC-083 task
   (#1554, #1558, #1559, #1571, #1572, #1573, and #1562 if T016 is unticked) and the parents #1546 and
   #1563 are moved by hand to Deferred and read back. The four closed SPEC-084 issues #1575, #1576,
   #1577 and #1581, which step 3 of the closure order moved to Deferred, are moved back by hand to HAR.4
   and read back. Then come the scoped audits of #37 and #24, the
   apply with the printed digest, and a second audit with no operation.
3. The opening condition of that pull request reads: "#37 shows 0 open issues, apart from the issues of
   the unticked SPEC-082 and SPEC-083 tasks and their two parents, listed by number in the pull
   request". The parents #1546 and #1563 stay open in Deferred.
4. Each moved task issue gets one comment: "Moved to Deferred, not done. The task is unticked in
   tasks.md. End state: `<state>`. Record: `<path>`. Reopen condition: `<condition>`. Tracking move by
   the tech lead agent under the owner's delegation of 2026-12-22; not an approval;
   executionAuthorization false."

   | Issue | Task | End state in the comment |
   |---|---|---|
   | #1554, #1558, #1559 | SPEC-082 T008, T012, T013 | "private scope moved, not done; public scope done" |
   | #1562, if T016 is unticked | SPEC-082 T016 | "freeze recorded; tick awaits the owner's confirmation of the dependency reading", or "freeze record written, status flip awaiting owner" (S082-D3, Part B) |
   | #1571 | SPEC-083 T008 | "not done by owner decision of 2026-12-01" |
   | #1572 | SPEC-083 T009 | "blocked on owner act (seal and ledger entry)" |
   | #1573 | SPEC-083 T010 | "blocked: no admissible trial source and no sealed registration; no verdict" |

5. What the successor issues were to carry goes as one comment on each parent, into the Deferred
   description and into the parked-work table of `docs/STATUS.md`:
   - #1546: private-holdout batch 1 (construction, QA, reviews, contamination rows, model cutoffs) is
     owner-only; new commitments go into a new manifest version; OQ-1 is open.
   - #1563: the T009 pre-seal sheet is a proposal; the subset-reporting gap; the REQ-011 wording
     conflict; reopen when SPEC-084 T007 is unblocked, or when a laboratory bridge is admitted after
     2027-01-14 with a new SPEC-065 qualification.
6. #1555, #1556 and #1557, whose tasks are ticked, close through the scoped apply of #37 in step 0 of the closure
   order. The comments of item 1 of S08x-D8 are posted before that apply.
7. The dated lines in `tasks.md` say "moved to Deferred with its issue #`<n>` open".

T016 is not ticked to avoid the move. The HAR.4 description names both specs as moved, with each open
task, T016 included if it is open.

**Reason.** `scripts/sync_github_tracking.py` derives the state of an issue from the source: open unless
the task is ticked, has one of the three state overrides, or has a cancellation record that an owner
adopted. A hand-closed issue with an unticked task is an operation in every later audit. An open issue in
Deferred says what is true: the work is parked and not done.

**Alternatives discarded.**

- Close as not planned with a successor issue: the next apply reopens the issues.
- Add state overrides: the test fixes the set at three.
- Write cancellation records: they need adoption by the owner, who said "not done" of SPEC-083 T008, not
  "cancelled".
- Tick the tasks on their public half: lowers the criterion written in each task.
- Leave the specs in HAR.4 and close it with open issues: the closing condition is 0 open.
- Move both specs earlier without pins: their closed issues would change milestone twice.

**Risk.** Deferred grows by eight or nine open issues and they can be overlooked; the exit package repeats
them. HAR.4 closes while both parents are open elsewhere, so its description has to say so.

**How to undo it.** Revert the tracking change, move the issues back to HAR.4 by hand, reopen the
milestone and run the guarded apply. The comments stay as history.

**What forces a review.** The owner records a cancellation or a closure for one of these tasks, or asks
for a successor issue; or a scoped audit of #37 or #24 shows an unexpected operation.

**Checks.** `python3 scripts/sync_github_tracking.py source` and `tests/test_github_tracking.py` pass,
with `task_state_overrides` still holding three keys and no new cancellation; the second audits of #37 and
#24 show no operation; every SPEC-082 and SPEC-083 issue named in item 2 is open in
Deferred, and the four SPEC-084 issues named there are closed in HAR.4.

**Evidence.** `scripts/sync_github_tracking.py:31-71` (cancellations), `:302` (state from the source) and
`:439-450` (`set_state`); `tests/test_github_tracking.py:163-167` and `:227`;
`docs/development/github-tracking.json:389-396`;
`docs/development/plans/har-closure-order-20261222.md` ("Tracking limits"). Ticked tasks, counted in the
two `tasks.md` files on 2026-12-22: 12 in SPEC-082 and 7 in SPEC-083.

**What the second agent changed.** The first draft worked from a fixed list of six tasks and left out T016
(#1562), which is open today. The applied text covers every unticked task at the pull request head.

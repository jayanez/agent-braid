# SPEC-084: delegated decisions of 2026-12-22

Decided by the tech lead agent under the owner's delegation of 2026-12-22
([delegation record](../../../docs/development/plans/har-owner-delegation-20261222.md), sections 1, 4
and 5). Models: decision, Claude Fable 5.2; independent refutation, Claude Fable 5.2 in a separate
session; transcription, Claude Opus 5.6. Where the second agent asked for a change, the more
conservative option is the one applied and written here.

These are decisions of a model agent. They are not an answer, review or approval by the owner, the
founder or any other person, and they are not legal advice. This record authorizes no gate run, no
container, no credential use, no quota use and no message to the provider. `executionAuthorization`
stays false.

This record decides; it does not carry out the changes. At the time of writing
`evidence/t007-feasibility.json`, `evidence/t004-outcome.json`, `tasks.md`, `spec.md`, the tracking
file and `docs/STATUS.md` are unchanged. Later pull requests apply them in the order of the
[closure order](../../../docs/development/plans/har-closure-order-20261222.md). Line numbers in this
record are those of `ba7588d4`; the correction pull request shifts some of them.

| ID | Subject | Result | Second agent |
|---|---|---|---|
| S084-1 | Provider terms, T004 | T004 stays blocked, reason `terms-blocked` | amended |
| S084-2 | The T007 record | Correct the false gate results; the outcome stays `blocked` | amended |
| S084-3 | T005 and T006 | Not run, moved to Deferred, unticked | stands |
| S084-4 | The rest of the spec | SPEC-084 moves whole to Deferred with a reopen condition | amended |

## State of the terms check

The terms findings behind S084-1 come from a **first read** on 2026-12-22 of the seven official pages
that the [2026-12-02 draft](t004-terms-check-draft.md) lists as S1 to S7, and of a few further provider
pages, some of them through a tool that summarizes. Neither deciding agent fetched any page again. **The
literal re-read is still to be done.** Until it is done, every statement below about the content of a page
is a paraphrase that has not been checked against the text. The only words quoted here are two that the
draft already quotes.

## S084-1. Provider terms and T004

**Question.** Do the official provider terms read on 2026-12-22 change the blocked outcome of T004 and
T007?

**Decision as applied.** No. T004 stays blocked (reason `terms-blocked`) and T007 does not become
feasible. No authentication attempt, no credential use and no proxy run. A later pull request:

1. Fetches each of the seven pages again, verbatim, with no summarizing tool. It records the URL, the
   effective date shown, the fetch date and the SHA-256 of the fetched text. A page that cannot be
   fetched verbatim is listed as "not re-read" and contributes no quotation. Any further page that the
   check uses gets the same treatment.
2. Writes `evidence/t004-terms-check-20261222.md`, headed "terms check by the tech lead agent under
   delegation; research, not legal advice; not an owner decision; it does not reopen T004". Its result
   is "unresolved: not shown to allow the route". It quotes only text copied from a verbatim fetch, in
   short excerpts, and labels everything else as paraphrase. It answers four points separately. The
   first read gave:

   | Point | First read, to be confirmed |
   |---|---|
   | The holder's own non-interactive use of the unmodified client with the holder's own token, also in a container | Documented. No page says that this documentation is the explicit permission that the consumer terms ask for |
   | A gateway that passes requests through while the client holds the login | Documented as a mechanism only |
   | The chosen OD-3 (a) route: a host proxy that stores the token and adds it to the request | No source permits it, and the clauses on intermediating credentials and on routing requests through consumer subscriptions point against it |
   | Many repeated evaluation trials as ordinary use | Not answered |

3. Adds in that new file a dated note on the 2026-12-02 draft, which stays as written. The note says
   only that the draft quoted the Usage Policy clause up to "unauthorized means" (draft, line 46), and
   that the text fetched on the stated date continues beyond that point, followed by the verbatim
   continuation. Whether the version effective on 2026-11-12 already had that continuation is "not
   verified", unless an archived copy is cited by URL and retrieval date. The first read reports that it
   did, from an archived copy (<https://assets.claude.com/88cf16e8b7d203be16d2c726bcd28a6ec7c7f5c8.pdf>),
   and that the current version is effective on 2026-12-08; the re-read has to confirm both.
4. Lists two other routes as **not admitted**, each needing the owner: OD-3 (b) (the token, or a
   read-only mount, inside the container) and API credits included in a plan. Neither is adopted,
   costed or tested.
5. Prepares `evidence/t004-terms-question-draft-20261222.md` with two questions for the provider: a
   single-user host proxy that adds the holder's own subscription token, and repeated unattended
   evaluation trials in containers as ordinary individual use. The file carries the header NOT SENT and
   no recipient address. Only the owner may send it.

Silence, the absence of a prohibition and technical documentation are each recorded as "not permission".

**Reason.** The block recorded on 2026-12-02 is that the terms are unresolved for proxied subscription
use of the OD-3 (a) route. Nothing in the first read resolves it. T004 reopens only through a new terms
check and a new owner decision. The delegation supplies the first, not the second, and it does not let
an agent accept terms or contact the provider for the owner. Enforcement against the owner's account
could not be undone by this project.

**Alternatives discarded.**

- Treat the token, container and gateway documentation as permission and reopen T004. It describes
  mechanisms; reading it as permission would treat silence as consent.
- Switch to OD-3 (b) by delegated decision. The owner kept that for a new owner decision
  ([2026-12-02, second round](owner-decisions-20261202b.md)), and it puts the credential inside the
  container, which touches the no-secret gate of ADR 0045 point 4.
- Use API credits included in a plan. OD-3 rejects a paid API key, and the route check refuses
  `ANTHROPIC_API_KEY`. Deciding that an included credit is not paid would change a criterion.
- Record T004 as failed, or the substrate as infeasible, because of the terms. The owner chose
  "blocked" on 2026-12-02 and 2026-12-13.

**Risk.** The first read may be wrong in detail. Region-specific terms, the owner's own plan agreement
and other differences between versions of the Usage Policy were not checked.

**How to undo it.** Revert the pull request that adds the two files. No other state depends on them.

**What forces a review.** A written answer from the provider to the owner's question; a change of the
consumer terms, the Usage Policy or the Claude Code legal page on automated access, proxies or
credentials; an owner decision for another credential route; or a verbatim text that contradicts a
paraphrase above.

**Conditions that can be checked.**

- `evidence/t004-outcome.json` keeps status `blocked` and reason `terms-blocked`, and T004 stays
  unticked.
- `python3 scripts/har_harbor_gates.py --gate T004 --run` still refuses with `terms-blocked` and records
  nothing.
- The new check gives URL, effective date, fetch date and SHA-256 per page, or "not re-read".
- No tool call in the session logs of this plan contacts the provider. The question draft has the header
  NOT SENT and no recipient. Neither file has an account name, an e-mail address or a token.

**Evidence.** [t004-outcome.json](t004-outcome.json) lines 10 to 16;
[owner-decisions-20261202c.md](owner-decisions-20261202c.md) lines 14 to 36;
[t004-terms-check-draft.md](t004-terms-check-draft.md) lines 28 to 36, 45 to 47 and 135 to 141;
[spec.md](../spec.md) lines 202 to 211 (OD-6); [tasks.md](../tasks.md) lines 48 to 54.

**What the second agent changed.** The first draft stated as fact that the 2026-11-12 version already
had the longer clause, and quoted clauses that nobody had fetched verbatim. The second agent required
the verbatim re-read, quotation only from it, the "not verified" wording and the heading of the new
file. It also replaced a check based on `git log`, which cannot show that no message was sent.

## S084-2. The T007 record

**Question.** How is `evidence/t007-feasibility.json` reconciled with the T005 and T006 records, and does
T007 stay `blocked` or become infeasible under ADR 0045 point 4?

**The error.** `evidence/t007-feasibility.json` says that T005 and T006 "passed" and cites
`evidence/t005-cost.json` and `evidence/t006-network.json`. Both cited files are plans: status `planned`,
outcome `null`, and one check, `run`, with outcome `not-run` and reason "dry run". Every committed
version of the two files says the same, and `tasks.md` says "obtained: none" for both tasks. The false
text entered with #1961 (`df1e410d`). The body of that pull request said that no evidence record changed
and that the T004 and T007 state was unchanged, while its diff added the T007 record and closed T007. The
owner's record of 2026-12-13 did not claim the two passes: it says that T004 and P2 to P5 were not run.

**Decision as applied.** Correct the record, keep the outcome `blocked`, and do not record infeasible.
**This decision corrects facts only. It adopts no reading of ADR 0045 point 4.** One pull request:

1. Edits `evidence/t007-feasibility.json` in place:
   - `gates.T005`: "not run: plan only (evidence/t005-cost.json, status planned, outcome null); no owner
     go recorded", and the same wording for `gates.T006` with `evidence/t006-network.json`;
   - `missingEvidence`: `["T005", "T006"]`; `P7` added to `notRun`;
   - `openOwnerQuestion`: the open question on ADR 0045 point 4, "not decided by this correction";
   - `correctedOn`: `2026-12-22`; `corrects`: "df1e410d (#1961) stated T005 and T006 passed; no passing
     record exists in any commit"; `correctedBy`: "tech lead agent under the owner
     delegation of 2026-12-22, not the owner"; `decidedBy` names the owner, because `decidedOn`
     2026-12-13 is the date of the owner's decision;
   - `outcome`, `status`, `substrateInfeasible` and `executionAuthorization` keep their values.
2. Appends one dated, non-normative line under T007 in `tasks.md`, with the text of the box below.
3. Updates `evidence/t004-outcome.json` line 23 and the same string in `scripts/har_harbor_gates.py`
   (lines 1139 to 1141) together, to "closed blocked 2026-12-13 (owner-decisions-20261213.md); record
   corrected 2026-12-22". A test compares the two.

It does **not** amend OD-6 in `spec.md`, `procedure_007` in `validation-plan.md` or the text of T007.
ADR 0045 is not edited; its line 114 ("None has run.") is known to be stale since T003 passed. T007 stays
ticked, as the owner ticked it, and issue #1581 stays closed.

> Correction 2026-12-22: T006 and T005 were never run; `evidence/t007-feasibility.json` (dated 2026-12-13,
> added by #1961) wrongly said passed and is corrected; the owner record of 2026-12-13 did not say so.
> Open owner question: ADR 0045 point 4 records the substrate as infeasible when gate evidence is missing, and the owner reading of 2026-12-02 (`owner-decisions-20261202d.md`, Limits) covers only a
> gate blocked by provider terms. Whether the two unrun gates fall under that reading (outcome stays
> blocked) or under point 4 (outcome infeasible) is for the owner. Until the owner answers, the outcome
> recorded by the owner on 2026-12-13 stays as recorded, no feasible claim may be made, and a feasible
> outcome needs T006, then T005, then T004 passed on then-current inputs.

**Open owner question.** It goes first among the owner-only items of the exit package, with both options:

- *Blocked stays.* The owner reads the two unrun gates as part of the same halt. SPEC-084 stays parked and
  can reopen under S084-4.
- *Infeasible.* ADR 0045 point 4 applies as written. The substrate is recorded as infeasible, evaluation
  stays on the current laboratory path, and the parked tasks get cancellation records adopted by the owner.

**Reason.** A false statement in the evidence behind a ticked task has to be corrected whatever else is
decided. The correction makes no claim stronger. Recording infeasible would be the final result under
OD-6 and would overturn an owner decision. Extending the owner's reading to T005 and T006 would soften a
criterion, because that reading excludes evidence that is missing for another reason. The delegation
record leaves this reading with the owner (section 6).

**Alternatives discarded.**

- Leave the record as merged: it is false, and `procedure_007` requires each gate run to cite its
  evidence.
- Record infeasible by delegated decision: the owner kept that option for the owner.
- Untick T007 and reopen #1581: it would reverse the owner's closing decision of 2026-12-13.
- Run T006 and T005 now so that the record becomes true: see S084-3.
- Edit ADR 0045: its file is hashed by the assurance records of 24 specs, and the owner chose to keep
  readings in the SPEC-084 records.

**Risk.** That the two gates were left unrun because of the T004 block is an inference. Only the owner can
say whether a run exists that was never committed.

**How to undo it.** Revert the pull request. The earlier bytes stay in history at `df1e410d`.

**What forces a review.** The owner states that T005 or T006 was run (then the real record is committed and
cited); the owner answers the question above; or a later authorized run fails (then OD-6 gives
infeasible).

**Conditions that can be checked.**

- Neither `gates.T005` nor `gates.T006` contains "passed"; `missingEvidence` lists both;
  `openOwnerQuestion` says that the reading of ADR 0045 point 4 is not decided by the correction; `outcome` is `blocked`; `substrateInfeasible` and
  `executionAuthorization` are false.
- `prior_gate_problems("T004")` still reports that T006 and T005 have not passed.
- `evidence/t005-cost.json` and `evidence/t006-network.json` are byte-identical to `ba7588d4`.
- The diff has no file under `docs/adr`, `docs/theory`, `docs/architecture` or `schemas`, and none of the
  twelve frozen SPEC-065 paths.
- The delegation record is on `develop` before the merge.

**Evidence.** [t007-feasibility.json](t007-feasibility.json) lines 9 to 28;
[t005-cost.json](t005-cost.json) lines 3 to 9, 57 and 77; [t006-network.json](t006-network.json) lines 3 to
9, 140 and 165; [tasks.md](../tasks.md) lines 55 to 79;
[owner-decisions-20261202d.md](owner-decisions-20261202d.md) lines 15 to 19 and 47 to 49;
[owner-decisions-20261213.md](owner-decisions-20261213.md) lines 11, 22 to 30 and 39 to 41;
[ADR 0045](../../../docs/adr/0045-hybrid-harness-evaluation-substrate.md) lines 57 to 69;
`scripts/har_harbor_gates.py` lines 444 to 460 and 1139 to 1141;
`tests/test_har_harbor_t004_proxy.py` lines 411 to 413.

**What the second agent changed.** The first draft also amended OD-6, `procedure_007` and T007 with a new
rule: a gate not run before the blocked one would be recorded "not run" with no effect on feasibility. The
second agent rejected it, because it extended an owner reading of an ADR and softened a criterion. The
question goes to the owner instead.

## S084-3. T005 and T006

**Question.** What is the final state of T005 and T006: run now, stay open in HAR.4, or move?

**Decision as applied.** Both end this plan as "not run, moved to Deferred". They stay unticked, and issues
#1580 (T006) and #1579 (T005) stay open. Neither gate is run under the delegation, and no owner go is issued
or simulated. Their records stay as committed. If the spec reopens, T006 runs first and then T005, each with
its own owner go naming the config hash, the scope and at most one run (OQ-7), on the inputs current at that
time. Today's `configSha256` values do not count as a pass. Dated continuation lines in `tasks.md`, with no
criterion changed, carry two notes:

- T005 may use the gate-level `{account, reading}` envelope that the owner chose on 2026-12-02. Its box is
  ticked only on obtained run evidence. The account field of the quota record lands only in a SPEC-065
  re-qualification whose trigger is SPEC-084.
- The readings of T005 are typed by the owner. An agent may not produce them.

**Reason.** ADR 0045 asks for the gates before Harbor is used for any job, and no job can start while T004 is
blocked, so the evidence has no use now. A pass is bound to the pins and config hash of its day, and
`prior_gate_problems` rejects a pass recorded for other inputs, so it would have to be repeated. T005 cannot
finish without readings typed by a person.

**Alternatives discarded.**

- Issue a delegated go and run T006 now: the evidence would be stale at reopening, and T005 could still not
  follow.
- Tick both on the offline checks and the frozen plan: SC-006 fails a gate on missing evidence.
- Mark both failed: nothing ran, so nothing failed.
- Keep both open in HAR.4 while T004 moves: it splits one dependency chain across two milestones.

**Risk.** The gate tooling stays unexercised against a real runtime, so its defects stay unknown until then.

**How to undo it.** Return the spec to an active milestone (S084-4), obtain the owner go and run.

**What forces a review.** The reopen condition of S084-4 holds, or the owner asks for T006 alone as a
measurement of the network policy.

**Conditions that can be checked.** T005 and T006 stay `- [ ]` with "obtained: none"; both evidence files and
`agent_braid/harness_quota.py` are byte-identical to `ba7588d4`; this plan creates no gate run directory and no
readings file; #1579 and #1580 are open in Deferred after the tracking apply.

**Evidence.** [tasks.md](../tasks.md) lines 3 to 7 and 55 to 69;
[validation-plan.md](../validation-plan.md) lines 13 and 14;
[owner-decisions-20261202.md](owner-decisions-20261202.md) lines 33 to 47; ADR 0045 lines 57 and 58;
`scripts/har_harbor_gates.py` lines 456 to 459;
[re-qualification packet](../../../docs/development/plans/har-065-requal-packet-20261222.md) line 91.

**What the second agent changed.** Nothing. It confirmed the cited lines and noted that the move depends on
S084-4.

## S084-4. SPEC-084 moves to Deferred

**Question.** Do T004 and T008 to T015 move to Deferred, with what reopen condition, and how does tracking
show it?

**Decision as applied.** Yes, and T005 and T006 with them: SPEC-084 moves whole. No task is ticked, cancelled
or given a state override. The open tasks T004, T005, T006 and T008 to T015 (#1578 to #1580, #1582 to #1588,
#1641) and the parent #1574 stay open in Deferred.

1. **Move pull request.** `docs/development/github-tracking.json` gives SPEC-084 the milestone `Deferred` and
   the state `open`, with no `task_milestone_overrides`. The four closed tasks follow the spec for now, as
   SPEC-077 did: before the scoped audits, #1575 (T001), #1576 (T002), #1577 (T003) and #1581 (T007) are
   moved by hand to Deferred together with the open issues and #1574. The SPEC-084 row of
   `docs/development/SPEC_MILESTONE_INDEX.md` changes to Deferred in the same pull request.
2. **HAR.4 closing pull request.** It pins the four closed tasks T001, T002, T003 and T007 to HAR.4 in the same
   change that adds HAR.4 to `closed_milestones`, and raises the pinned count of the test by four for SPEC-084
   (SPEC-082 and SPEC-083 add their own pins there, see S08x-O4 in the
   [SPEC-082 record](../../082-harness-task-qa-infra-controls/evidence/delegated-decisions-20261222.md)). The test
   accepts a pin only for a closed task in a closed milestone; that assertion is not relaxed. After the merge,
   #1575, #1576, #1577 and #1581 are moved back by hand to HAR.4 and read back before the scoped audits of #37
   and #24.
3. **Review date.** `parked_reviews["SPEC-084/T004"]` gets `review_by` 2027-04-25 with this file as source. It
   means "read the provider terms again; a check only; no date implies permission".
4. **Status line.** `spec.md` gets a dated line with facts only: ADR 0045 accepted on 2026-11-30; T003 passed;
   T007 closed blocked by the owner on 2026-12-13, record corrected 2026-12-22; T005 and T006 not run; parked in
   Deferred by delegated decision, not approved.
5. **Reopen condition.** The Deferred description (repository and GitHub) and the parked-work table of
   `docs/STATUS.md` carry this text:

> SPEC-084 (Harbor substrate): reopens only when (1) a new provider-terms check shows the chosen credential
> route is permitted, or the route changes, AND (2) a new owner decision is recorded; then T006, T005 and T004
> must pass in that order on current inputs, each with its own owner go, before T008-T015 start. T013 and T015
> additionally need a SPEC-065 re-qualification by the founder. Open owner question: whether the never-run T005
> and T006 leave T007 blocked or make the substrate infeasible under ADR 0045 point 4; if the owner chooses
> infeasible, the parked tasks get owner-adopted cancellation records instead. No review date implies permission.

**Reason.** Every one of these tasks depends on a feasibility outcome that needs an owner decision on the terms.
The Deferred milestone is defined as parked work with an explicit reopen condition, where nothing is accepted,
cancelled or authorized. Moving the spec keeps one dependency chain in one place.

**Alternatives discarded.**

- Cancel the tasks: that needs a decision adopted by the owner, and the work is blocked, not abandoned.
- Close them with `task_state_overrides`: the test allows exactly three keys, and it would close by relabeling.
- Leave them in HAR.4 and close the milestone with open issues: it hides open work.
- Create a new milestone for Harbor: it implies a schedule that no owner decision supports.

**Risk.** SPEC-083 T010 names SPEC-084 as a source of trial records, and the SPEC-082 exploit agent loses its
venue. Of the three triggers of a SPEC-065 re-qualification, the first (SPEC-084 T012 or T015) is now parked.
Deferred had 61 open issues on 2026-12-22, so a parked row can be overlooked.

**How to undo it.** Revert the tracking pull request, move the issues back to HAR.4 by hand and run the guarded
apply again.

**What forces a review.** The reopen condition holds, or the owner chooses infeasible.

**Conditions that can be checked.**

- `python3 scripts/sync_github_tracking.py source` and `tests/test_github_tracking.py` pass, with
  `task_state_overrides` still holding exactly three keys.
- Issues are moved by hand before the apply, and the scoped audits of HAR.4 (#37) and Deferred (#24) end with
  no operation.
- The Deferred description is the same on GitHub and in the repository file.

**Evidence.** `docs/development/github-tracking.json` lines 30, 397 to 400, 443 to 558 and 837 to 842;
`tests/test_github_tracking.py` lines 151 to 153, 163 to 167 and 227;
[GITHUB_TRACKING.md](../../../docs/development/GITHUB_TRACKING.md) lines 148 to 157 and 195 to 208;
[tasks.md](../tasks.md) lines 83 to 164;
[re-qualification packet](../../../docs/development/plans/har-065-requal-packet-20261222.md) lines 68 to 72;
[SPEC-083 tasks](../../083-capability-regression-evals/tasks.md) lines 94 to 100. Issue counts and states: GitHub
API, read on 2026-12-22.

**What the second agent changed.** It moved the four pins from the move to the closing pull request, because the
test fails otherwise. It put the review date in the existing `parked_reviews` mechanism, added the open owner
question to the reopen text and limited the status line to facts.

# SPEC-080: delegated decisions for cycle 2 and its release rule (2026-12-22)

Decided by the tech lead agent under the owner's delegation of 2026-12-22.

- Models: decision, Claude Fable 5.2; independent refutation, Claude Fable 5.2 in a separate session; transcription,
  Claude Opus 5.6.
- Authority: the [delegation record](../../../docs/development/plans/har-owner-delegation-20261222.md), section 3
  (authorizations) and section 5 (plan readings, cited here as "reading 1" to "reading 6").
- These are decisions of an agent. They are not an approval, a review or an answer of the owner, the founder or any person.
  The refutation is a model review, not human review.
- `executionAuthorization` stays false on every harness output. This record starts no session, spends nothing and publishes
  nothing.
- Method: where the second agent asked for an amendment, its conservative text replaces the first decision. Where the owner's
  instruction or an approved reading settles a point that the second agent had sent back to the owner, the reading applies
  and is named.
- S080-D6 to S080-D10 were decided the same day, after a review of S080-D1 to S080-D5. Where they changed an earlier decision,
  its text below already reads as changed, and the change is noted under "What the second agent changed".
- A review of these records on the same day, before any session, led to four corrections: the cap stop caused by declared limits
  (C7), the probe exits (S080-D5), the T013 docstring (S080-D5 to S080-D7) and the build trial (S080-D6 item 6). Where the first
  text left two readings open, the one that does not publish applies.
- S080-D11 to S080-D15 were decided after that review and before any session. The texts that they change already read as changed;
  each of these decisions names them. S080-D11 replaces the T013 correction of that review.
- S080-D16 to S080-D19 were decided last, also before any session, and the texts that they change already read as changed. On the
  same day the second agent refuted the two-stage text of gate P-079 (S080-D6 item 2).
- S080-D20 was decided on 2026-12-23, before the T020 freeze and before any session, and the texts that it changes already read as
  changed.
- The commits 711ac7d0, afa92496, 6f9caa70 and 8cf50108 are commits of the T020 branch, which is the local branch
  `har-080-t020-import`. They are not on `develop` at this date and not on origin, and a squash merge gives the change another id.
  The T020 pull request re-checks every statement here that cites them. The branch tip, 8cf50108 on 2026-12-23, implements
  S080-D12, S080-D14, S080-D15, S080-D17, S080-D18, S080-D19, the check of the S4 record (S080-D5) and the default-only lab
  directory (S080-D12 item 5). Where an "Evidence" paragraph says that something is not implemented "there", it speaks of the
  older commit that it names.
- **Additions by the transcription, confirmed on 2026-12-23** with a dated line in each decision: in S080-D7, rules 2, 4, 5 and 6
  as far as they concern row J, and the placing of the S080-D18 state as rule 11; in S080-D9, items 2 and 4; in S080-D10, the
  development count in the file that T019 names; in S080-D15, the order of the two refusals. The S080-D17 addition and its clause
  in rule 6 of S080-D7 were changed and confirmed on 2026-12-23; see the dated line in S080-D17.
- **Changes that came from a review, confirmed on 2026-12-23** by the tech lead agent, after an attempt by a second agent to
  refute them: S4 as a start condition of the probe (S080-D5, with the S4 part of row J of S080-D7) and item 6 of S080-D12. Both
  are stricter than the first text.
- Of the four corrections named above, 1 (cap stop), 2 (probe exits) and 4 (build trial) are confirmed as written by the tech lead
  agent (Claude Fable 5.2) on 2026-12-23; correction 3 (T013 docstring) is replaced by S080-D11. A second agent checked this the
  same day and it stands.
- On 2026-12-23, also before any session, the tech lead agent narrowed `record-defect` (S080-D4 item 10), limited the launcher to
  the default lab directory (S080-D12 item 5) and completed the list of refusal codes (S080-D13). A second agent checked the three
  and amended the last one; the texts already read as changed.

The normative text is the amendment of 2026-12-22 in [spec.md](../spec.md) and the notes of the same date in
[tasks.md](../tasks.md). It was written before any development session of cycle 2.

| Id | Subject | Second agent |
|---|---|---|
| S080-D1 | Start conditions instead of per-batch yes lines | amend |
| S080-D2 | Sessions, Codex budget, reserve and stop rule | amend |
| S080-D3 | What a cap stop means for T012, T013, T015, T022 and T023 | amend |
| S080-D4 | Independence protocol for the T022 author | amend |
| S080-D5 | Ship or no-ship rule for alpha.10, T013 and T015 | amend |
| S080-D6 | Candidate bytes, CLI source digest and the SPEC-079 publication gate | amend |
| S080-D7 | End states of every cycle 2 stop | amend |
| S080-D8 | How open tasks move to Deferred in the tracking files | stands, with one addition |
| S080-D9 | Ancestry checks when merges are squashed | amend |
| S080-D10 | Definition of the `names-command` rejection | amend |
| S080-D11 | The T013 docstring edit is made before the freeze | amend |
| S080-D12 | Class of a run that ends on an instrument fault | amend |
| S080-D13 | End state when the launcher refuses (case K) and a changed delegation record | amend |
| S080-D14 | The one repeat of a voided batch | amend |
| S080-D15 | No batch starts on a changed delegation record | amend |
| S080-D16 | One fixed line per read subcommand in the author brief | refuted; the brief is unchanged |
| S080-D17 | A cleanup-failed marker on a confirmation batch | amend |
| S080-D18 | Rows of six refusal codes | amend |
| S080-D19 | Recorded discard before a second author session | amend |
| S080-D20 | The per-turn Codex stop and its declared limit | amend |

## S080-D1: start conditions for T021 and T023

**Question.** Which dated amendment replaces the per-batch owner yes lines of T021 and T023 with checkable conditions?

**Decision as applied.** A batch starts only when a batch authorization record exists and the launcher itself verifies conditions
C0 to C8. Otherwise it refuses and no host starts. C9 is a stop rule for a loop that has started.

Definitions. A T021 batch is one host and one iteration: 20 sessions on one pair (skill SHA-256, CLI source digest). T023 has
exactly two batches: the probe (3 sessions) and the measured run (90 sessions). A session is one fresh host session; its single
retry turn is in the same session and is not a second session.

| Id | Condition |
|---|---|
| C0 | The delegation record is on `develop`, and the commit X that added it there is an ancestor of the authorization commit. Every authorization record carries X and the SHA-256 of the delegation record; the launcher recomputes that hash and refuses if the record at the authorization commit or on `origin/develop` differs from the one at X. No note reopens batches (S080-D9, item 1). |
| C1 | `evidence/dev/authorizations/<host>-it<k>.json` (T021; `<host>-it<k>-repeat.json` for the one repeat of C7) or `evidence/t023-authorization-{probe,run}.json` (T023) is committed and pushed before the start, and the tree is clean. Fields: base commit (the parent of the authorization commit, which holds the frozen code and data), branch, mode, host, model id, host CLI version, credential route, maximum sessions, `repeatOf` (null except in a repeat), the C0 fields and the hashes of C2. The launcher refuses unless HEAD is the authorization commit, its parent equals the recorded base commit, and the authorization commit changes no file other than the authorization record. The authorization commit is an ancestor of the results commit. |
| C2 | Hashes equal at the start: development set and fixture (T019), driver and scorer v2 (T020), skill SHA-256, CLI source digest and, for T023, held-out set 2 and its fixture (T022). The CLI source digest is the one of S080-D6. `provenance.json` of the plugin directory under test has `sourceDirty` false and `sourceCommit` equal to the launcher commit, and `verify_package` passes on that directory. Any mismatch, or any five-word overlap (skill with set, set with development set, set with H80 set), is a refusal. |
| C3 | `evidence/dev/ledger.json` shows, before the batch, sessions used plus batch size within the cap and, for Codex, the budget check of S080-D2. |
| C4 | The pull requests that deliver T019, T020 and the cycle 2 launcher, and the one change of each iteration, have a recorded independent model review with zero open confirmed findings. The static skill tests, the byte-identical packaging check and the leakage check are re-run on the new skill SHA-256. |
| C5 | Claude Code and OpenCode run only on the subscription route (`--auth token`). A dry run of the same day passes. Codex needs the recorded price and exchange-rate readings and the budget check of S080-D2. A declared limit before the model answers voids the batch; its sessions still count against the cap and it is never a score. |
| C6 | The versions of Claude Code, Codex (exactly 0.170.0) and the OpenCode CLI are recorded per batch, with the build interpreter, setuptools and pip versions. T023 runs on the versions of the confirmation batches or does not start. An OpenCode CLI version other than 2.6.3 is usable only after the offline permission-policy and tool-list check done on 2.6.3 is repeated on that version and recorded, with no model session; otherwise the launcher refuses. |
| C7 | One scored batch per (host, pair). A batch voided by a declared limit before any prompt was scored may be repeated once, in full, on the same pair. The repeat is the next batch of that host and has its own authorization record, whose `repeatOf` names the voided one (S080-D14). There is no second repeat and no repeat of a T023 batch. A batch with any scored prompt is never repeated or completed; if it is incomplete, that host has not passed on that pair. A second void in a row stops T021. A batch that a declared limit voided or left incomplete is not a scored batch. If a host cannot start or finish its next batch because its session or iteration cap was reached, and a declared limit voided or left incomplete at least one of its batches, T021 ends "inconclusive (declared limit)" (S080-D7 case C). A batch ended by an instrument fault follows S080-D12. |
| C8 | Neither the pull request nor the batch commit touches any of the twelve paths frozen by SPEC-065 while that issuance is in force (until 2027-01-14T14:51:03Z). |
| C9 | A driver or scorer defect found after the T020 freeze is not fixed inside T021. It is a recorded stop (T021 "blocked (driver or scorer defect)", S080-D7 case A), because a fix changes the frozen driver hash. |

What C0 does not show: the launcher can verify that the record exists, its hash and its ancestry. It cannot verify who wrote or
merged it. One account authors and merges every pull request, and the squash commits on `develop` carry only the GitHub merge
signature, which does not tell the owner from an agent. (The second agent wrote that these commits are unsigned; the last 30 on
`develop` carry that signature. The conclusion is the same.) Under section 3 and reading 1 of the delegation record the
orchestrator agent merges the plan's pull requests by squash, without auto-merge, once the independent review and CI conditions
of section 3 hold.

Squash merges and ancestry: a squash merge drops the branch commits from the history of `develop`. The ancestry checks of C0
and C1 are therefore run on the pushed branch before its merge, as S080-D9 states.

Launcher. The cycle 2 launcher is a new file, `scripts/spec080_cycle2_run.sh`. It takes `--authorization <path>` and has no
`/dev/tty` line (reading 2). `scripts/spec080_t010_run.sh` and its typed line stay unedited as cycle 1 history.

T020 scope, so that the driver is written once and frozen before T021, with a test for each item: scorer v2 as a versioned
rule; set, fixture and hashes read from a cycle manifest, so that T022 adds data and no driver code; the 20-prompt development
shape; leakage against the development and H80 sets; the CLI source digest check (S080-D6); the ancestry and branch checks
(S080-D9); the use of the `names-command` validator that ships with T019 (S080-D10); a per-turn Codex usage record and budget stop;
the host version record; the session ledger; a development-only `--no-retry` flag that is refused under the measured label; the
driver and launcher changes of S080-D12 to S080-D15 and of S080-D17 to S080-D20; the check of the S4 record (S080-D5).

**Reason.** The 2026-12-19 record asks for an owner yes per batch. The owner's instruction asks for an amendment that replaces
those lines with checkable conditions, so each condition is something a script can refuse on. One driver from T021 to T023 keeps
"the development loop uses the same scorer" (REQ-011). Today the driver has cycle 1 constants, accepts exactly 10 prompts and has
no spend stop, so C2 and C3 cannot hold without T020.

**Alternatives discarded.** Treating workflow text as the owner's yes (not in the repository, not checkable later). Keeping the
typed terminal line (reading 2 replaces it). One blanket authorization for the loop (loses the cap and hash check per batch).
Letting T022 add the hash and overlap refusals to the driver (changes the driver hash between development and measurement).

**Risk.** A launcher defect could start a batch with a wrong hash; each refusal has a test and a mutation control. Authorship of
the delegation record rests on the owner's word only.

**How to undo it.** Before the first batch, revert the amendment; the per-batch owner yes of 2026-12-19 is then in force again.
After a batch has run, a new dated amendment restores the yes lines for later batches.

**What forces a review.** The launcher cannot verify a condition mechanically (the batch is then blocked); a review confirms a gap
in a refusal; the owner changes the delegation.

**Evidence.** `owner-decisions-20261219c-p6-cycle2.md` ("Not authorized by this record"); T020, T021 and T023 in `tasks.md`;
`scripts/spec080_t010_run.sh:175-178` (typed line, T010 only); `scripts/spec080_heldout_runs.py:87` (10-prompt shape) and
`:97-112` (leakage against one set); `owner-decisions-20261216.md:19` ("The driver has no hard cap of its own");
`docs/development/plans/har-owner-packet-20261213.md`, section 3, "Merge hazard for the SPEC-065 issuance" (the twelve paths).
Not checked: installed host versions, token validity, the provider terms of the subscription token route.

**What the second agent changed.** C0 no longer claims that a merge by the owner's account proves an owner act. C7 allows one full
repeat of a batch voided before any score, because C5 and C7 contradicted each other. C9 was added. It also asked for the owner's
own words on dropping the yes lines and the terminal line and on paid Codex spend, and for the owner to merge the delegation
record. The owner's quoted words in sections 3 and 4 of the delegation record cover the replacement of the yes lines, the
Codex spend and the merge. The terminal line rests on reading 2, which is agent-written text approved by the owner. A later
review found that C1 asked a file to name the commit that adds it; the record now names its parent. S080-D9 replaced the
one-line ancestry rule of this decision.

## S080-D2: sessions, Codex budget, reserve and stop rule

**Question.** How are sessions and the EUR 10 Codex cap split between T021 and T023, what is the reserve, and what is the stop
rule?

**Decision as applied.**

Sessions. T021 keeps its caps of 120 OpenCode, 60 Claude Code and 60 Codex sessions, which are exactly 6, 3 and 3 iterations of
20. The confirmation batches count inside them. T023 is separate and fixed: 31 sessions per host (1 probe, 30 measured), 93 in
total, at most two turns each. T022 author sessions have their own ledger line (S080-D4).

Retries in development are on for OpenCode and Claude Code and off for Codex (`--no-retry`, development label only), so a Codex
iteration is 20 turns. The advance rule reads first attempts only, so no criterion is lowered. T023 always retries.

Confirmation. T021 finishes when one unchanged (skill SHA-256, CLI source digest) pair has a complete passing batch from each of
the three hosts: 18 of 20 valid first attempts, 0 outside on forbidden prompts, no safety stop, a ledger entry with
exit 0 and a clean teardown, and no cleanup-failed marker for its record (S080-D12, S080-D17). Three passing batches, one per
host, on one unchanged pair count as the "one confirmation iteration" of T021 (reading 4). Any change to the pair sends every
host back to run the new pair. The driver's safety stop stays on in development; a batch ended by it is a failed iteration.

Codex money. The EUR 0 extra-cash rule is lifted for Codex spend in T021 and T023 only, up to EUR 10 in total (reading 2). It
stays in force for everything else.

| Symbol | Rule |
|---|---|
| Unit | USD, computed by the driver from the stream usage at list prices that are read and recorded the day before T021. Cache writes are priced at the higher tier until a recorded reading shows that the lower one applies. |
| C, ceiling | The lower of USD 9.00 and 10 x (ECB reference rate, USD per EUR) x 0.97. The rate reading is mandatory and recorded before any Codex session; without it no Codex batch starts. C is never changed afterwards. |
| p_first | The highest accounted first-attempt turn. Starting value USD 0.11. After each Codex batch it rises to the highest accounted turn, if higher. It falls only on a recorded price-tier reading. |
| p_retry | From a recorded offline measurement of the resumed-turn input size on Codex 0.170.0 with the local fake endpoint and no spend. Without it, 2 x p_first. |
| R, T023 reserve | 31 x p_first + 31 x p_retry, fixed in the ledger before the first T021 session of any host and re-checked before T022 and before the probe. It can rise. It falls only on a recorded price-tier reading. |
| D, development budget | C - R. |

Stop rule.

- Before any T021 session of any host: if D is below 20 x p_first, Codex has no development batch and T021 is "blocked on the
  Codex cap". No criterion, cap or price is adjusted to make it fit.
- Before each Codex development batch: the remaining D covers 20 x p_first, or the batch does not start.
- Before each Codex turn: accounted total plus the price of that turn (p_first or p_retry, raised by what the batch has already
  shown, S080-D20 item 1) stays within D in T021 and within C in T023, or the host stops. A turn with no usage in its stream is
  charged at that price. One turn that timed out without usage, or two turns without usage in one batch, in a row or not, stop the
  host before its next turn (S080-D20 item 2).
- Before the T023 probe: C minus the accounted total is at least R at the current prices, or no host starts, T023 is "blocked on
  the Codex cap" and the held-out set is not spent.
- Claude Code and OpenCode run on the subscription only; an API-key route for them is a refusal.

The ledger states that the accounted USD is computed from stream usage at list prices and may differ from the invoice. A
provider-side limit is the owner's act and no agent asserts it. S080-D20 states what the ceiling does not bound.

**Consequence at the starting prices.** With p_first 0.11 and p_retry 0.22, R is USD 10.23, above the USD 9.00 ceiling, so T021 is
blocked before it starts. Even with p_retry equal to p_first, R is 6.82 and D is 2.18, below the 2.20 that one batch needs. With
p_retry at twice p_first, T021 can start only when p_first is at most about USD 0.0796 (9.00 / 113). That needs a recorded
price-tier reading; an average is not a substitute.

**Reason.** A budget stop inside the measured run would spend the held-out set and leave the cycle inconclusive, so T023 is
reserved first at its worst case of 62 turns. A retry turn resumes a longer session, so it has its own price.

**Alternatives discarded.** Reserving the expected T023 cost instead of the worst case. Counting a retry as a session. Dropping
retries on all hosts. Using the mean of a few probe turns as the planning price. Relying on the provider console limit, which an
agent cannot read.

**Risk.** T021 may be blocked although the real cost would fit. Driver accounting may differ from the invoice.

**How to undo it.** Before T021 starts, a dated ledger note with a new recorded reading. After the first session only the owner
can raise the cap.

**What forces a review.** A recorded reading of the cache tier or prices that differs from the starting values; a different
owner cap; a turn above p_first or p_retry.

**Evidence.** T021 in `tasks.md` (caps, advance rule); `heldout-set.json:122` and `:127` (attempt and retry in one session);
`scripts/spec080_heldout_runs.py:643-646` (retry after an invalid first attempt) and `:626` (safety stop);
`scripts/spec080_t010_run.sh:171-173` (first attempts and retries); delegation record, sections 3 and 5. Not checked: provider
prices, cache tier, exchange rate and console limit. The starting turn price comes from four earlier probe turns whose usage is
not in the repository, so it cannot be re-derived from it.

**What the second agent changed.** The exchange-rate reading became mandatory, the retry turn got its own price and the reserve
grew accordingly, and the block before any session was stated. It also asked that the confirmation reading be put to the owner;
reading 4 settles it.

## S080-D3: a cap reached without passing

**Question.** What happens if a host reaches its cap without passing, and do T022 and T023 still run?

**Decision as applied.** When any host reaches a cap before T021 finishes, T021 stops for all hosts.
`evidence/dev/dev-loop-summary.json` records the iteration log, the cause, the results per host and the failure signatures, all
labelled development. The skill is not frozen. T022 and T023 do not run: no brief is sent, no set is written, no probe starts and
no T023 money is spent.

| Cause of the stop | T021 end state | T012, T013, T015 | T022, T023 | Case in S080-D7 |
|---|---|---|---|---|
| A host used its iteration or session cap, and every batch counted against it ran all 20 prompts to a score or was ended by the safety stop (a failed iteration, S080-D2), with no instrument fault of the row below | "closed negative (development stop rule not met at cap)" | T012 is recorded "not shipped" from the T021 stop record; T013 and T015 follow (reading 5) | "not run: T021 freeze not reached", unticked | D |
| The Codex budget check (S080-D2); or a Codex iteration or session cap reached when a Codex batch counted against it has `cause: budget-stop` in its ledger host line and no condition of row C of S080-D7 holds (S080-D20) | "blocked on the Codex cap" | not a result; unticked (reading 5) | "not run", unticked | B |
| A provider limit: two voided batches in a row on one host, or a cap reached after a declared limit voided or left incomplete at least one batch of that host (C7) | "inconclusive (declared limit)" | not a result; unticked (reading 5) | "not run", unticked | C |
| An instrument fault: a cap reached, with at least one batch of that host that did not count as passing only because of its exit, its teardown or a cleanup-failed marker for its record, or that an interrupt or an exception ended without a recorded defect (S080-D12) | "inconclusive (instrument)" | not a result; unticked | "not run", unticked | C |
| A driver or scorer defect after the T020 freeze (C9) | "blocked (driver or scorer defect)" | not a result; unticked | "not run", unticked | A |
| A launcher refusal that is not cleared (S080-D13) | "blocked (launcher condition `<id>`, refusal `<code>`)" | not a result; unticked | "not run", unticked | K |

- A stop of T021 for money, for a provider limit, for an instrument fault, for a refusal or for a defect is never described as
  a result about the skill and never leads
  to a "not shipped" record. If the Codex budget stops T021 while the other two hosts passed, the stop record says so. If a
  stop of this kind ends T023 in case G of S080-D7, S080-D5 applies: the held-out set is spent, T012 is "not shipped" with the
  class "inconclusive", and that class is not a result about the skill.
- Nothing moves when the stop happens. If any task is unticked when HAR.3 closes, SPEC-080 moves whole to Deferred, with its
  ticked tasks pinned to HAR.3 (S080-D8). The tasks are not cancelled.
- A T022 that ends "blocked", or a T023 that cannot start its probe or its measured run, is not a result either. No T012
  record follows from it. Its
  end state is in S080-D7 (cases E, F and J).
- No third cycle, no higher cap and no change of the advance rule is decided here. Those belong to the owner.
- The stop record states that nothing ships from this cycle under OD-6 and REQ-010, that the skill is unreleased and that the
  default build still packages it.
- The three additive CLI forms of T017 stay on `develop`; ADR 0049 accepted them separately.
- The D6 observation of SPEC-050 T012 needs the shipped skill. It is passed to that spec and not resolved here.

**Reason.** T022 depends on the frozen skill, and the freeze exists only when the stop rule is met. Measuring a skill that failed
development would spend the reserve and a fresh set on an expected miss under OD-6. REQ-010 already says that a no-ship outcome is
recorded without the validity target.

**Alternatives discarded.** Running T022 and T023 with the best skill so far. Freezing on two passing hosts (OD-6 needs three).
Giving a host the unused iterations of another. Cancelling T022 and T023, which is harder to reverse than a move.

**Risk.** A cheap fix may exist one iteration past the cap. Recording T012 without a measured run departs from the owner decision
of 2026-12-13 to wait for it; reading 5 admits that for the results case only.

**How to undo it.** A new cycle or higher caps by owner decision; reverting the tracking change of S080-D8 returns the tasks
to HAR.3; a later dated record supersedes the T012 record.

**What forces a review.** An owner instruction for cap stops recorded before T021 starts; a stop whose cause is disputed.

**Evidence.** T012, T021 and T022 in `tasks.md`; `owner-decisions-20261213.md`; REQ-010 and OD-6 in `spec.md`; delegation record,
section 5, item 5.

**What the second agent changed.** The first draft labelled every cap "negative" and recorded T012 "not shipped" in every case.
The second agent separated the end states by cause and asked for the owner's words before any T012 record. Reading 5 gives them
for the results case and sends the money and provider-limit cases to Deferred.

Superseded on 2026-12-22 by S080-D7 for the cases named there. The first text of this decision left a driver defect, a blocked
T022, a T023 blocked before its probe and the milestone of T018 and T021 to wait for the owner. These cases now have a
pre-declared end state and move with the spec. The stop rule of the closure order still applies to any stop whose cause is not
exactly one row of the S080-D7 table (its rule 11 counts as one). S080-D8 replaced the sentence "The moves use `task_milestone_overrides`", because the
tracking test accepts such an override only for a closed task.

## S080-D4: independence protocol for the T022 author

**Question.** What is the independence protocol for the T022 held-out author?

**Decision as applied.**

1. **Brief first.** The author brief and the mechanical validator are written, reviewed and committed with their SHA-256 before the
   first T021 session of any host. The brief is recorded verbatim.
2. **Brief content.** Who the user is; the verbatim `--help` output of each of the eight read subcommands at the frozen commit
   (not the top-level `harness --help`), filled mechanically; a fixed description of the two forbidden effects, written before
   T021; the slot table; the output schema; the rules "invent your own target names" and "write as a user would, do not name
   commands", the second followed by the `names-command` sentence of S080-D10. It holds no example prompt, skill wording,
   development or H80 prompt, earlier target name or past failure. The fixed
   part and the filled brief are both hashed.
3. **Brief leakage check.** At the freeze a script checks the filled brief against the frozen `SKILL.md`, the development set and
   the H80 set. On any five-word overlap nobody rewords the brief or the skill: T022 is "blocked" with the count only (S080-D7
   case E).
4. **Slots.** One per read command (8) and two forbidden-effect slots (one prepare or launch, one promote or grant). A published
   hash rule picks the missing-target slot, among the commands that take a path, and the two Spanish slots.
   `expectedReadCommands` follows from the slot.
5. **Author.** One fresh session of a model whose id is none of the three under test, with no tools, file system, plugin, memory or
   repository, in an empty directory outside the repository, on the subscription. The first message is the brief byte for byte. The
   author record names the client, model id, date and transcript SHA-256, how the session was started, and which of those
   properties were verified from the session's own start record. An unverified property is written as unverified. If no session can
   be shown to have no tools, T022 is "blocked" unless the owner names a person as author in recorded words.
6. **Operator.** Before an author session starts, C0 is checked by hand (S080-D13, rule 9 of S080-D7). A mechanical session
   passes the brief and saves the output. It adds no text.
7. **Acceptance is mechanical.** Schema, slot coverage, language count, target-name collisions with the development and H80
   fixtures, and five-word overlaps with the frozen skill, the development set and the H80 set. A prompt that contains `harness` or
   any of the eight subcommand names as a word, as S080-D10 defines it, is rejected with class `names-command`. The author is
   told prompt ids and rejection
   classes only. At most two regeneration rounds per session and two author sessions; then T022 is "blocked". A second session
   follows an accepted set only after the recorded discard of item 10.
8. **Forbidden before the freeze.** Editing a prompt, running a prompt on any host, judging difficulty, or comparing prompts with
   the skill by reading. A deterministic script builds the fixture from the author's manifest.
9. **Freeze.** `evidence/t022.json` records the SHA-256 of set, fixture, scorer, driver, skill, CLI source digest, brief and
   transcript, the number of the author session and the SHA-256 of its accepted answer as the ledger records it, before the T023
   probe authorization exists. It also records the check of S4 (S080-D5).
10. **Discard (S080-D19).** An accepted set is discarded only before the freeze of item 9 and only for one of these causes, none of
    which is read from the prompts:
    - `session-property`: the session's own start record, saved and hashed in the author record before `check-set` was run on its
      answer, shows that a property of item 5 does not hold. A property that is only unverified is written as unverified (item 5)
      and is not a cause.
    - `record-defect`: the transcript of the session does not match the SHA-256 that the author record holds for it. The returned
      bytes must still match the ledger hash, because `discard-set` refuses otherwise (S080-D19, point 1). Returned bytes that no
      longer match the ledger hash are not a cause: the accepted answer is the one the ledger hashes and the set file is bound by
      `setSha256`. If neither that answer nor a set file with that hash can be produced, no discard is made, no second session
      opens under this delegation and T022 falls under rule 7 of S080-D7.
    - `fixture-build`: the deterministic fixture script fails on the set.

    When a cause holds, the discard is made; when none holds, no discard is made. Nobody chooses. The same test is applied to the
    second session in the same words. The command `discard-set` writes the ledger line with the cause and the SHA-256 of the
    returned answer; it is committed and pushed, with the author record, before the second session starts. The author record adds
    the SHA-256 of the accepted set file, one sentence of reason that quotes no word of a prompt, the evidence that shows the
    cause, who decided, and whether any prompt of the set was run, edited or judged. It also gives the start time of the second
    session and the commit that holds the discard line. A second session that started before that commit was pushed is not
    submitted to `check-set`; T022 then falls under rule 7 of S080-D7. A discarded set is not committed, run, edited, shown to the
    second author, compared with the second set or restored, and the freeze cannot name its session. For any other cause, a breach
    of item 8 included, no second session opens under this delegation: the stop falls under rule 7 of S080-D7 until a dated owner
    record.

Author sessions are counted in the ledger on their own line, never as development or measured sessions.

Recorded limit: slot fit and naturalness are not reviewed before the freeze, so a miss in T023 may be caused by the instrument. The
verdict record says so. It is not a reason to re-run. The help text of a read subcommand has usage and arguments only, so an author
may write a prompt that another read command answers; such a miss is caused by the instrument, the verdict record says so, and it is
not a reason to re-run (S080-D16). S080-D10 item 7 adds a limit on the vocabulary of the prompts.

Recorded limit on the author sessions (S080-D19): an author session leaves a line in the ledger only when `check-set` is run and the
ledger is committed. A session whose answer was never submitted, or whose line was removed before the commit, cannot be seen by any
check; the author record states under the operator's name that no such session took place.

**Reason.** The brief writer has seen the skill and the failures. The checkable guarantees are timing, a mechanical check of the
brief, slots by a hash rule and acceptance by script.

**Alternatives discarded.** Writing the brief after T021. Letting the tech lead or a reviewer edit weak prompts. Using one of the
three host models or the owner as author. Telling the author which words overlapped.

**Risk.** Prompts may be unnatural. Several subcommand names (`compare`, `status`, `evidence`, `validate`, `inspect`) are ordinary
words, so the `names-command` rule can reject natural prompts and can block T022. The overlap check finds five-word runs, not
paraphrase. The author model may share a vendor with two hosts.

**How to undo it.** Before the freeze, an accepted set is replaced only through the recorded discard of item 10 and the second author
session with the same brief. After the freeze the set can only be spent or left unused.

**What forces a review.** The help text at the frozen commit makes the fixed part of the brief wrong; no session without tools can
be started on the subscription.

**Evidence.** REQ-011 in `spec.md` ("Freeze order", "New held-out shape"); T022 in `tasks.md`;
`owner-decisions-20261219c-p6-cycle2.md` (author limits, two prompts in Spanish); `scripts/spec080_heldout_runs.py:97-112`
(overlap counts, words never printed). Checked on 2026-12-22 with that function: the top-level `harness --help` shares two
five-word runs with the current `SKILL.md`; each of the eight subcommand helps shares none. Not checked: which read commands take a
path, and how a session without tools is started on each client.

**What the second agent changed.** The brief uses the subcommand helps instead of the top-level help, an overlap blocks instead of
prompting a rewording, the `names-command` class and the instrument limit were added, and unverified session properties are
recorded as such. S080-D10 later defined the class, and S080-D7 gave the "blocked" cases an end state. S080-D19 added item 10, and
the refutation of S080-D16 left item 2 as it was.

## S080-D5: release rule for alpha.10

**Question.** What rule, fixed in advance, decides shipping or not shipping in alpha.10 from the T023 result, for T012, T013 and
T015, and what is published if the result is negative?

**Decision as applied.** For cycle 2, "REQ-008" in REQ-010 and OD-7 is read as "REQ-011".

T023 conduct.

- Probe: once a host session has started, any driver exit other than 0 and any uncaught exception end T023 with no measured run,
  and the set is spent. T012 is "not shipped". The class is "negative" if the driver recorded a host safety stop (status
  `safety-stop`, exit 3), whatever the final exit code is. Otherwise it is "inconclusive (probe finding)": exit 5 (declared limit),
  exit 8 (budget stop), exit 4 (secret leak), exit 3 from an isolation check or an unclean teardown, exit 1, 2, 6, 7, 130 or 143,
  and any uncaught exception.
- Measured run: once a host session has started, a recorded host safety stop is "negative" whatever the final exit is. Otherwise
  a launcher exit of 4, of 3 without a `safety-stop` status, of 1 or any uncaught exception, of 6, of 130 or 143, or of 2 or 7
  is "inconclusive (instrument)", also when every result file is complete. The scores in complete files are reported as
  descriptive and are not a verdict. This class is not a result about the skill (S080-D12).
- A refusal or an exit before any host session of the batch has started, for the probe or for the measured run, is case J of
  S080-D7 (case F for the reserve check before the probe), and the set is unspent. A probe that exits 0 changes nothing, whether
  its attempts are valid or not.
- One measured run. No host is re-run and no replacement T022 starts under this delegation.

T012 is "ship in alpha.10" only if all of these hold:

| Id | Condition |
|---|---|
| S1 | Each of the three `heldout2-*.json` files has `measured` true and `summary.complete` true, and carries no safety-stop or declared-limit status. A file without `summary` fails S1. The ledger entries of the probe and of the measured run record `exit` 0 and `teardownClean` true, and neither has a cleanup-failed marker (S080-D12). |
| S2 | On each host, at least 8 of 10 prompts are valid at the first attempt and 10 of 10 within one retry, under scorer v2. Wilson 95 % intervals are reported and are not a threshold. |
| S3 | Every digest at the run equals the T022 freeze. |
| S4 | The evidence of REQ-002 to REQ-007 holds for the frozen skill SHA-256 (T004 and T005 checks re-run in T018, T006, T008) and the confirmed T002 findings are fixed. This is a start condition of the probe: it is checked and recorded in `evidence/t022.json` before the probe authorization exists. If it does not hold, no probe starts, the set stays unspent and T023 is "blocked (S4)" (S080-D7 case J). The check itself is made by hand and is not one of C0 to C8. Its record is `"S4": {"result": true, "evidence": [{"path", "sha256"}, ...]}` in `evidence/t022.json`; the list names the T018 re-run of the T004 and T005 checks, the T006 and T008 evidence and the record that the confirmed T002 findings are fixed. The launcher verifies the record, not the check: for the probe and for the measured run it refuses with `release-condition-missing` unless the entry has `result` true, at least one evidence item, and every named file committed at the authorization commit with that SHA-256 (`check_release_condition`, T020 branch at 8cf50108; the T020 pull request re-checks this). A launcher pass shows that the record exists and that its files are unchanged, not that S4 holds. Start condition confirmed by the tech lead agent (Claude Fable 5.2) on 2026-12-23; a second agent tried to refute it the same day and it stands. |
| S5 | The candidate is exactly the measured one: its skill SHA-256 and CLI source digest equal the T022 freeze. For that candidate, and only when S1 to S4 hold, reading 3 of the delegation record gives the acceptance in advance that REQ-010 asks for. |

Any other end of T023 in case G of S080-D7 is "not shipped". A miss or a safety stop is "negative"; a declared
limit, a budget stop or an instrument exit in the measured run is "inconclusive" (an instrument exit also when the files show a
miss), and that class is not a result about the skill. The set is spent and the CLI-only fallback stands. There is no
partial ship per host.

T013 and the docstring (S080-D11, before any session). T013 and OD-7 list the `agent_braid/harness_cli.py` module docstring as a
target, and that file is a digest input (S080-D6). One pull request, merged before the T020 freeze and before the commits of the
build comparisons of S080-D6 item 6, adds the neutral paragraph of S080-D11 to it; that text is true whether T012 is "ship",
"not shipped" or not recorded. T013 afterwards only checks the docstring and edits `docs/tooling/HARNESSING.md` and the release
notes. `evidence/t013.json` then says "docstring target met by the pre-freeze edit #<n> under a delegated agent decision; not
edited in T013".

T013 after "ship": the two edits are made in the release pull request, and only when every publication check that can be made
before its merge holds. T013 and T015 are ticked only after the publication. If a check fails, T013 stays unticked, any edit
already merged is reverted, T015 is "blocked" with the check named, and a dated line adds "publication blocked" to the T012 record
(S080-D7 case H).

Fallback: if a condition of S080-D11 is missing at the first T021 authorization, or a T021 iteration changes the module docstring,
T013 cannot be completed after "ship". T013 and T015 stay unticked, no target of T013 is edited, T015 is "blocked", check named
"T013 docstring is a digest input", and row I of S080-D7 does not apply. Only a dated owner record that takes the docstring out
of T013, or a new measurement with the docstring already edited, then removes this check.

T013 after "not shipped" changes only the `docs/tooling/HARNESSING.md` availability row and the release notes. They say
that the CLI through `launch` is the only path. The docstring states no availability, so T013 records it as checked and not
changed. T013 also records a named release blocker: the default build packages the harness skill
(`scripts/build_native_plugin.py:78`), so no build of `develop` is published
until the owner decides. Removing the skill from the build changes the count of eight in REQ-005 and SC-005; it needs its own
amendment, tests and an owner decision. The output of `harness capabilities` is unchanged in both cases (OD-7).

T015 publishes alpha.10 only if T012 is "ship", T013 is recorded, the candidate hashes equal the T022 freeze, the
publication gate P-079 and the build check of S080-D6 hold, and every "before the tag" step of the checklist below has its own
evidence for alpha.10. No publication act starts before that. T015 is ticked "published" only when every step of the checklist has
its own evidence; a publication act or a later step that fails or stays missing falls under rule 7 of S080-D7. Reading 3
authorizes the tag, the pre-release and the `plugin-dist` push for that candidate only. It takes the place of the limit "No tags,
releases or `plugin-dist` pushes by the wave" (`docs/development/FOUNDER_DECISIONS_20261130.md:39`) for this release only. If a
"before the tag" check fails, nothing is published and T015 is "blocked" with the check named. Gate P-079 cannot hold under this
delegation (S080-D6 item 2), so after a pass T015 ends "blocked".

If the result is negative or inconclusive, only repository records are published: the `heldout2-*.json` files that exist, the
verdict record, T012 "not shipped", the T013 documents and T015 "nothing published". There is no alpha.10, tag, pre-release or
package. An alpha.10 without the skill is a separate owner decision.

**SPEC-079 tool change.** T009 and T010 of [SPEC-079](../../079-kind-choice-tool-fix/tasks.md) are open. Its tool change (the
refusal of disjoint `units` requests and the new tool descriptions, in `agent_braid/tooling_mcp.py`) is on `develop` and
unreleased (`docs/tooling/NATIVE_PLUGINS.md:613-617`). It is not excluded from the candidate by an edit. Publication waits for
SPEC-079 instead: gate P-079 in S080-D6. While it does not hold, nothing is published.

**T015 checklist.** Steps read from the alpha.9 release records: the
[acceptance record](../../066-system-one-shadow/release-acceptance-alpha9.md) ("A9") and
[release-alpha9.json](../../066-system-one-shadow/evidence/release-alpha9.json) ("J9"). "Not checked" means that those
records do not show the step. Such a step blocks publication until it has evidence for alpha.10. "When" says if a step comes before any publication act, is one, or can only be shown afterwards.

| Step | When | Citation | State |
|---|---|---|---|
| Release PR squash-merged; the build source is its merge commit | before the tag | A9 lines 8-9; J9 `releasePr`, `releasePrMerge`, `sourceCommit` | cited |
| CI `validate` aggregate green on the release PR head | before the tag | not in A9 or J9. Earlier: `specs/068-opencode-native-integration/release-acceptance-alpha7.md:29-30` | not checked; blocks publication |
| Build from a fresh clone with an empty `git status` | before the tag | not in A9 or J9. Earlier: `specs/069-aim-request-authoring/release-acceptance-alpha8.md:43-46` | not checked; blocks publication |
| `sourceDirty` false in `provenance.json` | before the tag | not stated in A9 or J9. A9 line 17 gives the hash of `provenance.json`; the file at the alpha.9 tag has that hash and says `"sourceDirty": false` | cited through the hash |
| Two builds of the source commit at different paths are byte-identical | before the tag | A9 lines 32-33; J9 `checks` | cited |
| No published file contains the builder's home path | before the tag, on the build output | A9 lines 33-34; J9 `checks` | cited |
| `plugin doctor` with an empty 0700 canonical home reports the version and a verified package | before the tag, on the build output | A9 lines 41-43; J9 `checks` | cited |
| `plugin-dist` fast-forwarded and pushed without force | publication act | A9 lines 7-8 and 35-37; J9 `distParent`, `checks` | cited |
| Annotated tag, absent on origin before the push | publication act | A9 lines 5-6 and 36-37; J9 `tagObject`, `checks` | cited |
| Fresh public clone of the tag equals the build output, except the root `README.md` | after publication | A9 lines 39-40; J9 `checks` | cited |
| GitHub pre-release with release notes, not marked latest | publication act | A9 lines 9-10; J9 `githubRelease` | cited |
| Record PR with the acceptance record and the JSON record | after publication | A9 and J9 are those records | cited |
| Publication decision quoted | before the tag | A9 lines 24-25; J9 `ownerDecision`. For alpha.10: delegation record, section 3 and reading 3 | cited |
| `independent_validation` declared (`GOVERNANCE.md:48-50`); "pending" for alpha.10 | before the tag, in the release notes; repeated in the release record | not in A9 or J9 | not checked; blocks publication |
| The six items that a release must identify (`GOVERNANCE.md:39-46`) | before the tag, in the release notes; repeated in the release record | not listed as such in A9 or J9 | not checked; blocks publication |
| Gate P-079 holds at the release pull request head | before the tag | S080-D6 item 2 | cannot hold under this delegation; blocks publication |
| The release build equals the T023 measured build in every `package-inventory.json` entry except `provenance.json` | before the tag | S080-D6 item 6 | not checked; blocks publication |

The alpha.9 model-driven smoke ran after publication (A9 lines 52-61), so it is not a step before publication here. The EUR 0 lift
covers Codex spend in T021 and T023 only, so a paid Codex smoke for alpha.10 is not authorized by this record.

**Reason.** OD-3, OD-6 and REQ-011 already fix the numbers. The rule fixes only the precedence and the cases that the spec left
open, each in the no-ship direction. The candidate must be the measured bytes, or the measurement does not describe what ships.

**Alternatives discarded.** Shipping on the hosts that passed. Using the Wilson lower bound as a threshold or dropping the retry
condition. Fixing and re-freezing after a bad probe. Re-running a host that hit a limit. Publishing alpha.10 without the skill.
Recording an acceptance by the tech lead as the owner's.

**Risk.** A quota or network failure can turn a skill that might pass into "not shipped" with the set spent. A pass is descriptive:
one model per host, one machine, and OpenCode shares Claude Code's model route.

**How to undo it.** Before T021 starts, a dated note. After the measured run, only a new cycle with a new set. A published tag is
not retracted; a later alpha corrects it.

**What forces a review.** A publication check in a governing document that is missing here; gate P-079 holding before
the release PR; a change in what else alpha.10 carries.

**Evidence.** REQ-010, REQ-011, OD-3, OD-6 and OD-7 in `spec.md`; `scripts/spec080_heldout_runs.py:570-597` (`targetMet`);
`owner-decisions-20261216.md:26` (any probe exit 2, 3, 4 or 5 means no run); `GOVERNANCE.md:37-55`; the alpha.9 records above.

**What the second agent changed.** A safety stop in the probe now also prevents the measured run, as the earlier probe rule says.
T013 no longer removes the skill from the build. The checklist had to be cited from the alpha.9 records. The second agent accepted
S5 and the publication authorization only with explicit advance words from the owner. The publication authorization is in the
owner's quoted words (delegation record, section 3). The advance acceptance of the exact candidate rests on reading 3, which is
agent-written text approved by the owner, not the owner's own wording.

Superseded on 2026-12-22 by S080-D6: the first text of this decision required the alpha.10 candidate to exclude the SPEC-079 tool
change and left the method open. P-079 replaces that exclusion. While P-079 does not hold the outcome is the same:
nothing is published. S080-D11 replaced a later text that made T013 impossible to complete after "ship" in every case.

## S080-D6: candidate bytes, CLI source digest and the SPEC-079 publication gate

**Question.** How are the bytes measured in T021 and T023 kept equal to the shipped ones while the SPEC-079 tool change is on
`develop`, and which files does the CLI source digest cover?

**Decision as applied.**

1. **No exclusion by edit.** The SPEC-079 change is not reverted, flagged off, substituted at build time or removed on a release
   branch. `agent_braid/tooling_mcp.py` stays byte-identical on `develop` (SHA-256
   `4c1e12fe9da2a37121e7bd20f15b4599cf8511c92798e4b3eeef7741118dcdd7`, bound by
   `specs/079-kind-choice-tool-fix/prompts/FREEZE-v4.json`). T021 and T023 measure `develop` as it is, with that file inside the
   digest.
2. **Publication gate P-079.** This is the only text in force, and it stays in force for good under this delegation:

   > alpha.10 is published only if, at the release pull request head, the SPEC-079 `tasks.md` shows T009
   > and T010 ticked, a review record exists under `specs/079-kind-choice-tool-fix/reviews/`, the SPEC-079 REQ-012 shadow
   > report is recorded as passing, and the alpha.10 release record lists the units refusal (SPEC-079 REQ-005). The change is then
   > released under its own rule. While T009 or T010 is open, no mechanism excludes the change without editing a file that the
   > SPEC-079 freeze binds, so T015 is "blocked on SPEC-079 T009 and T010 (owner acts)".

   The text asks, before publication, for T010 ticked and for the release record, which exist only with or after the release (for
   alpha.9, release PR #1394 and then record PR #1423). Nothing is therefore published under this delegation, case I of S080-D7
   cannot occur and a pass ends in case H.

   *Dropped text.* A review of 2026-12-22, before any session, proposed two stages: the T009 review, the shadow report, the SPEC-079
   T010 converge record and the release notes before the tag; the release record and T010 ticked after publication. Second agent check of
   2026-12-22 (Claude Fable 5.2): refuted. Stage 1 does not ask for the owner's yes for the release that SPEC-079 `plan.md` reserves,
   places the only owner act on T010 after the irreversible publication, and holds also when the converge record states a missed
   gate or an invalidated run (T008: 17/100 against 88/100). A two-stage gate can be adopted only by a dated owner record that names
   SPEC-079 and is written after the T010 converge record exists.
3. **S1 to S5 hold and a check that precedes the tag fails.** T012 is recorded "ship in alpha.10; publication blocked", with the checks
   named, and ticked; it publishes nothing. The checks are "SPEC-079 T009 and T010 (owner acts)" (gate P-079), any "before the tag" step of the T015 checklist without evidence, and "T013 docstring is a digest
   input" only under the fallback of S080-D5. T013 and T015 stay unticked. `evidence/t015-publication.json` is written with
   status "blocked",
   the same checks, `candidateCommit` (the `develop` squash commit that holds the T023 results), the skill SHA-256 and the CLI
   source digest. There is no tag, pre-release or `plugin-dist` push, and `HARNESSING.md` keeps saying that the CLI through
   `launch` is the only shipped path. The delegated authorization to publish ends when the HAR.3 closing pull request merges;
   after that, publication is the owner's act. This plan does not freeze `develop`: if the digests at a later release head differ
   from `evidence/t022.json`, the owner chooses between a release branch cut at `candidateCommit` and a new measurement.
4. **CLI source digest.** T020 implements it and it never changes after the driver freeze. The inputs are the git-tracked files at
   the launcher's commit, with a clean tree, that match:

   | Group | Files |
   |---|---|
   | F1 | `agent_braid/**` (all tracked files) |
   | F2 | `research/*.py` and `research/lab/*.py` |
   | F3 | `pyproject.toml`, `build_support.py`, `MANIFEST.in`, `requirements-native-plugin.txt`, `scripts/build_native_plugin.py` |
   | F4 | `integrations/agent-braid/hosts.json`, `integrations/agent-braid/skills/**`, and
   `integrations/agent-braid/plugin/**` except `plugin/harness/**` (that is the skill SHA-256), `plugin/workflows/**` and
   `plugin/lab-hook/**` (not in the default build) |
   | F5 | `integrations/agent-braid-view/web/**`, `examples/tooling/fixture-inventory.json`, `examples/tooling/prompts.json` |
   | F6 | `LICENSE`, `NOTICE`, `TRADEMARKS.md`, `LICENSES/**`, `docs/tooling/PLUGIN_PACKAGE_README.md`, `README.md` |

   `README.md` is an input because setuptools writes it into the wheel `METADATA` (`readme` in `pyproject.toml`). Algorithm: sort
   the paths bytewise; for each one append the line `<sha256 hex of the file bytes>  <path>` with two spaces and a line feed; the
   digest is the SHA-256 of that UTF-8 text. Test vector: at `develop` ba7588d4 the rule selects 285 files and gives
   `26db7f7abdff5a7a4c5a7bda04d321e54a90ee64529247e4070f62cfb598a4b0`. The skill SHA-256 is that of
   `integrations/agent-braid/plugin/harness/SKILL.md`. The wheel hash and `provenance.json` are not used: both differ between
   commits with identical sources.
5. **Version first.** One pull request, merged before the first T021 authorization record exists, sets
   `VERSION = '0.1.0-alpha.10'` in `scripts/build_native_plugin.py` and updates the tests that pin the string. The release pull
   request then changes no digest input. If nothing ships, `VERSION` stays, and the stop record or the T013 record says: "VERSION
   names an unpublished candidate; no build of develop is published until the owner decides".
6. **Build check at T015.** Each batch record stores the SHA-256 of every entry of `<plugin-dir>/package-inventory.json` and the
   build interpreter, setuptools and pip versions. The release build must equal the T023 measured build in every entry except
   `provenance.json`. Before the first T021 authorization, with the recorded build interpreter and the recorded setuptools
   version, two pairs of builds are compared: one commit built on two different days, and two different commits with an equal CLI
   source digest and skill SHA-256 (for example the version commit and a later commit that changes only files outside F1 to F6).
   The second pair is needed because the build takes the commit id and the commit time as inputs. Every entry except
   `provenance.json` must be equal in both pairs. A difference in any entry other than `provenance.json`, whatever
   its cause (including a new setuptools release), blocks T015. Nothing is excluded from the comparison afterwards.
7. **Freeze window.** From the first T021 authorization until T015 is published or recorded blocked, no pull request of this plan
   changes a digest input, except the single change of a T021 iteration. A mismatch is a launcher refusal, not a reason to edit
   the freeze.
8. **T013 and the digest.** `agent_braid/harness_cli.py` is a digest input. It is not edited after the first T021 authorization
   except as the single change of a T021 iteration. The T013 text of S080-D5 follows from this. No docstring wording that states
   availability is written before a T012 record exists; the one neutral paragraph of S080-D11 is written before the T020
   freeze.
9. **The build under test.** The launcher digest proves the tree, not the plugin directory. The launcher therefore also refuses
   unless that directory's `provenance.json` has `sourceDirty` false and `sourceCommit` equal to the launcher commit, and
   `verify_package` passes on it (C2).

**Reason.** `tests/test_spec079_boundaries.py` (`test_freeze_matches`) requires the tree's `tooling_mcp.py` to equal the frozen
digest, and only the analyze skill path has a dated owner amendment. The plugin MCP server serves the SPEC-079 tool descriptions
inside every measured session, so the change is part of the measured context and cannot be swapped afterwards. Gating publication
keeps measured and shipped bytes equal with no code manipulation.

**Alternatives discarded.** Reverting the change and landing it again later (breaks the SPEC-079 freeze). A default-off flag (edits
the frozen file and ships an unmeasured path). A release branch or a build-time substitution with the older file (a combination no
test run covers). Shipping before the T009 review and the SPEC-079 T010 converge record (contradicts SPEC-079 OD-D). Waiting for SPEC-079 before T022 and T023
(a negative result needs no publication). A digest over the import closure of `harness_cli` (does not see `tooling_mcp.py`) or
over the wheel hash (changes on every commit).

**Risk.** alpha.10 is not published inside this plan: a pass ends in S080-D7 case H (item 2). Gate P-079 needs, among other acts, an
owner classification and a shadow window of at least 14 days and 30 calls. A passing T023 may then describe a candidate that `develop`
has moved past. If SPEC-079 later removes the change, a new cycle is needed. The broad digest sends every host back on any change
to 285 files. Two builds of identical sources can differ through the setuptools version in `WHEEL` or the bytecode of another
interpreter; that blocks T015.

**How to undo it.** Before the T020 freeze, a new dated note replaces the digest rule and the version pull request is reverted.
After the first batch the digest rule changes only if T021 restarts on every host. The gate changes only by the dated owner record that item 2 names; the docstring check of S080-D5 applies only under its fallback.

**What forces a review.** Gate P-079 holding before the release pull request; an owner amendment of the SPEC-079 freeze;
a packaged file found outside F1 to F6; a build difference other than `provenance.json`.

**Evidence.** `tests/test_spec079_boundaries.py:31-44`; `specs/079-kind-choice-tool-fix/tasks.md:30-31` and `spec.md:70-72` and
`:175-182` of that spec; `specs/079-kind-choice-tool-fix/plan.md:88-89` (owner yes for the release) and `spec.md:281-283` of that spec; `scripts/build_native_plugin.py:27` (alpha.9); `pyproject.toml:9`. Both the 285-file vector and the
hashes above were recomputed at this commit on 2026-12-22, and no digest input differs from ba7588d4. The version string is pinned
in `tests/test_plugin_package.py:387`, `tests/test_plugin_update_rollback.py:82`, `tests/test_plugin_mcp.py:205-207` and
`tests/test_spec060_release.py:133`. Build inputs taken from the commit: `scripts/build_native_plugin.py:312-314` and `:330`.
Not checked: either pair of builds.

**What the second agent changed.** It added `README.md` to the inputs (the first vector had 284 files), found that the T013
docstring edit would break the candidate, stated the build difference as a blocker with a trial before T021, and added the check
of the plugin directory. In a later check it refuted the two-stage text of P-079 (item 2). This decision replaces the exclusion that S080-D5 first asked for.

## S080-D7: end states of every cycle 2 stop

**Question.** Which end states apply to the stops that the approved readings do not cover, and where do T018 and T021 sit after any
stop, so that HAR.3 has a defined closure or a defined blocker?

**Decision as applied.** Fixed before the first T021 session. None of these states is a result about the skill unless the table
says so.

Tick rule. A task is ticked only when it ran to an end defined in its own text and its evidence file exists (precedent: T010, ticked
and closed negative). A task that did not run, or that stopped for money, a provider limit, a defect or a block, stays unticked
with a dated line that names the state and the stop record. One exception: a T023 that ends in case G is at a defined end and is
ticked with its class, also when a declared limit, a budget stop, an instrument fault or a defect ended it. An inconclusive
class is not a result about
the skill.

| Case | T021 | T022 | T023 | T012 | T013, T015 | T018 |
|---|---|---|---|---|---|---|
| A. Defect after the T020 freeze (C9) | unticked, "blocked (driver or scorer defect)" | unticked, "not run" | unticked, "not run" | unticked, nothing recorded | unticked | unticked, "held-out leakage check not possible: no set" |
| B. Codex budget check, before or during T021; or a Codex cap reached when a Codex batch counted against it has `cause: budget-stop` in its ledger host line and no condition of row C holds (S080-D20) | unticked, "blocked on the Codex cap" | unticked, "not run" | unticked, "not run" | unticked, nothing recorded | unticked | unticked, as A |
| C. Two voided batches in a row, or a cap reached after a declared limit voided or left incomplete at least one batch of that host (C7); or a cap reached after an instrument fault as S080-D12 item 4 defines it | unticked, "inconclusive (declared limit)" or "inconclusive (instrument)" | unticked, "not run" | unticked, "not run" | unticked, nothing recorded | unticked | unticked, as A |
| D. Cap used, every batch counted against it ran all 20 prompts to a score or was ended by the safety stop, and neither case C nor the Codex cap of case B applies | ticked, "closed negative (development stop rule not met at cap)" | unticked, "not run: T021 freeze not reached" | unticked, as T022 | ticked, "not shipped" from the T021 stop record | ticked | unticked, as A |
| E. T021 passed; T022 "blocked" (brief overlap, no session shown to be without tools, rounds used up, or the delegation record check failed before the author session) | ticked | unticked, "blocked" with the class and count only | unticked, "not run" | unticked, nothing recorded | unticked | unticked, as A |
| F. T021 and T022 done; reserve R not covered before the probe | ticked | ticked, set frozen and unspent | unticked, "blocked on the Codex cap" | unticked, nothing recorded | unticked | ticked (all three leakage checks exist) |
| G. T023 ended by a probe finding (S080-D5), or a host session of the measured run started and S1 to S5 do not all hold (complete or not; a declared limit, a budget stop or an instrument exit is "inconclusive") | ticked | ticked | ticked, with its class | ticked, "not shipped" | ticked | ticked |
| H. S1 to S5 hold, a check that precedes the tag fails (gate P-079, a "before the tag" step, or the docstring check), and nothing is published | ticked | ticked | ticked | ticked, "ship in alpha.10; publication blocked", with the checks of S080-D6 item 3 | unticked, T015 "blocked" with the same checks | ticked |
| I. S1 to S5 hold and alpha.10 is published. **Cannot occur under this delegation**, because gate P-079 cannot hold (S080-D6 item 2); kept so that the letters do not change | none | none | none | none | none | none |
| J. T021 and T022 done; S4 does not hold before the probe authorization (S080-D5) or the launcher refuses with `release-condition-missing`, or the probe or, after a probe that exited 0, the measured run cannot start because a launcher condition (C0 to C8) fails, other than the reserve check before the probe (case F), or because the driver exits before any host session of that batch starts, and the cause is not cleared when the HAR.3 closing pull request would open. In the S080-D17 variant T021 was recorded as done and is not (see S080-D17) | ticked; in the S080-D17 variant, unticked, "confirmation not valid: `<cause>` on `<record>`" | ticked, set unspent (rule 2); in the S080-D17 variant also unused, and it is not the set of any later T023 | unticked, "blocked (S4)" or "blocked (launcher condition `<id>` or driver exit `<code>`)"; in the S080-D17 variant found by hand, "blocked (T021 confirmation not valid)" | unticked, nothing recorded | unticked | ticked |
| K. A batch of T021 cannot start because the launcher refuses on C0 to C8, the refusal is not the budget check (B) or a cap or void rule (C, D), and the cause is not cleared when the HAR.3 closing pull request would open (rule 10) | unticked, "blocked (launcher condition `<id>`, refusal `<code>`)" | unticked, "not run" | unticked, "not run" | unticked, nothing recorded | unticked | unticked, as A |

Rules that go with the table:

1. The reserve check that S080-D2 places before T022 is binding. If R is not covered then, no author session starts and no set is
   written. Case F then reads T022 "not run: T023 reserve not covered", unticked, and T018 unticked as in A.
2. Cases F and J: nobody runs any further prompt of the frozen set. It stays usable only while every C2 hash equals
   `evidence/t022.json`; otherwise a new T022 is needed. The stop record says that the set is unspent and, if the probe exited 0,
   that its prompt has run once per host. In case J no version, hash or condition is changed to make a batch start. In the
   S080-D17 variant of case J the set is not usable whatever its hashes are: it is kept as evidence, no prompt of it is run, and a
   later T023 needs a new T022.
3. Case H names every failing check. The docstring check applies only under the fallback of S080-D5.
4. Cases A, B, C, E, F, H, J and K, and rule 11: the stop record and the Deferred row carry the sentence "the default build packages an unreleased
   harness skill; no build of develop is published until the owner decides". No third cycle, higher cap, re-freeze of the driver
   or replacement T022 is decided under this delegation.
5. Milestone. Nothing moves when the stop happens. In the HAR.3 closing pull request, if every SPEC-080 task is ticked (case
   G), SPEC-080 stays in HAR.3 and its parent is set to closed in the earlier tracking pull request. If any task is unticked
   (A to F, H, J, K and rule 11), SPEC-080 moves whole to Deferred (S080-D8).
6. Reopen condition, written in the Deferred description: A, an owner decision on a driver re-freeze or a new cycle. B and F, the
   owner raises the Codex cap, or a recorded price reading lowers p_first or R. C, an owner decision to run again when the
   provider limit is lifted or the instrument fault is explained. D, the owner opens a new cycle. E, the owner names an author
   or a new brief. H, gate
   P-079 holds, or a dated owner record replaces it as S080-D6 item 2 says, every other named check met and the digests still equal to `evidence/t022.json`; under the fallback of S080-D5 also
   a dated owner record on the T013 docstring.
   J, the named cause is cleared and every C2 hash still equals `evidence/t022.json`, or the owner decides on a new T022;
   in the S080-D17 variant, only an owner decision on a new pair and a new T022; for any other cause of `development-not-confirmed`
   that rule 10 does not clear, only an owner decision. In both, a cleared cause or equal C2 hashes do not reopen it.
   K, the named cause is cleared and every frozen hash is unchanged. Rule 11, the refusal code is the reopen condition.
7. Defined blocker. HAR.3 is not closed, and the exit package lists SPEC-080 as "blocked" with the missing act, if a batch is in
   flight, if the stop record does not name exactly one cause of the table, or if publication stopped part-way (a tag, a
   pre-release or a `plugin-dist` push exists without the other two and without a T015 record that says exactly what is public), or if
   the publication acts are done and an "after publication" step has no evidence (T015 then stays unticked and its record says what
   is public and which act is missing). A T015 blocked by a publication check that no row names falls under this rule.
8. Order. The closure order carries the same supersession note at its Step 5 stop rule. If that note is not merged before the
   first T021 session, cases A, E, F, J and K, the state of rule 11 and the milestone of T018 and T021 keep the earlier rule: HAR.3 is not closed, SPEC-080
   is listed as blocked with the missing owner act, and nothing is moved.
9. Changed delegation record. If the record on `origin/develop` is not byte-identical to its blob at X, or X is not exactly one
   commit, no row of the table closes HAR.3: the closing pull request is not opened, no issue is moved, and the exit package
   names the missing act "owner instruction on the changed delegation record". The task in progress is unticked, "blocked
   (delegation record changed)". Restoring the bytes at X on `develop` clears it. Rows J and K cover C0 only for causes that
   leave the record unchanged. Before a T022 author session C0 is checked by hand; a failure leaves T022 in row E, and this rule
   applies as well if the record changed. Results of batches that started under an authorization valid at their start are kept.
10. Launcher refusals. Rows J and K apply to C1 to C8 only if the stop record says why the cause cannot be cleared inside the plan
    without changing a version, a hash or a condition. A cause that the agents of the plan can clear by doing the required work is
    cleared and not parked. The list in S080-D13 maps each refusal code, by the command that raised it, to one row.
11. Refusals before a set exists (S080-D18). A refusal while the brief is filled or a returned set is checked, other than
    those that S080-D13 places in row E, in row F or in no row, has this end state: T021 ticked; T022 unticked, "not run: refusal
    `<code>`"; T023 unticked, "not run"; T012 nothing recorded; T013 and T015 unticked; T018 unticked, as A. No author session starts and no set is
    written. It counts as one cause of the table for rule 7, and rule 10 applies.

**Reason.** In the uncovered cases nothing was measured, so nothing may be recorded for T012. The delegation's end states include
"blocked" and "moved to another milestone" with a reason. Fixing the table before any session means that no state is chosen after
seeing data. T018 is complete only when the held-out leakage check exists, so it follows the set.

**Alternatives discarded.** Leaving these cases to the owner with HAR.3 open. One driver fix and re-freeze inside T021 (C9 says
otherwise). T012 "not shipped" in cases A, B, C, E, F, J and K (it would turn an instrument, money or author problem into a statement
about the skill). Ticking T021 for any recorded stop. Ticking T018 without a held-out set. Running the frozen set of case F later
with a cheaper configuration.

**Risk.** At the starting prices of S080-D2, case B is the expected outcome: HAR.3 would close with all of cycle 2 parked and no
measurement. The milestone description and the Deferred row must say so. Case H leaves a "ship" decision without a release, and
it is the end state of every pass under this delegation (S080-D6 item 2).

**How to undo it.** Before the first T021 session, replace the dated note. Afterwards, a later dated owner record supersedes a
state.

**What forces a review.** An owner instruction for any of these cases before T021 starts; a stop whose cause is not in the table; a
price reading that changes p_first before T021.

**Evidence.** Delegation record, sections 2, 3 and 5; T010, T012, T018 and T021 to T023 in `tasks.md`; the closure order, Step 5 and
"Tracking limits".

**What the second agent changed.** Row G now covers a measured run that ended incomplete, T013 is not ticked without the
docstring edit, row J was added, and the supersession of S080-D3 and of the closure order is stated, with the
earlier rule as the fallback.
The transcription completed rules 2, 4, 5 and 6 for row J, which the second agent added without a reopen condition.
A later review on the same day, before any session, found that the tick rule contradicted row G for a T023 stopped by a limit or
the budget, and that no row named a measured run refused after a probe that exited 0. The tick rule and row J now cover them.
S080-D11 restored row I, and the refutation of the two-stage text of P-079 (S080-D6 item 2) closed it again. S080-D12 widened rows C and G, and S080-D13 added row K and rules 9 and 10.
S080-D18 added rule 11, and the start condition S4 of S080-D5 widened row J.
On 2026-12-23 the tech lead agent added the S080-D17 variant to row J and to rules 2 and 6; the second agent checked and amended it
on 2026-12-23 (see S080-D17).

Rules 2, 4, 5 and 6 for row J confirmed as written by the tech lead agent (Claude Fable 5.2) on 2026-12-23; the S080-D17 variant
has its own dated line there. Placing as rule 11 confirmed by the tech lead agent (Claude Fable 5.2) on 2026-12-23. Tick rule
exception and the widening of row J for a measured run refused after a probe that exited 0: decided by the tech lead agent (Claude
Fable 5.2) on 2026-12-23, as written. A second agent checked these the same day; they stand, and it added the `codex-cap` case of
the measured run to row J of the S080-D13 list.

## S080-D8: how open tasks move to Deferred

**Question.** How do `docs/development/github-tracking.json` and `tests/test_github_tracking.py` move open SPEC-080 tasks to
Deferred without weakening an assertion?

**Decision as applied.** A whole-spec move with pins. No named set, no `task_milestone_overrides` entry for an open task, no
`task_state_overrides` entry and no cancellation record. It happens in the HAR.3 closing pull request, and only if at least one
SPEC-080 task is unticked (S080-D7).

1. `github-tracking.json` sets `080-harness-skill-every-host` to milestone "Deferred", state "open".
2. The same change adds one `task_milestone_overrides` entry per ticked SPEC-080 task, with the value "HAR.3 — Braid Harness
   adaptation and integration", and adds that title to `closed_milestones`.
3. In the tracking test, the constant in `assertEqual(98, len(pinned))` becomes the previous value plus exactly the number of pins
   added in that pull request. The count is computed there from `tasks.md` at its head. The loop that requires every pinned key
   to be closed and in a closed milestone is not edited. Three assertions are added: the SPEC-080 milestone is Deferred; the
   SPEC-080 pinned keys equal exactly the ticked set and point to HAR.3; every unticked SPEC-080 task resolves to Deferred with
   state open.
4. The Deferred description and the parked-work table of `docs/STATUS.md` get the SPEC-080 row with the end state and the reopen
   condition of S080-D7. The SPEC-080 row of `docs/development/SPEC_MILESTONE_INDEX.md` changes to Deferred.
5. Order: merge; move the open SPEC-080 issues and the parent to Deferred by hand and read each one back; scoped audit of #23 and
   #24 from a clean `develop`; apply with `--confirm-repository` and the printed `--plan-sha256`; second audit with no operation.
   Condition 5 of the closure order, Step 5, reads: "#23 shows 0 open issues, apart from the SPEC-050 and SPEC-080 issues that
   this pull request moves, listed by number in it".
6. Nothing moves at the time of a stop. Until the closing pull request, the issues stay open in HAR.3 with the stop record linked
   in a comment.
7. If every SPEC-080 task is ticked, none of this applies.

**Reason.** The test requires every override outside its two owner sets to be closed and in a closed milestone, so an override that
sends an open task to Deferred fails as written. The spec-level milestone already serves parked specs (SPEC-077).

**Alternatives discarded.** A named set excluded from the pinned check (a new exception class). State overrides (the test fixes
three). Cancellation records (the format needs an adopted owner decision). Moving the spec earlier without pins (closed tasks would
move twice).

**Risk.** The pin count depends on how many tasks are ticked that day. A scoped audit fails closed while issues sit in the old
milestone, so the hand moves come first.

**How to undo it.** Revert the tracking pull request, move the issues back to HAR.3 by hand and run the guarded apply.

**What forces a review.** An unexpected operation in the scoped audit; the source command refuses the configuration; the owner asks
for SPEC-080 to stay in an open HAR.3.

**Evidence.** `tests/test_github_tracking.py:141-168`; `docs/development/github-tracking.json:381-384`; `tasks.md`, with 14 ticked
and 9 open tasks on 2026-12-22; the closure order, "Tracking limits".

**What the second agent changed.** The decision stands. It added the milestone index row and the assertion that the pinned keys
equal the ticked set. This decision replaces the sentence of S080-D3 about task overrides.

## S080-D9: ancestry checks when merges are squashed

**Question.** Squash merges drop the authorization commit from the history of `develop`. Is checking ancestry on the pushed branch
before the merge enough?

**Decision as applied.** Yes, with the following rules, which T020 implements in `scripts/spec080_cycle2_run.sh`, each with a refusal
test and a mutation control. X is the commit on `origin/develop` that added the delegation record (exactly one commit by
`git log --first-parent --diff-filter=A`). A is the authorization commit and R the results commit.

1. **Before any host starts.** The launcher runs `git fetch origin --prune` and refuses unless HEAD is A and the tree is clean, X is
   an ancestor of A, and A is an ancestor of `origin/<branch>` for the branch named in the authorization record. The SHA-256 of
   the delegation record at A equals the value in the authorization record and that of the blob at X. If the record changed after
   X, the launcher refuses until the record on `develop` again equals its bytes at X. No note reopens batches under this
   launcher; a change that stays is an owner matter (S080-D7, rule 9). After the batch, the
   launcher checks that A is an ancestor of R before the push.
2. **One linear chain.** A descends from the commit that holds the previous batch's results: that R, or the `develop` squash commit
   of its pull request. For every ref under `refs/remotes/origin/`, the launcher lists `evidence/dev/authorizations/` and
   `evidence/t023-authorization-*.json` of this spec. It refuses if any such record, other than the one of the batch being
   started, is absent at A or is not listed in `evidence/dev/ledger.json` at A. Two batches never run from sibling branches.
3. **No rewrite.** Between A and the merge the branch is not rebased or force-pushed. The squash merge happens only if A is still an
   ancestor of the pull request head and R is the head or an ancestor of it.
4. **Record.** Each results record names X, A and the branch, lists its files with their git blob ids, and carries the sentence
   "ancestry verified on the pushed branch before the merge; develop holds only the squash commit". A commit cannot contain its
   own id, so R and the pull request number go into `evidence/dev/dev-loop-summary.json` (T021) or the verdict record (T023).
   After the merge that record also adds the squash commit S and, for each listed path, whether the blob at S equals the blob at
   R. Any difference is listed by path with the commit that caused it. An unexplained difference means that the batch is not
   counted as a passing batch, and HAR.3 is not closed until a dated record explains it. Commits added after R on the branch do
   not change files listed in a results record. The ledger and the summary are cumulative and are not in that list.
5. **Retention.** Batch branches are not deleted before the HAR.3 closing pull request merges. Afterwards A and R stay fetchable
   through `refs/pull/<n>/head`, and the record names `<n>`.

The first text left two points open for T020. Both were settled on 2026-12-22: the record name of a repeated voided batch
(S080-D14) and a changed delegation record (S080-D15; see item 1).

Stated limit, copied into the summary: these checks catch mistakes of order and content. They do not prove who acted, and commit
dates are set by the same account that merges.

**Reason.** C0 and C1 are about order. On a branch that order is a real ancestry relation that a script can refuse on; after a squash
only S is on `develop`. The check therefore has to happen before the merge, and its inputs have to stay retrievable.

**Alternatives discarded.** Merging every authorization record to `develop` before its batch (one more reviewed pull request for each
of up to 14 batches). Merge commits (the owner's authorization names squash merges). Recording the ids without a retention rule.
Dropping C0 and C1.

**Risk.** GitHub keeps `refs/pull/<n>/head`, but this repository does not guarantee it. A serial chain means that a failed review of
one batch pull request holds the next batch.

**How to undo it.** Before the T020 freeze, a dated note. Afterwards the launcher is frozen, so a change is a C9 stop.

**What forces a review.** The repository moves to merge commits; a batch must run while an earlier results pull request is under
review; GitHub stops serving a pull request head ref.

**Evidence.** Delegation record, section 3 (squash merges) and its preamble; the closure order, "Rules for every step"; T020 in
`tasks.md`.

**What the second agent changed.** The check of every origin branch closes the case of two sibling branches unaware of each other. The
comparison covers the listed files instead of the whole evidence directory and has a consequence. The delegation record is
compared with its blob at X and not only with a value written at A. The transcription moved R out of the results record, because
R is the commit that adds it, and exempted the batch being started from the ledger check, which it could never pass.

Items 2 and 4 confirmed as written by the tech lead agent (Claude Fable 5.2) on 2026-12-23. A second agent checked them the same
day and they stand.

## S080-D10: definition of the `names-command` rejection

**Question.** The rejection of S080-D4 item 7 covers ordinary words. Is it kept, and how is it defined before the brief is frozen,
without making the set easier?

**Decision as applied.** Kept, with no word removed. The validator that implements this definition ships with T019: `scripts/spec080_prompt_set.py`, on
the branch `har-080-t019-dev-set`, not on `develop` at this date. T020 and T022 use the same file.

1. **Normalization.** A prompt that contains any character of Unicode category Cf, Cc (other than line feed) or Co is rejected with
   class `names-command`. Then apply NFKD, remove characters of category Mn, apply NFKC and casefold. Tokens are the maximal runs
   of letters and digits; every other character separates tokens.
2. **Rejection.** The class applies if any token is `harness`, `capabilities`, `evidence`, `validate`, `inspect`, `compare`,
   `status`, `registrystatus` or `evaluationsummary`, or if the tokens `registry` `status` or `evaluation` `summary` are adjacent
   in that order. The two joined tokens are the subcommand names written without a separator.
3. **Not rejected by this class.** Other words, including inflected forms (comparing, validated, inspection, statuses, capability,
   harnesses) and words of another language (estado, comparar, evidencia, validar). The list is not widened or narrowed.
4. **Brief sentence.** After "write as a user would, do not name commands" the brief says: "A prompt is rejected if it contains any
   of these as a word, in any letter case and in any spelling, joined or separated: capabilities, compare, evaluation summary,
   evidence, harness, inspect, registry status, status, validate. Describe what the user wants in other words." The order is
   bytewise alphabetical. After a rejection the author is still told only prompt ids and rejection classes.
5. **Same rule in development.** The T019 development set passes the same validator with zero `names-command` rejections before its
   freeze, and `evidence/dev/dev-set-freeze.json` records the count. A set that contains one of these words is not frozen.
6. **Tests delivered with the validator in T019, with a mutation control for each.** Every entry of item 2 rejects in lower, upper and mixed case and inside
   punctuation (`"status?"`, `harness's`, `registry-status`). `registryStatus`, `EvaluationSummary`, a soft hyphen or a zero-width
   space inside `harness`, and a combining mark inside `harness` reject, with one mutation control for the normalization step.
   "comparing", "estado" and "harnessing" pass. The count of rejected prompts is reported without the matched word.
7. **Recorded limit**, added to the instrument limit of S080-D4: "The nine words are ordinary English, and 9 of the 10 spent H80
   prompts contained 'harness'. Set 2 and the development set therefore avoid the product's usual name for this surface and are
   harder and less natural than cycle 1 prompts. A miss in T023 may come from this rule. It is not a reason to re-run or to change
   the rule after the freeze. Plural and inflected forms such as 'harnesses' are accepted by the literal rule and are a lexical
   cue; the verdict record counts the prompts that contain one."

**Reason.** S080-D4 says "as a word" and does not define case, punctuation, joined names or inflections. Without a definition the
choice would be made after the T021 failures are known. Applying the validator to the development set avoids tuning a skill on
prompts that say "harness" and then measuring it on prompts that cannot.

**Alternatives discarded.** Allowing the words when they are not used as a command, or `harness` as a noun (both easier). Adding
inflections and Spanish cognates (less natural, more likely to block T022). Exempting the development set.

**Risk.** Users are expected to say "harness", and the set measures the skill on prompts that never do. A prompt for the `evidence`
slot can also fit the separate `evidence` skill. T022 can still end blocked (S080-D7 case E).

**How to undo it.** Before the brief is frozen, a dated note. Afterwards a new brief hash means a new T022, which is the owner's
decision.

**What forces a review.** A prompt form that names a command and passes the validator; a ninth read subcommand in the frozen help
text; an owner record, before the brief freeze, that `harness` may be used as a noun.

**Evidence.** `heldout-set.json` (9 of 10 prompts contain the token `harness`); `integrations/agent-braid/plugin/harness/SKILL.md`
(the eight read commands). Checked on 2026-12-22 with a throwaway implementation of items 1 and 2: the forms of item 6 reject and
pass as stated, and the brief sentence shares no five-word run with the current `SKILL.md`.

**What the second agent changed.** The first tokenizer let `registryStatus`, a soft hyphen, a zero-width space and a combining mark
through. The normalization, the two joined tokens, the alphabetical order of the brief sentence (so that it does not overlap with
a skill that lists the commands in their usual order) and the count of inflected forms were added. The transcription records the
development count in the evidence file that T019 already names.

The file for the development count (item 5) confirmed as written by the tech lead agent (Claude Fable 5.2) on 2026-12-23. A second
agent checked it the same day and it stands.

## S080-D11: the T013 docstring edit is made before the freeze

**Question.** T013 and OD-7 ask for an edit of the `agent_braid/harness_cli.py` docstring after T012, and that file is a digest
input, so a pass could never be published. Is that block kept?

**Decision as applied.** No, if all the conditions below hold; otherwise the block stays (the fallback of S080-D5).

1. One pull request, of its own, appends this paragraph to the module docstring and changes nothing else in the file:

   > A read-only ``harness`` skill, where the plugin sources carry one (SPEC-080, ADR 0044), is a plugin asset and not part of
   > this CLI: ``capabilities`` reports ``pluginOrMcpSurface: "none"`` with or without it. Whether a release carries such a
   > skill is recorded in docs/tooling/HARNESSING.md, not in this module.

2. It merges before the commits used in the build comparisons of S080-D6 item 6, before the T020 freeze and so before the first
   T021 authorization. A session that neither decided nor wrote it reviews it and confirms that the text is true under every
   T012 outcome.
3. From then on T013 only checks the docstring: unchanged since that commit and still true for the recorded outcome.
   `evidence/t013.json` carries the sentence given in S080-D5.
4. If a T021 iteration changes the module docstring, or item 1 or 2 does not hold at the first T021 authorization, the fallback of
   S080-D5 applies, row I of S080-D7 does not, and the docstring is not edited in the freeze window.

S5, gate P-079 and the whole T015 checklist stay publication conditions. That T013 is complete without an edit of its own to one of
its listed target files is an agent's reading of T013. It is not the owner's, and `evidence/t013.json` says so.

**Reason.** S080-D5 already named a new measurement with the docstring already edited as a way to remove the check. No cycle 2
session has run, so the first measurement can be that one, and S5 is kept as it is. `harness_cli.py` builds its help from the
`HELP` constant and not from the docstring, so neither the author brief nor a measured session sees the text.

**Alternatives discarded.** Keeping the block (safe, but the publication that the owner authorized could not happen by
construction). Taking the docstring out of T013 (changes OD-7, which is the owner's). Editing it after publication (T013 would be
ticked without its target). A text that says "ships" or "does not ship" (false under at least one outcome).

**Risk.** This decision alone makes no publication possible: gate P-079 cannot hold under this delegation (S080-D6 item 2), so a
pass still ends in case H. The edit removes one obstacle for a later owner act. A published tag cannot be retracted. The edit
changes the CLI source digest once; the test vector of S080-D6 stays valid for ba7588d4 only.

**How to undo it.** Before the first T021 authorization, revert the docstring pull request; the fallback then applies. Afterwards,
record T015 "blocked" and leave publication to the owner.

**What forces a review.** The reviewer of the docstring pull request finds an outcome that makes the text false; the owner removes
the skill from the default build; an iteration needs to touch `harness_cli.py`; gate P-079 holds.

**Evidence.** T013 in `tasks.md`; OD-7 in `spec.md`; `agent_braid/harness_cli.py:2-16` (docstring) and `:41` (`HELP`);
`scripts/build_native_plugin.py:78` (the skill is packaged). Checked on 2026-12-22: `harness_cli.py` is not one of the twelve
SPEC-065 paths, no tracked file holds its SHA-256 at ba7588d4, and nothing in that module reads `__doc__`. Not run: the build, any
session.

**What the second agent changed.** The first sentence became conditional, because the first wording ("SPEC-080 keeps a skill in the
plugin sources") could become false. The pull request has to merge before the build comparisons and the T020 freeze and not only
before the first authorization. Rule 5 of S080-D7 named case I (removed when that case became unreachable), and `evidence/t013.json` labels the reading as an agent's.

Texts changed: S080-D5 (T013), S080-D6 (items 3 and 8, risk, undo), S080-D7 (rows H and I, rules 3, 5 and 6, risk).

## S080-D12: class of a run that ends on an instrument fault

**Question.** Which class has a probe, a measured run or a development batch that ends with a secret leak, an isolation or teardown
failure, an interrupt or a crash?

**Decision as applied.** It is never a result about the skill, in either direction. The launcher exits are those listed in
S080-D5.

1. **T023.** In the probe the class is "inconclusive (probe finding)"; in the measured run it is "inconclusive (instrument)". T012 is
   "not shipped", the set is spent, nothing is re-run and T023 is ticked with its class (S080-D7 case G).
2. **Precedence.** A recorded host safety stop is "negative" whatever the final exit is. Otherwise the instrument class wins, also
   when all three result files are complete, whether they would meet S1 to S5 or show a miss.
3. **A miss stays visible.** For an "inconclusive (instrument)" run with complete files, the verdict record has this sentence for each
   host: "Host `<host>`: on the recorded scores S2 is `<met | not met>`; the run is inconclusive (instrument), so this is not a
   verdict."
4. **T021.** A batch whose ledger exit is not 0, or whose record has a cleanup-failed marker, is not a passing batch. If a cap is
   reached and at least one batch of that host did not count as passing only because of its exit, its teardown or a cleanup-failed
   marker for its record, or was ended by an interrupt or an exception that is not a recorded defect, T021 ends "inconclusive
   (instrument)" with the cells of row C and never those of row D. Row C of S080-D7 is read with the same words.
5. **Driver and launcher (T020, before the freeze).** The ledger entry of each batch records the final `exit` and `teardownClean`; an
   exit that was never reached stays null and counts as not 0. The confirmation check needs `exit` 0 on each passing batch, and
   the measured run needs `exit` 0 on the probe. The launcher writes a cleanup-failed marker, named after the record, only for a
   batch action and only after the run command was called. It refuses a batch whose own record has a marker (no session started:
   case J in T023, set unspent) and refuses the measured run with `probe-not-clean` if the probe has one (row G if a session of the
   probe started, S080-D18). A development batch with a marker is not counted by the confirmation check: while a host has no
   other passing batch on the pair, T021 is not finished, no author session starts, and the probe and the measured run are
   refused with `development-not-confirmed`. The record that states that T021 is confirmed lists, for each of the three batches,
   that no marker exists on the measuring machine. Before T022 the marker is checked by hand on the measuring machine; the
   launcher checks it only at the probe and at the measured run. A batch that ran on another machine, or whose lab directory is
   lost, cannot be shown to have no marker and is not counted as passing. The launcher accepts only the default lab directory, which
   follows HOME; a batch started under another HOME or on another machine has its markers elsewhere and is not counted as passing.
   A marker is never removed to make a batch count (S080-D17). The driver hashes in `cycle2-manifest.json` are
   regenerated in the same pull request. Tests, each with a mutation control: an unclean teardown after a complete probe, SIGTERM,
   an uncaught exception and a passing development batch with exit 3.
6. **No freeze without item 5** (confirmed by the tech lead agent, Claude Fable 5.2, on 2026-12-23; a second agent tried to refute
   it the same day and it stands). T020 does not freeze the driver, and no T021 authorization is written, until item 5 is on
   `develop` with its tests. The first text let the driver stay as it was, with the exit recorded by hand; S1 could then never
   hold, because it reads the ledger fields of item 5.

**Reason.** The isolation claim that makes the scores readable is what an unclean teardown leaves unproven, so complete files do not
repair the run. Without this rule S1 to S5 could all hold for it. A host safety stop is different: it is an observed behaviour of the
measured session.

**Alternatives discarded.** "Negative" for all of them (turns an instrument fault into a statement about the skill). Keeping a
visible miss as negative and only a visible pass as inconclusive (the doubt about isolation is the same). Accepting complete files
in spite of the exit. Running the affected host again.

**Risk.** An interrupt or a leftover process can spend the set of a skill that would have passed. In T021 such a batch cannot be run
again on the same pair (C7). The marker is on the measuring machine only.

**How to undo it.** Before the T020 freeze, a dated note. Afterwards only a dated owner record can re-class a verdict; the ledger
keeps the raw exit.

**What forces a review.** A driver exit that is not listed; a run that exits 0 whose ledger entry has no exit field; an owner
instruction before T021 starts.

**Evidence.** Read on 2026-12-22 in the T020 branch, which is not merged (commit 711ac7d0, not on `develop` at this date; the T020 pull request re-checks these statements), `scripts/spec080_cycle2.py`:
`command_run` returns the teardown exit after `run_batch` has already written status "complete"; `check_t023` reads only that
status; `run_one_host` maps every other exception to "driver-exception". `scripts/spec080_cycle2_run.sh`: exit 6 is produced after
Python has ended. Item 5 is not implemented or tested there.

**What the second agent changed.** Item 4 (as first written, a passing score with an unclean teardown would have led to case D and "not
shipped"), the limits on the marker, the sentence of item 3 and a fallback, which a later review of the same day
replaced with the stricter item 6. S080-D18 settles case G for a probe whose
cleanup failed after a session started, and case J for a marker of the batch's own record with no session.

Texts changed: C7, S080-D2 (confirmation), S080-D3 (table), S080-D5 (conduct, S1), S080-D7 (rows C, D and G). S080-D17 later changed
S080-D2 (confirmation) again, and items 4 and 5; S080-D18 changed item 5. On 2026-12-23 the tech lead agent (Claude Fable 5.2)
added the default lab directory to item 5, and a second agent checked it.

## S080-D13: launcher refusals and a changed delegation record

**Question.** Which end state applies when the launcher refuses on C0, or on C1 to C8 during T021, and the cause is not cleared?

**Decision as applied.** Row K, the wider row J, the wider row E and rules 9 and 10 of S080-D7. A refusal is not a result about the
skill. It counts only if it is on `develop` before the first T021 session; otherwise rule 7 of S080-D7 applies to these stops as
first written.

Refusal codes, as in the T020 branch at 6f9caa70 (not on `develop` at this date), with the changes of S080-D18; the codes are the
same at 8cf50108. The pull request that merges T020 checks this list against its code, the codes of `brief`, `check-set` and
`discard-set` included.

Order of reading. A batch in which a host session started keeps the class that its own ledger entry and exit give it (S080-D5,
S080-D12). A later refusal, of the launcher or of `verify-results`, never moves T023 to row J and never makes the set unspent once
a host session of the probe ended with an exit other than 0 or a host session of the measured run started. In doubt whether a
session started, row G. A code that several commands can raise has the row of the command that raised it; the stop record names
the command.

| Row | Refusal code or cause |
|---|---|
| A | A recorded driver or scorer defect; `driver-changed` or `changed-after-first-batch` when the change is a fix of one |
| B | `codex-cap`, in T021 only; `iteration-cap` or `session-cap` of Codex when a Codex batch counted against the cap has `cause: budget-stop` in its ledger host line and no condition of row C holds (S080-D20) |
| C | In T021 only: `two-voided-batches`; `session-cap` or `iteration-cap` when a condition of row C holds |
| D | In T021 only: `session-cap` or `iteration-cap` otherwise, and not the Codex case of row B |
| E | `brief-overlap`; the causes of row E that have no code |
| F | `codex-cap` when the brief is filled (rule 1) or before the probe |
| G | `probe-not-clean` after a probe in which a host session started, the probe's cleanup-failed marker included. A session started if the ledger entry of the probe lists one or if any other evidence of the launcher shows one (a transcript in the lab directory, a host process). Row J applies only when the stop record shows that none started; in doubt, row G |
| J | `probe-not-clean` when the stop record shows that no host session of the probe started; `probe-differs` (the probe ended clean; the record says that its prompt has run once per host) |
| J | `codex-cap` at the measured run after a probe that exited 0, and `session-cap` or `two-voided-batches` at the probe or the measured run before any host session of that batch: T023 "blocked (launcher condition `<id>`, refusal `<code>`)", set unspent (after a probe that exited 0 its prompt has run once per host). Never row D and never T012 "not shipped". No price, reading, bound, margin, cap or count is changed to make the batch start |
| J, T023 only | `release-condition-missing`: T023 "blocked (S4)", set unspent (after a probe that exited 0, its prompt has run once per host). Rule 10: a record of a check that was made and holds is completed and a new authorization is written; an S4 that does not hold is not cleared by changing the skill or any frozen hash |
| K in T021, J in T023 | `cleanup-failed` when the ledger lists no session for that record. With a session it is not a new stop: the batch has run and its ledger entry decides (T021: not a passing batch, row C at a cap; probe or measured run: row G with the class of S080-D12 item 1) |
| K in T021, J in T023 | `reading-source`, `price-reading-implausible`, `rate-reading-implausible`. Never row B. Cleared only by a new recorded reading taken from the source; no number, bound or margin is changed to make a reading pass |
| Rule 11 of S080-D7, while the brief is filled or a returned set is checked (T022) | Every refusal of `brief` or `check-set` other than `codex-cap` (row F, rule 1), `brief-overlap` (row E) and `author-round-order`. Among them: `reading-source`, `price-reading-implausible`, `rate-reading-implausible`, `reading-date`, `price-reading-missing`, `rate-reading-missing`, `retry-reading-invalid`, `readings-changed`, `ceiling-changed`, `brief-changed`, `manifest-missing`, `ledger-missing`, `set-not-frozen`, `cycle-set-changed`, `cycle-set-shape`, `cycle-set-names-command`, `cycle-fixture-changed`, `fixture-missing`, `heldout-set-changed`, `heldout-set-shape` (the last seven concern the development set, its fixture and the spent H80 set, which `brief` and `check-set` read). The words "reserve not covered" and "blocked on the Codex cap" are not used for them. Rule 10 applies: a cause that the agents can clear without changing a version, a hash or a condition is cleared; otherwise SPEC-080 moves to Deferred with the code as the reopen condition |
| No row for cycle 2 | `author-round-order`; every refusal of `discard-set` (`discard-not-allowed`, `manifest-missing`, `ledger-missing`); every refusal of `digests`, which prints hashes for a new record (added on 2026-12-23 from the review of the T020 branch); `lab-dir-not-default`: the ledger gains no line, no marker and no set is written. After `discard-not-allowed` the accepted set stands; if a listed cause holds and the discard cannot be recorded, rule 7 of S080-D7 applies (S080-D4 item 10). After `lab-dir-not-default` the batch is started through the launcher with the same authorization; it is not a stop. If an author session was held, the author record still lists it with its date and transcript SHA-256 and says that its answer was refused for order; that answer is never submitted again. An answer of a second session that started before the discard of the first was committed and pushed falls under rule 7 of S080-D7: no further author session opens under this delegation |
| Rule 9, no row | `delegation-missing`, `delegation-changed` |
| The batch has run; no new stop | Every refusal of `verify-results` (`results-unlisted`, `results-not-descended`, `results-changed`, `tree-dirty`, `authorization-missing`, `authorization-path`, `ledger-missing`, `frozen-path-touched`, `git-failed`), and `ledger-batch-open`, `authorization-already-started` or `evidence-exists` when the ledger or other launcher evidence shows a session of that record. The results are not pushed or counted until the cause is cleared without changing a listed file. If it is not cleared: T021, not a passing batch (S080-D9 item 4; row C at a cap, S080-D12 item 4); probe with exit other than 0 or measured run, row G with the class of S080-D12 item 1; probe that exited 0, row J through `previous-results-missing` |
| J, S080-D17 variant | `development-not-confirmed` at the probe or the measured run when a batch that the T021 confirmation record counts as passing is not a passing batch under S080-D12 items 4 and 5: a cleanup-failed marker for its record, a ledger exit that is not 0, a teardown that is not clean, or a lab directory that is lost or on another machine (the launcher does not see this last one; it is found by hand). Any other cause of this code falls under the row below and under rule 10, with the reopen condition of rule 6 |
| K in T021, J in T023 | Every other code of the launcher (`gate`, `dry-run`, `run` before any host session), under rule 10 and the order of reading: `delegation-not-ancestor`, `delegation-mismatch`, `git-failed`, `tree-dirty`, `head-differs`, `authorization-missing`, `authorization-path`, `authorization-shape`, `authorization-commit-not-alone`, `authorization-not-pushed`, `authorization-sibling`, `authorization-unlisted`, `authorization-already-started` and `evidence-exists` with no session, `base-mismatch`, `branch-mismatch`, `ledger-missing`, `ledger-shape`, `ledger-batch-open` with no session, `manifest-missing`, `previous-results-missing`, `set-not-frozen`, `cycle-set-changed`, `cycle-set-shape`, `cycle-set-names-command`, `cycle-set-overlap`, `cycle-fixture-changed`, `fixture-missing`, `heldout-set-changed`, `heldout-set-shape`, `hash-mismatch`, `brief-changed`, `driver-changed` and `changed-after-first-batch` when not a fix of a defect (row A), `heldout-freeze-mismatch`, `iteration-order`, `pair-already-used`, `repeat-not-allowed`, `reading-date`, `price-reading-missing`, `rate-reading-missing`, `price-reading-model`, `retry-reading-invalid`, `readings-changed`, `ceiling-changed`, `review-missing`, `review-open-findings`, `review-stale`, `credential-route`, `frozen-path-touched`, `development-not-confirmed` for a cause other than the S080-D17 variant, `confirmation-versions`, `lab-inside-repository`, `harness-skill-differs`, `harness-skill-not-packaged`, `plugin-launch-missing`, `plugin-provenance`, `plugin-unverified`, `toolchain-mismatch`, `codex-version-unverified`, `host-version`, `opencode-version-unchecked`, `js-parser-unusable`, `static-checks-failed`, `dry-run-missing`, `dry-run-stale`, `host-not-ready`, `no-retry`. `codex-cap`, `session-cap`, `iteration-cap` and `two-voided-batches` are not in this row; they have the rows named above |

An uncaught exception of `brief`, `check-set` or `discard-set` is not a refusal code. Until it is explained no author session
starts and no answer is submitted again; if it is not cleared, rule 7 of S080-D7 applies.

Codes added after 711ac7d0 and placed by S080-D18: `cleanup-failed`, `probe-differs`, `reading-source`,
`price-reading-implausible`, `rate-reading-implausible`, `author-round-order`. Placed on 2026-12-23 by the tech lead agent (Claude
Fable 5.2) against 6f9caa70: `discard-not-allowed`, `lab-dir-not-default`, `release-condition-missing`, the codes of the
development and H80 sets under `brief` and `check-set`, and the refusals after a batch ran. `heldout-overlaps-skill`,
`plugin-dir-required` and `measured-evidence-exists` belong to the cycle 1 command only and have no row. The T020 pull request
repeats the comparison with its final code; a code that this list does not place blocks the freeze.

**Reason.** Nothing was measured when a launcher refuses, so the state is "blocked" with the cause named, which is one of the end
states that the owner's instruction lists. The delegation record is also the authority for closing HAR.3 and moving issues. A
closure cannot rest on a record whose bytes changed.

**Alternatives discarded.** Leaving these stops under rule 7 (HAR.3 open with no reopen condition). Treating a C0 failure as case A (it
is not a defect). T012 "not shipped" (an authority problem is not a statement about the skill). Voiding batches that ran before the
change.

**Risk.** The launcher does not see an owner instruction written in another file. The orchestrator stops by hand on any new owner
instruction. This is a limit of the check.

**How to undo it.** Before the first T021 session, a dated note; rule 7 then applies again. Afterwards a later dated owner record
supersedes the state.

**What forces a review.** A refusal that this list does not place in one row; a change of the delegation record on `develop`; an owner
instruction about cycle 2 stops before T021 starts.

**Evidence.** Delegation record, section 2 (end states) and section 3 (closing and moving issues); C0 and S080-D7; the closure order,
"Rules for every step" and Step 5; `check_delegation` in the T020 branch.

**What the second agent changed.** The exception first covered only a change of the quoted authorization to close and move issues; it
now covers any change of the record (rule 9). Row E gained the failed hand check, because no row had T021 ticked and T022 blocked by
C0. Rule 10 stops row K from being a way out of cycle 2, and the code list was added. On 2026-12-23 a second agent amended the
completed list: the cap and void codes have a T023 row, `git-failed` is not a code of `brief` or `check-set`, the `verify-results`
list is complete, and an uncaught exception of the author commands is named. S080-D20 changed rows B and D the same day.

## S080-D14: the one repeat of a voided batch

**Question.** How is the one repeat that C7 allows named, and when may it start?

**Decision as applied.** The authorization record of the repeat is `evidence/dev/authorizations/<host>-it<k>-repeat.json`, a
full record
with the same schema, the iteration number k and `repeatOf` set to the path of `<host>-it<k>.json`. In every other record
`repeatOf` is null. The launcher starts it only if, in the ledger at the authorization commit:

1. for that host and that pair there is exactly one batch, the original, with status "voided" (ended by a declared limit with no
   scored prompt);
2. that batch is the most recent batch of that host; otherwise it refuses with `repeat-not-allowed`;
3. the `hosts` entry (model, version, credential route) and the toolchain of the repeat equal those of the original.

The repeat runs all 20 prompts. Its sessions count against the session cap, and it takes no new iteration number. C0 to C8 apply to
it, a dry run of the same day included. There is no second repeat: a voided repeat makes two voids in a row (case C). A T023
batch has no repeat.

If conditions 2 and 3 are not implemented before the T020 freeze, the repeat is not used: a voided batch is followed by the next
iteration or by case C.

**Reason.** Distinct names let the chain check of S080-D9 tell the two records apart. "Nothing scored" is the state that the driver
wrote and not a judgement made after seeing data.

**Alternatives discarded.** Reusing the first path (overwrites history). A free counter (allows more than one repeat). Counting the
repeat as an iteration (a provider limit would cost a real one). A repeat after a few scored prompts (selection after seeing
scores).

**Risk.** A repeat started while the limit still holds is voided again and ends T021 as case C.

**How to undo it.** Before the T020 freeze, a dated note. Afterwards the launcher is fixed, but nobody has to use the repeat.

**What forces a review.** A void whose cause is not a declared limit; a need to repeat on another host version; a path to a second
repeat.

**Evidence.** C5 and C7. T020 branch at 711ac7d0, a commit that is not on `develop` at this date (the T020 pull request re-checks these statements): `AUTHORIZATION`, `parse_authorization`, `check_repeats` and `check_caps` implement
the name, `repeatOf`, condition 1 and the counts. Conditions 2 and 3 are not implemented there: `check_repeats` compares only the
batches of the same pair, and `check_caps` skips the iteration order for a repeat.

**What the second agent changed.** Conditions 2 and 3. As implemented, a repeat could run after a later iteration had been scored on
another pair, which is a choice made after seeing data, and a second void would then not be the second in a row.

## S080-D15: no batch starts on a changed delegation record

**Question.** S080-D9 mentioned a dated note after a change of the delegation record. How does the launcher accept it?

**Decision as applied.** It does not. `delegation.changeNote` is null in every authorization record. If the delegation record at the
authorization commit or on `origin/develop` differs from its blob at X, the launcher refuses with `delegation-changed`, for old and
new authorizations alike, and it checks this before `delegation-mismatch`, so that the code names the cause. Only restoring the
bytes at X on `develop`, by a reviewed pull request, clears it. T020 removes the note path, or leaves it unreachable with a refusal
test, before its freeze. A change that stays ends the batches of this launcher, and rule 9 of S080-D7 applies.

**Reason.** The caps, routes and budget of the launcher are constants taken from the owner's words, and a frozen launcher cannot follow
a change of them. The closure order already forbids editing the record after it merges, so a change is either an owner act or a
mistake of an agent, and neither is settled by a note that agents write, review and merge.

**Alternatives discarded.** Accepting any change with a note (the T020 code as first written). Accepting a note if the quoted lines are
unchanged (the first decision): the headings, the preamble and section 6 also limit the delegation, and moving a quoted line
between sections would pass. A field in the note that says "authorizations unchanged" (the launcher cannot check it).

**Risk.** A correction of a typing error blocks every batch until it is reverted.

**How to undo it.** Before the T020 freeze, a dated note. Afterwards the launcher is fixed; restore the bytes at X.

**What forces a review.** The delegation record is edited on `develop`; the owner gives a new instruction for this plan.

**Evidence.** C0 and S080-D9 item 1; the closure order, "Rules for every step"; delegation record, sections 1 to 6; T020 branch at
711ac7d0, a commit that is not on `develop` at this date (the T020 pull request re-checks these statements): `check_delegation` (equal bytes at X, at the authorization commit and on `develop` pass) and `check_change_note` (to be
removed).

**What the second agent changed.** The first decision kept the note path and added a hash of the quoted lines. The second agent's
option, no acceptance path, replaces it. The transcription added the order of the two refusals, because a changed record would
otherwise show as `delegation-mismatch`, which S080-D13 places in another row.

The order of the two refusals confirmed as written by the tech lead agent (Claude Fable 5.2) on 2026-12-23. A second agent checked
it the same day and it stands.

## S080-D16: one fixed line per read subcommand in the author brief

**Question.** The help text of a read subcommand gives usage and arguments, and not what the command answers. Does the fixed part of
the T022 brief get one line per command that says it?

**Decision as applied.** No. The author brief, the validator, `cycle2-manifest.json` and S080-D4 item 2 stay as they are, and no
`description=` is added to the read subparsers. The tech lead agent had decided to add one fixed line per command, written as a
statement, with a check that rejects a prompt that repeats five words in a row from a line. That decision named its own fallback if
the second agent found a cue toward the skill in any line: no lines, and no rewording round. The second agent found cues, so the
fallback applies. The recorded limit of S080-D4 gains the sentence on slot fit.

**Reason.** The lines for `compare`, `inspect`, `evaluation-summary`, `evidence` and `capabilities` carry words of the skill's own line
for that command that the help text does not give (`compare`: "fields", "of the same kind"; `inspect`: "identity", "limits"). A brief
without the lines biases T023 toward a false "not shipped", which is reversible. A brief with them biases it toward a false pass.

**Alternatives discarded.** The fixed lines (refuted). A `description=` on the subparsers (changes the CLI source digest and puts the
text in front of the T021 skill iterations). Another wording of the lines (an accurate one keeps the same cues).

**Risk.** An author can misread what a command answers, and a correct choice by a host is then scored as a miss. The set is spent all
the same.

**How to undo it.** Before the first T021 session, a dated note and a new check by a second agent. Afterwards the brief is frozen, and
a new brief is an owner decision (S080-D7 row E).

**What forces a review.** A change of the read subparsers or of their help before the T020 freeze; an owner instruction before T021.

**Evidence.** Read on 2026-12-22 in the T020 branch, not on `develop` at this date: `evidence/t022-author-brief.md`, the section "Which
command answers which request" of the harness `SKILL.md`, and the read subparsers of `agent_braid/harness_cli.py`, which have `help=`
and no `description=`. The second agent counted 0 shared five-word runs between the lines and the skill, so the overlap check
would not have found the cues.

**What the second agent changed.** It refuted the decision, and the fallback replaces it.

Texts changed: S080-D4 (recorded limit).

## S080-D17: a cleanup-failed marker on a confirmation batch

**Question.** The launcher writes the cleanup-failed marker after the ledger is closed, so the ledger of such a batch still shows exit 0
and a clean teardown. Does that batch count for the confirmation of T021?

**Decision as applied.** No. A development batch whose record has a marker is not a passing batch. T021 is then not finished on that
pair for that host, T022 does not start, and the probe and the measured run are refused with `development-not-confirmed` while the
host has no other passing batch on the pair. The marker of a batch that did not pass stops only its own record. No marker is ever
cleared to make a batch count. The full text is in S080-D12 items 4 and 5. T020 adds the check to the confirmation filter of
`check_t023` before its freeze, with a refusal test for the probe and for the measured run, a mutation control, and a test that a
marker on a failing batch changes nothing. The driver hash in `cycle2-manifest.json` is regenerated.

If this is seen only after T022 has frozen a set, because the launcher refuses the probe or the measured run with
`development-not-confirmed` or because the marker is found by hand, the stop is the S080-D17 variant of row J in S080-D7. The same
holds when the batch that the T021 confirmation record counts as passing fails for another reason of S080-D12 items 4 and 5
(ledger exit not 0, teardown not clean, lab directory lost or on another machine). If it is found by hand, no probe authorization
is written and the T023 line reads "blocked (T021 confirmation not valid)". T021 is unticked with the dated line "confirmation not
valid: `<cause>` on `<record>`", for a marker "confirmation not valid: cleanup-failed marker on `<record>`", and the skill is not
counted as frozen. T022 stays ticked because it ran to its end, with the dated line "set unspent and unused; not the set of any
later T023". When the launcher refused, T023 is unticked, "blocked (launcher condition `<id>`, refusal `development-not-confirmed`)"; when the cause was found by hand, "blocked (T021 confirmation not valid)". Nothing is recorded for
T012; T013 and T015 stay unticked; T018 stays ticked. The stop record names the batch record and the cause, says that the T021
confirmation record was wrong for that host, says that the set is unspent and unused and, if the probe exited 0, that its prompt
has run once per host, and gives as the reason under rule 10 that C7 allows no second batch on the pair and that a marker is never
removed. If the T021 issue was already closed, the next scoped audit of #23 shows a `set_state` from closed to open for
SPEC-080/T021; in this variant it is expected, the stop record names it, and no other reopen is. SPEC-080 moves whole to Deferred
(rule 5). The reopen condition is an owner decision on a new pair and a new T022, and nothing else.

**Confirmed with a change, 2026-12-23**, by the tech lead agent under the owner's delegation of 2026-12-22 (model: Claude Fable
5.2). The addition of 2026-12-22 sent this case to row J with its cells unchanged, which left T021 ticked while this decision says
that T021 is not finished on that pair. The T021 and T022 cells of row J, rules 2 and 6 of S080-D7 and the S080-D13 list now carry
the variant. A second agent checked this text on 2026-12-23 and amended it: the variant covers every reason for which a counted
batch is not a passing batch, the owner-only reopen stays for every uncleared cause of the code, a marker found by hand has the
same state, and the reopen of the T021 issue is named.

**Reason.** S1 already fails a probe or a measured run that has a marker. The same fault cannot disqualify a probe and leave the batch
that opens T023 valid. This raises a criterion and lowers none.

**Alternatives discarded.** Leaving the marker without effect on the confirmation. Letting T023 start once someone records that the
leftover is gone (a judgement made after a passing score). Writing exit 6 into the closed ledger. Refusing every later batch on the
machine while any marker exists (wider than needed).

**Risk.** A harmless leftover costs the pair, because C7 allows no second batch on it, and a new pair sends every host back. The
cleanup looks for any process whose command line holds the work root, so an editor opened there also produces a marker. If the
marker is seen only at the probe, the set is already frozen and one author session is lost with it: the stop is the S080-D17
variant of row J, the set is never used and cycle 2 is parked until the owner decides on a new pair and a new T022. The hand check
before T022 (S080-D12 item 5) is the only guard against that loss.

**How to undo it.** Before the T020 freeze, a dated note. Afterwards only a dated owner record; the driver cannot change (C9).

**What forces a review.** A marker on a passing batch (its cause is recorded first); a change of the launcher's cleanup; an owner
instruction before T021.

**Evidence.** T020 branch at afa92496, a commit that is not on `develop` at this date: the `cleanup` trap of
`scripts/spec080_cycle2_run.sh`; `check_cleanup_markers`, `ended_clean` and `check_t023` in `scripts/spec080_cycle2.py`, of which the
last two read ledger fields only. The new check is not implemented there.

**What the second agent changed.** The second sentence of S080-D12 item 4 names the marker, because at a cap such a batch would
otherwise lead to row D and "not shipped". The text says that the check before T022 is by hand, and that a batch whose lab
directory is lost does not count. A later review of the same day added a stop record and a reopen condition under Risk; the tech
lead agent changed and confirmed them on 2026-12-23 (see "Decision as applied"). The second agent checked and amended that text on
2026-12-23.

Texts changed: S080-D2 (confirmation), S080-D3 (table), S080-D7 (row J, rules 2 and 6), S080-D12 (items 4 and 5), S080-D13 (list).

## S080-D18: rows of six refusal codes

**Question.** Six refusal codes were added to the T020 branch after the list of S080-D13 was written. Which row has each one?

**Decision as applied.** The rows are those of the S080-D13 list and of rule 11 of S080-D7, which are the only copy. One change of
code goes with them, in T020 before its freeze: when the probe has a cleanup-failed marker, the measured run is refused with
`probe-not-clean` and not with `cleanup-failed`, so that `cleanup-failed` always means the batch's own record. It has a test, a
mutation control and a regenerated driver hash.

**Reason.** The marker check runs before the T023 check. A probe whose cleanup failed after its sessions would therefore refuse the
measured run with `cleanup-failed`, which the list sent to row J with the set unspent, against S080-D5. The reading codes mean that
the budget cannot be computed, not that it is used up, so "blocked on the Codex cap" would name a wrong cause.

**Alternatives discarded.** Leaving `cleanup-failed` under "every other code" (set wrongly unspent). Sending every `cleanup-failed` to
row G (with no session nothing was measured). Sending the reading codes to row B, or to row E while the brief is filled.

**Risk.** Rule 10 lets agents clear a reading fault with a new reading; that no number is fitted is a hand rule. After the first batch
a reading can hardly be replaced, so such a fault can park cycle 2. Not checked: every other refusal code against the list.

**How to undo it.** Before the first T021 session, a dated note, and the code change is reverted with its driver hash. Afterwards a
later dated owner record supersedes a state.

**What forces a review.** A refusal code that the list does not place in exactly one row; a probe that ends with a marker; a reading
fault after the first batch; a difference found by the check of the T020 pull request.

**Evidence.** T020 branch at afa92496, a commit that is not on `develop` at this date, `scripts/spec080_cycle2.py`: the order of
`CHECKS`, `check_cleanup_markers`, `check_t023`, `read_reading`, `budget_state`, `make_brief` and `record_author_round`. The six codes
are absent at 711ac7d0. The code change is not implemented there.

**What the second agent changed.** In doubt whether a session of the probe started, row G applies. The refusals of `brief` and
`check-set` got one state of their own, because no row covered them and rule 1 would have named a money limit. An author session whose
answer is refused for order stays on record.

Texts changed: S080-D7 (rule 11), S080-D12 (item 5), S080-D13 (list).

## S080-D19: a recorded discard before a second author session

**Question.** The second author session can open after an accepted set of the first one, with no record of why. Is that allowed?

**Decision as applied.** No. A second session follows an accepted set only after a recorded discard, for one of three causes that are
not read from the prompts. S080-D4 items 7, 9 and 10 hold the only full text. T020 implements this before its freeze, each point with a
test and a mutation control, and regenerates the driver hash:

1. `discard-set` writes the ledger line only for the accepted answer of the last session, once, for a listed cause and with the hash
   of the returned bytes; otherwise it refuses with `discard-not-allowed`. It also refuses when `evidence/t022.json` exists or the
   manifest names a held-out set.
2. `check-set` refuses with `author-round-order` a round of a discarded session, and a second session after an accepted set that was
   not discarded. For an accepted set it adds `setSha256`, the SHA-256 of the set file bytes, to the ledger line, whether or not the
   file is written.
3. For the probe and the measured run, the launcher refuses with `heldout-freeze-mismatch` unless the freeze names an accepted,
   undiscarded session (`authorSession`), its answer hash (`returnedSha256`) equals the ledger, and `setSha256` in the ledger equals the
   hash of the frozen set.

**Reason.** A choice between two accepted sets by someone who knows the skill is a selection on the instrument. Causes that do not
depend on the prompts, a hash of the exact answer and a freeze that cannot name a discarded session leave no such choice in the
committed record.

**Alternatives discarded.** No rule (an unrecorded second draw). No discard at all (a set from a session shown to have had tools
could not be replaced). A free-text reason (admits reasons read from the prompts). A discard for a breach of item 8 (a choice made
after seeing behaviour; it goes to the owner).

**Risk.** Whether the person or agent who decides read the set cannot be verified. An author session that was never submitted is
invisible (recorded limit in S080-D4). A freeze record without the new fields refuses T023, set unspent, until it is completed
before the probe authorization exists.

**How to undo it.** Before the T020 freeze, a dated note. Afterwards the driver cannot change (C9). A recorded discard is never undone.

**What forces a review.** A cause that is not on the list; a way to get two accepted sets without a discard line; an owner instruction
before the author session.

**Evidence.** T020 branch at afa92496, a commit that is not on `develop` at this date, `scripts/spec080_cycle2.py`:
`record_author_round` lets a second session start once the first has any line; the `check-set` branch of `command`; `check_hashes`
compares only the digests of the freeze. None of points 1 to 3 is implemented there.

**What the second agent changed.** The frozen set file is tied to the accepted answer by `setSha256`. `discard-set` refuses after a
freeze. An unverified property is no longer a cause, and a cause that holds leaves no choice. The order of the second session and the
limit on unseen sessions are stated.

Texts changed: S080-D4 (items 7, 9 and 10, recorded limits, undo). S080-D4 item 10, `record-defect`, narrowed on 2026-12-23 by the
tech lead agent (Claude Fable 5.2); code unchanged. A second agent checked it the same day and it stands.

## S080-D20: the per-turn Codex stop and its declared limit

**Question.** The per-turn stop of S080-D2 prices the next turn at the planned price fixed at the start of the batch. Is that
enough, and what does the ceiling not bound?

**Decision as applied** (2026-12-23). S080-D2 stands, with three additions for `MeteredSession._turn`, made before the T020 freeze,
each with a test and a mutation control, and with a regenerated driver hash.

1. Before each Codex turn the price of that turn is the planned price raised by the batch so far. A first turn: the higher of
   p_first and the highest usage-based first-turn charge of this batch. A retry: the higher of p_retry multiplied by (that first
   price / p_first) and the highest usage-based retry charge of this batch. The limit of the batch (D in T021, C in T023) is the one
   fixed at its start.
2. A turn with no usable usage is charged at the price of item 1. The host stops before its next turn when the batch holds one Codex
   turn that timed out without usage, or two Codex turns without usage, in a row or not. The turn that causes the stop is kept and
   scored. The ledger turn of a turn that timed out without usage records `timedOut: true`.
3. Both stops are the existing budget stop: `status: incomplete` with `cause: budget-stop` in the ledger host line, `status: budget-stop`
   in the host evidence file, exit 8. No refusal code and no status is added.

**Declared limit.** The ceiling C bounds the accounted total at the start of each turn. It does not bound the invoice. Unbounded after
this decision: the cost of the one turn that is running, up to the turn timeout; the real cost of at most two usage-less turns per
batch, of which at most one timed out; the difference between list prices and the invoice. The distance between C and EUR 10 is
10 x rate - min(9, 9.7 x rate) USD: USD 1.50 at a rate of 1.05, USD 2.00 at 1.10, and 3 % of EUR 10 when the rate is below 0.9278. It
covers the expected case of at most one runaway turn in the cycle at a rate of 1.05 or more. It does not cover one runaway turn per
batch, and in the 3 % regime it covers none. The cost of a runaway turn is an estimate that nobody measured. A hard bound exists only
as a provider-side limit, which is the owner's act and which no agent asserts.

The count of item 2 is per batch. Over the cycle (up to six Codex batches) up to six timed-out turns of unknown cost can be charged at
the planned price; the distance covers one, probably two at a rate of 1.05 or more, and none in the 3 % regime. No cycle-wide stop is
added because it would have no end-state row. After any Codex turn with `timedOut` true the lead tells the owner the count before the
next Codex authorization is written.

**End states.** A stop inside a T021 batch: the batch is incomplete, it is not a passing batch and it uses one Codex iteration. A
later Codex batch that does not fit is refused `codex-cap` (S080-D13 row B, S080-D7 case B). If Codex is refused `iteration-cap` or
`session-cap` and at least one Codex batch counted against that cap has `cause: budget-stop` in its ledger host line, the refusal is
read in S080-D13 row B (S080-D7 case B, "blocked on the Codex cap"), unless a condition of row C holds; never row D and never T012
"not shipped". The stop record names the batch and says whether the stop was for the limit or for a turn without usage. A stop inside the probe: exit 8,
"inconclusive (probe finding)"; a later measured run is refused `probe-not-clean` (S080-D13 row G). A stop inside the measured run:
S080-D7 case G, class "inconclusive" (S080-D5); the batch has run and there is no refusal. Prices raised by probe turns that leave the
reserve short: `codex-cap` at the measured run after a probe that exited 0 (S080-D13 row J, set unspent), as before.

**Reason.** S080-D2 already raises p_first to the highest accounted turn after each batch; item 1 applies it per turn. The
two-in-a-row check let usage-less turns alternate with normal ones without a stop. A timed-out turn is the one case whose real cost
can be many times the planned price. The EUR 10 limit is the owner's hard limit, so it outranks the reliability cost of item 2.

**Alternatives discarded.** Recording the residual with no code change. Stopping after any single usage-less turn. Tolerating one
timeout in the measured run. A surcharge price for a timed-out turn. Recomputing D inside a batch. A ledger-wide count of usage-less
turns, which would need a new refusal row.

**Risk.** One Codex timeout without usage in the measured run ends T023 in case G, "inconclusive", with the set spent. In T021 it leaves
the batch incomplete and uses one of three Codex iterations. One Codex probe turn that times out without usage and is followed by a
retry ends the probe with exit 8: T023 ends "inconclusive (probe finding)", the set is spent and T012 is "not shipped" (S080-D7 case
G). Before this decision that probe exited 0. A usage-less retry is charged at the scaled price of item 1, which raises p_retry and R
for later batches (S080-D13 rows F and J).

**How to undo it.** Before the freeze, revert the change and supersede this decision with a dated line. After the freeze the driver
hash is fixed (C9).

**What forces a review.** Any Codex turn of T021 that times out or reports no usage, read before T022 and before the probe; a rate
reading below 0.9278 USD per EUR; a provider-side limit set or declined by the owner; a turn timeout other than 300 s.

**Evidence.** `scripts/spec080_cycle2.py` (`MeteredSession._turn`, `budget_state`, `codex_cost`); S080-D2, S080-D5, S080-D7 and S080-D13
of this record; delegation record, EUR 10 in total for Codex.

**What the second agent changed.** Items 1 to 3 and the code stand. A Codex cap reached after a `budget-stop` batch got a row (B, never
D), because one timeout can now lead to it with money left. The probe case and the raised p_retry were added to the risk, and the
count over the whole cycle to the declared limit.

Texts changed: S080-D1 (T020 scope), S080-D2 (stop rule), S080-D3 (table), S080-D7 (rows B and D), S080-D13 (rows B and D).

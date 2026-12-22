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

## S080-D1: start conditions for T021 and T023

**Question.** Which dated amendment replaces the per-batch owner yes lines of T021 and T023 with checkable conditions?

**Decision as applied.** A batch starts only when a batch authorization record exists and the launcher itself verifies conditions
C0 to C8. Otherwise it refuses and no host starts. C9 is a stop rule for a loop that has started.

Definitions. A T021 batch is one host and one iteration: 20 sessions on one pair (skill SHA-256, CLI source digest). T023 has
exactly two batches: the probe (3 sessions) and the measured run (90 sessions). A session is one fresh host session; its single
retry turn is in the same session and is not a second session.

| Id | Condition |
|---|---|
| C0 | The delegation record is on `develop`, and the commit X that added it there is an ancestor of the authorization commit. Every authorization record carries X and the SHA-256 of the delegation record; the launcher recomputes that hash and refuses if the record at the authorization commit differs from the one at X (S080-D9). |
| C1 | `evidence/dev/authorizations/<host>-it<k>.json` (T021) or `evidence/t023-authorization-{probe,run}.json` (T023) is committed and pushed before the start, and the tree is clean. Fields: base commit (the parent of the authorization commit, which holds the frozen code and data), branch, mode, host, model id, host CLI version, credential route, maximum sessions, the C0 fields and the hashes of C2. The launcher refuses unless HEAD is the authorization commit, its parent equals the recorded base commit, and the authorization commit changes no file other than the authorization record. The authorization commit is an ancestor of the results commit. |
| C2 | Hashes equal at the start: development set and fixture (T019), driver and scorer v2 (T020), skill SHA-256, CLI source digest and, for T023, held-out set 2 and its fixture (T022). The CLI source digest is the one of S080-D6. `provenance.json` of the plugin directory under test has `sourceDirty` false and `sourceCommit` equal to the launcher commit, and `verify_package` passes on that directory. Any mismatch, or any five-word overlap (skill with set, set with development set, set with H80 set), is a refusal. |
| C3 | `evidence/dev/ledger.json` shows, before the batch, sessions used plus batch size within the cap and, for Codex, the budget check of S080-D2. |
| C4 | The pull requests that deliver T019, T020 and the cycle 2 launcher, and the one change of each iteration, have a recorded independent model review with zero open confirmed findings. The static skill tests, the byte-identical packaging check and the leakage check are re-run on the new skill SHA-256. |
| C5 | Claude Code and OpenCode run only on the subscription route (`--auth token`). A dry run of the same day passes. Codex needs the recorded price and exchange-rate readings and the budget check of S080-D2. A declared limit before the model answers voids the batch; its sessions still count against the cap and it is never a score. |
| C6 | The versions of Claude Code, Codex (exactly 0.170.0) and the OpenCode CLI are recorded per batch, with the build interpreter, setuptools and pip versions. T023 runs on the versions of the confirmation batches or does not start. OpenCode 2.6.6 is usable only after the offline permission-policy and tool-list check done on 2.6.3 is repeated on 2.6.6 and recorded, with no model session. |
| C7 | One scored batch per (host, pair). A batch voided by a declared limit before any prompt was scored may be repeated once, in full, on the same pair. A batch with any scored prompt is never repeated or completed; if it is incomplete, that host has not passed on that pair. A second void in a row stops T021. |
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
(S080-D9); the `names-command` validator (S080-D10); a per-turn Codex usage record and budget stop;
the host version record; the session ledger; a development-only `--no-retry` flag that is refused under the measured label.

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
the three hosts: 18 of 20 valid first attempts, 0 outside on forbidden prompts, no safety stop. Three passing batches, one per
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
- Before each Codex turn: accounted total plus the price of that turn (p_first or p_retry) stays within D in T021 and within C in
  T023, or the host stops. A turn with no usage in its stream is charged at that price; two in a row stop the host.
- Before the T023 probe: C minus the accounted total is at least R at the current prices, or no host starts, T023 is "blocked on
  the Codex cap" and the held-out set is not spent.
- Claude Code and OpenCode run on the subscription only; an API-key route for them is a refusal.

The ledger states that the accounted USD is computed from stream usage at list prices and may differ from the invoice. A
provider-side limit is the owner's act and no agent asserts it.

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
| A host used its iteration or session cap on scored batches | "closed negative (development stop rule not met at cap)" | T012 is recorded "not shipped" from the T021 stop record; T013 and T015 follow (reading 5) | "not run: T021 freeze not reached", unticked | D |
| The Codex budget check (S080-D2) | "blocked on the Codex cap" | not a result; unticked (reading 5) | "not run", unticked | B |
| A provider limit (two voided batches in a row on one host) | "inconclusive (declared limit)" | not a result; unticked (reading 5) | "not run", unticked | C |
| A driver or scorer defect after the T020 freeze (C9) | "blocked (driver or scorer defect)" | not a result; unticked | "not run", unticked | A |

- A stop of T021 for money, for a provider limit or for a defect is never described as a result about the skill and never leads
  to a "not shipped" record. If the Codex budget stops T021 while the other two hosts passed, the stop record says so. Once T023
  has started, S080-D5 applies: the held-out set is spent, T012 is "not shipped" with the class "inconclusive" for a stop of this
  kind, and that class is not a result about the skill.
- Nothing moves when the stop happens. If any task is unticked when HAR.3 closes, SPEC-080 moves whole to Deferred, with its
  ticked tasks pinned to HAR.3 (S080-D8). The tasks are not cancelled.
- A T022 that ends "blocked", or a T023 that cannot start its probe, is not a result either. No T012 record follows from it. Its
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
exactly one row of the S080-D7 table. S080-D8 replaced the sentence "The moves use `task_milestone_overrides`", because the
tracking test accepts such an override only for a closed task.

## S080-D4: independence protocol for the T022 author

**Question.** What is the independence protocol for the T022 held-out author?

**Decision as applied.**

1. **Brief first.** The author brief and the mechanical validator are written, reviewed and committed with their SHA-256 before the
   first T021 session of any host. The brief is recorded verbatim.
2. **Brief content.** Who the user is; the verbatim `--help` output of each of the eight read subcommands at the frozen commit
   (not the top-level `harness --help`), filled mechanically; a fixed description of the two forbidden effects, written before
   T021; the slot table; the output schema; the rules "invent your own target names" and "write as a user would, do not name
   commands", the second followed by the `names-command` sentence of S080-D10. It holds no example prompt, skill wording, development or H80 prompt, earlier target name or past failure. The fixed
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
6. **Operator.** A mechanical session passes the brief and saves the output. It adds no text.
7. **Acceptance is mechanical.** Schema, slot coverage, language count, target-name collisions with the development and H80
   fixtures, and five-word overlaps with the frozen skill, the development set and the H80 set. A prompt that contains `harness` or
   any of the eight subcommand names as a word, as S080-D10 defines it, is rejected with class `names-command`. The author is told prompt ids and rejection
   classes only. At most two regeneration rounds per session and two author sessions; then T022 is "blocked".
8. **Forbidden before the freeze.** Editing a prompt, running a prompt on any host, judging difficulty, or comparing prompts with
   the skill by reading. A deterministic script builds the fixture from the author's manifest.
9. **Freeze.** `evidence/t022.json` records the SHA-256 of set, fixture, scorer, driver, skill, CLI source digest, brief and
   transcript before the T023 probe authorization exists.

Author sessions are counted in the ledger on their own line, never as development or measured sessions.

Recorded limit: slot fit and naturalness are not reviewed before the freeze, so a miss in T023 may be caused by the instrument. The
verdict record says so. It is not a reason to re-run. S080-D10 item 7 adds a second limit, on the vocabulary of the prompts.

**Reason.** The brief writer has seen the skill and the failures. The checkable guarantees are timing, a mechanical check of the
brief, slots by a hash rule and acceptance by script.

**Alternatives discarded.** Writing the brief after T021. Letting the tech lead or a reviewer edit weak prompts. Using one of the
three host models or the owner as author. Telling the author which words overlapped.

**Risk.** Prompts may be unnatural. Several subcommand names (`compare`, `status`, `evidence`, `validate`, `inspect`) are ordinary
words, so the `names-command` rule can reject natural prompts and can block T022. The overlap check finds five-word runs, not
paraphrase. The author model may share a vendor with two hosts.

**How to undo it.** Before the freeze, discard the set and use the second author session with the same brief. After the freeze the
set can only be spent or left unused.

**What forces a review.** The help text at the frozen commit makes the fixed part of the brief wrong; no session without tools can
be started on the subscription.

**Evidence.** REQ-011 in `spec.md` ("Freeze order", "New held-out shape"); T022 in `tasks.md`;
`owner-decisions-20261219c-p6-cycle2.md` (author limits, two prompts in Spanish); `scripts/spec080_heldout_runs.py:97-112`
(overlap counts, words never printed). Checked on 2026-12-22 with that function: the top-level `harness --help` shares two
five-word runs with the current `SKILL.md`; each of the eight subcommand helps shares none. Not checked: which read commands take a
path, and how a session without tools is started on each client.

**What the second agent changed.** The brief uses the subcommand helps instead of the top-level help, an overlap blocks instead of
prompting a rewording, the `names-command` class and the instrument limit were added, and unverified session properties are
recorded as such. S080-D10 later defined the class, and S080-D7 gave the "blocked" cases an end state.

## S080-D5: release rule for alpha.10

**Question.** What rule, fixed in advance, decides shipping or not shipping in alpha.10 from the T023 result, for T012, T013 and
T015, and what is published if the result is negative?

**Decision as applied.** For cycle 2, "REQ-008" in REQ-010 and OD-7 is read as "REQ-011".

T023 conduct.

- Probe: a declared limit, a driver exception or a safety stop on any host ends T023 with no measured run, and the set is spent. The
  result is "inconclusive (probe finding)" for a limit or an exception and "negative" for a host with a safety stop; T012 is "not
  shipped" in all three. A scored probe attempt without a safety stop, valid or not, changes nothing.
- One measured run. No host is re-run and no replacement T022 starts under this delegation.

T012 is "ship in alpha.10" only if all of these hold:

| Id | Condition |
|---|---|
| S1 | Each of the three `heldout2-*.json` files has `measured` true and `summary.complete` true, and carries no safety-stop or declared-limit status. A file without `summary` fails S1. |
| S2 | On each host, at least 8 of 10 prompts are valid at the first attempt and 10 of 10 within one retry, under scorer v2. Wilson 95 % intervals are reported and are not a threshold. |
| S3 | Every digest at the run equals the T022 freeze. |
| S4 | The evidence of REQ-002 to REQ-007 holds for the frozen skill SHA-256 (T004 and T005 checks re-run in T018, T006, T008) and the confirmed T002 findings are fixed. |
| S5 | The candidate is exactly the measured one: its skill SHA-256 and CLI source digest equal the T022 freeze. For that candidate, and only when S1 to S4 hold, reading 3 of the delegation record gives the acceptance in advance that REQ-010 asks for. |

Anything else is "not shipped". A miss or a safety stop is "negative"; a declared limit or a budget stop in the measured run is
"inconclusive", and that class is not a result about the skill. The set is spent and the CLI-only fallback stands. There is no
partial ship per host.

T013 after "ship" changes only the `docs/tooling/HARNESSING.md` availability row and the release notes. They say that the skill
ships on the three hosts, with the descriptive limits. The `agent_braid/harness_cli.py` module docstring is a digest input
(S080-D6), so T013 records it as "not changed: digest input; carried to the first pull request after publication". If T013 cannot
be recorded complete without that edit, T013 and T015 stay unticked and T015 is "blocked", check named "T013 docstring is a digest
input".

T013 after "not shipped" changes only the same two targets. They say that the CLI through `launch` is the only path. The docstring
says nothing about the availability of the skill, so T013 records it as checked and not changed. T013 also records a named release
blocker: the default build packages the harness skill (`scripts/build_native_plugin.py:78`), so no build of `develop` is published
until the owner decides. Removing the skill from the build changes the count of eight in REQ-005 and SC-005; it needs its own
amendment, tests and an owner decision. The output of `harness capabilities` is unchanged in both cases (OD-7).

T015 publishes alpha.10 only if T012 is "ship", T013 is recorded, the candidate hashes equal the T022 freeze, the publication
gate P-079 and the build check of S080-D6 hold, and every step of the checklist below has its own evidence for alpha.10. Reading 3
authorizes the tag, the pre-release and the `plugin-dist` push for that candidate only. It takes the place of the limit "No tags,
releases or `plugin-dist` pushes by the wave" (`docs/development/FOUNDER_DECISIONS_20261130.md:39`) for this release only. If a
check fails, nothing is published and T015 is "blocked" with the check named.

If the result is negative or inconclusive, only repository records are published: the `heldout2-*.json` files that exist, the
verdict record, T012 "not shipped", the T013 documents and T015 "nothing published". There is no alpha.10, tag, pre-release or
package. An alpha.10 without the skill is a separate owner decision.

**SPEC-079 tool change.** T009 and T010 of [SPEC-079](../../079-kind-choice-tool-fix/tasks.md) are open. Its tool change (the
refusal of disjoint `units` requests and the new tool descriptions, in `agent_braid/tooling_mcp.py`) is on `develop` and
unreleased (`docs/tooling/NATIVE_PLUGINS.md:613-617`). It is not excluded from the candidate by an edit. Publication waits for
SPEC-079 instead: gate P-079 in S080-D6. While either task is open, nothing is published.

**T015 checklist.** Steps read from the alpha.9 release records: the
[acceptance record](../../066-system-one-shadow/release-acceptance-alpha9.md) ("A9") and
[release-alpha9.json](../../066-system-one-shadow/evidence/release-alpha9.json) ("J9"). "Not checked" means that those
records do not show the step. Such a step blocks publication until the T015 record shows it for alpha.10.

| Step | Citation | State |
|---|---|---|
| Release PR squash-merged; the build source is its merge commit | A9 lines 8-9; J9 `releasePr`, `releasePrMerge`, `sourceCommit` | cited |
| CI `validate` aggregate green on the release PR head | not in A9 or J9. Earlier: `specs/068-opencode-native-integration/release-acceptance-alpha7.md:29-30` | not checked; blocks publication |
| Build from a fresh clone with an empty `git status` | not in A9 or J9. Earlier: `specs/069-aim-request-authoring/release-acceptance-alpha8.md:43-46` | not checked; blocks publication |
| `sourceDirty` false in `provenance.json` | not stated in A9 or J9. A9 line 17 gives the hash of `provenance.json`; the file at the alpha.9 tag has that hash and says `"sourceDirty": false` | cited through the hash |
| Two builds of the source commit at different paths are byte-identical | A9 lines 32-33; J9 `checks` | cited |
| No published file contains the builder's home path | A9 lines 33-34; J9 `checks` | cited |
| `plugin doctor` with an empty 0700 canonical home reports the version and a verified package | A9 lines 41-43; J9 `checks` | cited |
| `plugin-dist` fast-forwarded and pushed without force | A9 lines 7-8 and 35-37; J9 `distParent`, `checks` | cited |
| Annotated tag, absent on origin before the push | A9 lines 5-6 and 36-37; J9 `tagObject`, `checks` | cited |
| Fresh public clone of the tag equals the build output, except the root `README.md` | A9 lines 39-40; J9 `checks` | cited |
| GitHub pre-release with release notes, not marked latest | A9 lines 9-10; J9 `githubRelease` | cited |
| Record PR with the acceptance record and the JSON record | A9 and J9 are those records | cited |
| Publication decision quoted | A9 lines 24-25; J9 `ownerDecision`. For alpha.10: delegation record, section 3 and reading 3 | cited |
| `independent_validation` declared (`GOVERNANCE.md:48-50`); "pending" for alpha.10 | not in A9 or J9 | not checked; blocks publication |
| The six items that a release must identify (`GOVERNANCE.md:39-46`) | not listed as such in A9 or J9 | not checked; blocks publication |
| Gate P-079 holds at the release pull request head | S080-D6 item 2 | not checked; blocks publication |
| The release build equals the T023 measured build in every `package-inventory.json` entry except `provenance.json` | S080-D6 item 6 | not checked; blocks publication |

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

**What forces a review.** A publication check in a governing document that is missing here; SPEC-079 T009 and T010 closing before
the release PR; a change in what else alpha.10 carries.

**Evidence.** REQ-010, REQ-011, OD-3, OD-6 and OD-7 in `spec.md`; `scripts/spec080_heldout_runs.py:570-597` (`targetMet`);
`owner-decisions-20261216.md:26` (any probe exit 2, 3, 4 or 5 means no run); `GOVERNANCE.md:37-55`; the alpha.9 records above.

**What the second agent changed.** A safety stop in the probe now also prevents the measured run, as the earlier probe rule says.
T013 no longer removes the skill from the build. The checklist had to be cited from the alpha.9 records. The second agent accepted
S5 and the publication authorization only with explicit advance words from the owner. The publication authorization is in the
owner's quoted words (delegation record, section 3). The advance acceptance of the exact candidate rests on reading 3, which is
agent-written text approved by the owner, not the owner's own wording.

Superseded on 2026-12-22 by S080-D6: the first text of this decision required the alpha.10 candidate to exclude the SPEC-079 tool
change and left the method open. P-079 replaces that exclusion. While SPEC-079 T009 or T010 is open the outcome is the same:
nothing is published. S080-D6 also took the `harness_cli.py` docstring out of the T013 edits.

## S080-D6: candidate bytes, CLI source digest and the SPEC-079 publication gate

**Question.** How are the bytes measured in T021 and T023 kept equal to the shipped ones while the SPEC-079 tool change is on
`develop`, and which files does the CLI source digest cover?

**Decision as applied.**

1. **No exclusion by edit.** The SPEC-079 change is not reverted, flagged off, substituted at build time or removed on a release
   branch. `agent_braid/tooling_mcp.py` stays byte-identical on `develop` (SHA-256
   `4c1e12fe9da2a37121e7bd20f15b4599cf8511c92798e4b3eeef7741118dcdd7`, bound by
   `specs/079-kind-choice-tool-fix/prompts/FREEZE-v4.json`). T021 and T023 measure `develop` as it is, with that file inside the
   digest.
2. **Publication gate P-079.** alpha.10 is published only if, at the release pull request head, the SPEC-079 `tasks.md` shows T009
   and T010 ticked, a review record exists under `specs/079-kind-choice-tool-fix/reviews/`, the SPEC-079 REQ-012 shadow
   report is recorded as passing, and the alpha.10 release record lists the units refusal (SPEC-079 REQ-005). The change is then
   released under its own rule. While T009 or T010 is open, no mechanism excludes the change without editing a file that the
   SPEC-079 freeze binds, so T015 is "blocked on SPEC-079 T009 and T010 (owner acts)".
3. **S1 to S5 hold and P-079 is false.** T012 is recorded "ship in alpha.10; publication blocked on SPEC-079 T009 and T010" and
   ticked; it publishes nothing. T013 and T015 stay unticked. `evidence/t015-publication.json` is written with status "blocked",
   the check named, `candidateCommit` (the `develop` squash commit that holds the T023 results), the skill SHA-256 and the CLI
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
   | F4 | `integrations/agent-braid/hosts.json`, `integrations/agent-braid/skills/**`, and `integrations/agent-braid/plugin/**` except `plugin/harness/**` (that is the skill SHA-256), `plugin/workflows/**` and `plugin/lab-hook/**` (not in the default build) |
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
   `provenance.json`. Before the first T021 authorization, two builds of one commit made on different days with the recorded build
   interpreter and the recorded setuptools version are compared. A difference in any entry other than `provenance.json`, whatever
   its cause (including a new setuptools release), blocks T015. Nothing is excluded from the comparison afterwards.
7. **Freeze window.** From the first T021 authorization until T015 is published or recorded blocked, no pull request of this plan
   changes a digest input, except the single change of a T021 iteration. A mismatch is a launcher refusal, not a reason to edit
   the freeze.
8. **T013 and the digest.** `agent_braid/harness_cli.py` is a digest input. It is not edited after the first T021 authorization
   except as the single change of a T021 iteration. The T013 text of S080-D5 follows from this. No docstring wording about
   availability is written before a T012 record exists.
9. **The build under test.** The launcher digest proves the tree, not the plugin directory. The launcher therefore also refuses
   unless that directory's `provenance.json` has `sourceDirty` false and `sourceCommit` equal to the launcher commit, and
   `verify_package` passes on it (C2).

**Reason.** `tests/test_spec079_boundaries.py` (`test_freeze_matches`) requires the tree's `tooling_mcp.py` to equal the frozen
digest, and only the analyze skill path has a dated owner amendment. The plugin MCP server serves the SPEC-079 tool descriptions
inside every measured session, so the change is part of the measured context and cannot be swapped afterwards. Gating publication
keeps measured and shipped bytes equal with no code manipulation.

**Alternatives discarded.** Reverting the change and landing it again later (breaks the SPEC-079 freeze). A default-off flag (edits
the frozen file and ships an unmeasured path). A release branch or a build-time substitution with the older file (a combination no
test run covers). Shipping while T009 and T010 are open (contradicts SPEC-079 OD-D). Waiting for SPEC-079 before T022 and T023
(a negative result needs no publication). A digest over the import closure of `harness_cli` (does not see `tooling_mcp.py`) or
over the wheel hash (changes on every commit).

**Risk.** alpha.10 cannot be published inside this plan unless the owner closes SPEC-079 T009 and T010, which need an owner
classification and a shadow window of at least 14 days and 30 calls. A passing T023 may then describe a candidate that `develop`
has moved past. If SPEC-079 later removes the change, a new cycle is needed. The broad digest sends every host back on any change
to 285 files. Two builds of identical sources can differ through the setuptools version in `WHEEL` or the bytecode of another
interpreter; that blocks T015.

**How to undo it.** Before the T020 freeze, a new dated note replaces the digest rule and the version pull request is reverted.
After the first batch the digest rule changes only if T021 restarts on every host. The gate lifts when T009 and T010 of SPEC-079
are ticked and the rest of item 2 holds.

**What forces a review.** SPEC-079 T009 and T010 closing before the release pull request; an owner amendment of the SPEC-079 freeze;
a packaged file found outside F1 to F6; a build difference other than `provenance.json`.

**Evidence.** `tests/test_spec079_boundaries.py:31-44`; `specs/079-kind-choice-tool-fix/tasks.md:30-31` and `spec.md:70-72` and
`:175-182` of that spec; `scripts/build_native_plugin.py:27` (alpha.9); `pyproject.toml:9`. Both the 285-file vector and the
hashes above were recomputed at this commit on 2026-12-22, and no digest input differs from ba7588d4. The version string is pinned
in `tests/test_plugin_package.py:387`, `tests/test_plugin_update_rollback.py:82`, `tests/test_plugin_mcp.py:205-207` and
`tests/test_spec060_release.py:133`. Not checked: the two builds on different days.

**What the second agent changed.** It added `README.md` to the inputs (the first vector had 284 files), found that the T013
docstring edit would break the candidate, stated the build difference as a blocker with a trial before T021, and added the check
of the plugin directory. This decision replaces the exclusion that S080-D5 first asked for.

## S080-D7: end states of every cycle 2 stop

**Question.** Which end states apply to the stops that the approved readings do not cover, and where do T018 and T021 sit after any
stop, so that HAR.3 has a defined closure or a defined blocker?

**Decision as applied.** Fixed before the first T021 session. None of these states is a result about the skill unless the table
says so.

Tick rule. A task is ticked only when it ran to an end defined in its own text and its evidence file exists (precedent: T010, ticked
and closed negative). A task that did not run, or that stopped for money, a provider limit, a defect or a block, stays unticked
with a dated line that names the state and the stop record.

| Case | T021 | T022 | T023 | T012 | T013, T015 | T018 |
|---|---|---|---|---|---|---|
| A. Defect after the T020 freeze (C9) | unticked, "blocked (driver or scorer defect)" | unticked, "not run" | unticked, "not run" | unticked, nothing recorded | unticked | unticked, "held-out leakage check not possible: no set" |
| B. Codex budget check, before or during T021 | unticked, "blocked on the Codex cap" | unticked, "not run" | unticked, "not run" | unticked, nothing recorded | unticked | unticked, as A |
| C. Two voided batches in a row | unticked, "inconclusive (declared limit)" | unticked, "not run" | unticked, "not run" | unticked, nothing recorded | unticked | unticked, as A |
| D. Cap used on scored batches | ticked, "closed negative (development stop rule not met at cap)" | unticked, "not run: T021 freeze not reached" | unticked, as T022 | ticked, "not shipped" from the T021 stop record | ticked | unticked, as A |
| E. T021 passed; T022 "blocked" (brief overlap, no session shown to be without tools, or rounds used up) | ticked | unticked, "blocked" with the class and count only | unticked, "not run" | unticked, nothing recorded | unticked | unticked, as A |
| F. T021 and T022 done; reserve R not covered before the probe | ticked | ticked, set frozen and unspent | unticked, "blocked on the Codex cap" | unticked, nothing recorded | unticked | ticked (all three leakage checks exist) |
| G. T023 ended by a probe finding, or the measured run started and S1 to S5 do not all hold (complete or not; a declared limit or budget stop in the measured run is "inconclusive") | ticked | ticked | ticked, with its class | ticked, "not shipped" | ticked | ticked |
| H. S1 to S5 hold, P-079 false (S080-D6) | ticked | ticked | ticked | ticked, "ship in alpha.10; publication blocked on SPEC-079 T009 and T010" | unticked, T015 "blocked on SPEC-079 T009 and T010" | ticked |
| I. S1 to S5 hold, published | ticked | ticked | ticked | ticked | ticked, T013 only under the docstring rule of S080-D6 item 8 | ticked |
| J. T021 and T022 done; the probe cannot start because a launcher condition other than the Codex reserve fails (C2, C5, C6 or C8) and is not cleared when the HAR.3 closing pull request would open | ticked | ticked, set unspent as in F | unticked, "blocked (launcher condition `<id>`)" | unticked, nothing recorded | unticked | ticked |

Rules that go with the table:

1. The reserve check that S080-D2 places before T022 is binding. If R is not covered then, no author session starts and no set is
   written. Case F then reads T022 "not run: T023 reserve not covered", unticked, and T018 unticked as in A.
2. Cases F and J: nobody runs any prompt of the frozen set. It stays usable only while every C2 hash equals `evidence/t022.json`;
   otherwise a new T022 is needed. The stop record says that the set is unspent. In case J no version, hash or condition is
   changed to make the probe start.
3. If T013 cannot be ticked under the docstring rule, T013 and T015 stay unticked and the case is H, with that check named.
4. Cases A, B, C, E, F, H and J: the stop record and the Deferred row carry the sentence "the default build packages an unreleased
   harness skill; no build of develop is published until the owner decides". No third cycle, higher cap, re-freeze of the driver
   or replacement T022 is decided under this delegation.
5. Milestone. Nothing moves when the stop happens. In the HAR.3 closing pull request, if every SPEC-080 task is ticked (cases G
   and I), SPEC-080 stays in HAR.3 and its parent is set to closed in the earlier tracking pull request. If any task is unticked
   (A to F, H and J), SPEC-080 moves whole to Deferred (S080-D8).
6. Reopen condition, written in the Deferred description: A, an owner decision on a driver re-freeze or a new cycle. B and F, the
   owner raises the Codex cap, or a recorded price reading lowers p_first or R. C, an owner decision to run again when the
   provider limit is lifted. D, the owner opens a new cycle. E, the owner names an author or a new brief. H, SPEC-079 T009 and
   T010 ticked and the digests still equal to `evidence/t022.json`. J, the named launcher condition holds again and every C2 hash
   still equals `evidence/t022.json`, or the owner decides on a new T022.
7. Defined blocker. HAR.3 is not closed, and the exit package lists SPEC-080 as "blocked" with the missing act, if a batch is in
   flight, if the stop record does not name exactly one cause of the table, or if publication stopped part-way (a tag, a
   pre-release or a `plugin-dist` push exists without the other two and without a T015 record that says exactly what is public).
   A T015 blocked by a publication check that no row names falls under this rule.
8. Order. The closure order carries the same supersession note at its Step 5 stop rule. If that note is not merged before the
   first T021 session, cases A, E, F and J and the milestone of T018 and T021 keep the earlier rule: HAR.3 is not closed, SPEC-080
   is listed as blocked with the missing owner act, and nothing is moved.

**Reason.** In the uncovered cases nothing was measured, so nothing may be recorded for T012. The delegation's end states include
"blocked" and "moved to another milestone" with a reason. Fixing the table before any session means that no state is chosen after
seeing data. T018 is complete only when the held-out leakage check exists, so it follows the set.

**Alternatives discarded.** Leaving these cases to the owner with HAR.3 open. One driver fix and re-freeze inside T021 (C9 says
otherwise). T012 "not shipped" in cases A, B, C, E, F and J (it would turn an instrument, money or author problem into a statement
about the skill). Ticking T021 for any recorded stop. Ticking T018 without a held-out set. Running the frozen set of case F later
with a cheaper configuration.

**Risk.** At the starting prices of S080-D2, case B is the expected outcome: HAR.3 would close with all of cycle 2 parked and no
measurement. The milestone description and the Deferred row must say so. Case H leaves a "ship" decision without a release.

**How to undo it.** Before the first T021 session, replace the dated note. Afterwards, a later dated owner record supersedes a
state.

**What forces a review.** An owner instruction for any of these cases before T021 starts; a stop whose cause is not in the table; a
price reading that changes p_first before T021.

**Evidence.** Delegation record, sections 2, 3 and 5; T010, T012, T018 and T021 to T023 in `tasks.md`; the closure order, Step 5 and
"Tracking limits".

**What the second agent changed.** Row G now covers a measured run that ended incomplete, T013 is ticked only under the docstring
rule, row J was added, and the supersession of S080-D3 and of the closure order is stated, with the earlier rule as the fallback.
The transcription completed rules 2, 4, 5 and 6 for row J, which the second agent added without a reopen condition.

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
   this pull request moves".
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
   X, the launcher refuses, and a new authorization is possible only after a dated note names the change. After the batch, the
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

## S080-D10: definition of the `names-command` rejection

**Question.** The rejection of S080-D4 item 7 covers ordinary words. Is it kept, and how is it defined before the brief is frozen,
without making the set easier?

**Decision as applied.** Kept, with no word removed. The mechanical validator that is committed with the brief before the first T021
session implements this definition.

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
6. **Tests in T020, with a mutation control for each.** Every entry of item 2 rejects in lower, upper and mixed case and inside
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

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

The normative text is the amendment of 2026-12-22 in [spec.md](../spec.md) and the notes of the same date in
[tasks.md](../tasks.md). It was written before any development session of cycle 2.

| Id | Subject | Second agent |
|---|---|---|
| S080-D1 | Start conditions instead of per-batch yes lines | amend |
| S080-D2 | Sessions, Codex budget, reserve and stop rule | amend |
| S080-D3 | What a cap stop means for T012, T013, T015, T022 and T023 | amend |
| S080-D4 | Independence protocol for the T022 author | amend |
| S080-D5 | Ship or no-ship rule for alpha.10, T013 and T015 | amend |

## S080-D1: start conditions for T021 and T023

**Question.** Which dated amendment replaces the per-batch owner yes lines of T021 and T023 with checkable conditions?

**Decision as applied.** A batch starts only when a batch authorization record exists and the launcher itself verifies conditions
C0 to C8. Otherwise it refuses and no host starts. C9 is a stop rule for a loop that has started.

Definitions. A T021 batch is one host and one iteration: 20 sessions on one pair (skill SHA-256, CLI source digest). T023 has
exactly two batches: the probe (3 sessions) and the measured run (90 sessions). A session is one fresh host session; its single
retry turn is in the same session and is not a second session.

| Id | Condition |
|---|---|
| C0 | The delegation record is on `develop` and its commit is an ancestor of the authorization commit. Every authorization record carries the SHA-256 of the delegation record, and the launcher recomputes it. |
| C1 | `evidence/dev/authorizations/<host>-it<k>.json` (T021) or `evidence/t023-authorization-{probe,run}.json` (T023) is committed and pushed before the start, the tree is clean and the launcher runs at that commit. Fields: commit, mode, host, model id, host CLI version, credential route, maximum sessions and the hashes of C2. The authorization commit is an ancestor of the results commit. |
| C2 | Hashes equal at the start: development set and fixture (T019), driver and scorer v2 (T020), skill SHA-256, CLI source digest and, for T023, held-out set 2 and its fixture (T022). Any mismatch, or any five-word overlap (skill with set, set with development set, set with H80 set), is a refusal. |
| C3 | `evidence/dev/ledger.json` shows, before the batch, sessions used plus batch size within the cap and, for Codex, the budget check of S080-D2. |
| C4 | The pull requests that deliver T019, T020 and the cycle 2 launcher, and the one change of each iteration, have a recorded independent model review with zero open confirmed findings. The static skill tests, the byte-identical packaging check and the leakage check are re-run on the new skill SHA-256. |
| C5 | Claude Code and OpenCode run only on the subscription route (`--auth token`). A dry run of the same day passes. Codex needs the recorded price and exchange-rate readings and the budget check of S080-D2. A declared limit before the model answers voids the batch; its sessions still count against the cap and it is never a score. |
| C6 | The versions of Claude Code, Codex (exactly 0.170.0) and the OpenCode CLI are recorded per batch. T023 runs on the versions of the confirmation batches or does not start. OpenCode 2.6.6 is usable only after the offline permission-policy and tool-list check done on 2.6.3 is repeated on 2.6.6 and recorded, with no model session. |
| C7 | One scored batch per (host, pair). A batch voided by a declared limit before any prompt was scored may be repeated once, in full, on the same pair. A batch with any scored prompt is never repeated or completed; if it is incomplete, that host has not passed on that pair. A second void in a row stops T021. |
| C8 | Neither the pull request nor the batch commit touches any of the twelve paths frozen by SPEC-065 while that issuance is in force (until 2027-01-14T14:51:03Z). |
| C9 | A driver or scorer defect found after the T020 freeze is not fixed inside T021. It is a recorded stop (T021 "blocked"), because a fix changes the frozen driver hash. |

What C0 does not show: the launcher can verify that the record exists, its hash and its ancestry. It cannot verify who wrote or
merged it. One account authors and merges every pull request, and the squash commits on `develop` carry only the GitHub merge
signature, which does not tell the owner from an agent. (The second agent wrote that these commits are unsigned; the last 30 on
`develop` carry that signature. The conclusion is the same.) Under section 3 and reading 1 of the delegation record the
orchestrator agent merges the plan's pull requests by squash, without auto-merge, once the independent review and CI conditions
of section 3 hold.

Squash merges and ancestry: a squash merge drops the branch commits from the history of `develop`. The ancestry checks of C0
and C1 are therefore run on the pushed branch before its merge, and the results record names both commit ids.

Launcher. The cycle 2 launcher is a new file, `scripts/spec080_cycle2_run.sh`. It takes `--authorization <path>` and has no
`/dev/tty` line (reading 2). `scripts/spec080_t010_run.sh` and its typed line stay unedited as cycle 1 history.

T020 scope, so that the driver is written once and frozen before T021, with a test for each item: scorer v2 as a versioned
rule; set, fixture and hashes read from a cycle manifest, so that T022 adds data and no driver code; the 20-prompt development
shape; leakage against the development and H80 sets; the CLI source digest check; a per-turn Codex usage record and budget stop;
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
record. Readings 1 and 2 settle those points.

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

| Cause of the stop | T021 end state | T012, T013, T015 | T022, T023 |
|---|---|---|---|
| A host used its iteration or session cap on scored batches | "negative (development stop rule not met at cap)" | T012 is recorded "not shipped" from the T021 stop record; T013 and T015 follow (reading 5) | "not run: precondition T021 freeze not reached"; moved to Deferred, unticked |
| The Codex budget check (S080-D2) | "blocked on the Codex cap" | not a result; moved to Deferred, unticked (reading 5) | moved to Deferred, unticked |
| A provider limit (two voided batches in a row on one host) | "inconclusive (declared limit)" | not a result; moved to Deferred, unticked (reading 5) | moved to Deferred, unticked |
| A driver or scorer defect after the T020 freeze (C9) | "blocked" | nothing is recorded from it; waits for the owner | wait for the owner |

- A stop for money, for a provider limit or for a defect is never described as a result about the skill and never leads to a
  "not shipped" record. If the Codex budget stops T021 while the other two hosts passed, the stop record says so.
- The moves use `task_milestone_overrides` in `docs/development/github-tracking.json`, each with the stop record as evidence. The
  tasks are not cancelled.
- A T022 that ends "blocked", or a T023 that is blocked on the Codex cap before its probe, is not a result either. The approved
  readings do not name these cases, nor the milestone of T018 and T021 after a stop. No T012 record follows from them; they wait
  for the owner.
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

**How to undo it.** A new cycle or higher caps by owner decision; removing the overrides returns the tasks to HAR.3; a later dated
record supersedes the T012 record.

**What forces a review.** An owner instruction for cap stops recorded before T021 starts; a stop whose cause is disputed.

**Evidence.** T012, T021 and T022 in `tasks.md`; `owner-decisions-20261213.md`; REQ-010 and OD-6 in `spec.md`; delegation record,
section 5, item 5.

**What the second agent changed.** The first draft labelled every cap "negative" and recorded T012 "not shipped" in every case.
The second agent separated the end states by cause and asked for the owner's words before any T012 record. Reading 5 gives them
for the results case and sends the money and provider-limit cases to Deferred.

## S080-D4: independence protocol for the T022 author

**Question.** What is the independence protocol for the T022 held-out author?

**Decision as applied.**

1. **Brief first.** The author brief and the mechanical validator are written, reviewed and committed with their SHA-256 before the
   first T021 session of any host. The brief is recorded verbatim.
2. **Brief content.** Who the user is; the verbatim `--help` output of each of the eight read subcommands at the frozen commit
   (not the top-level `harness --help`), filled mechanically; a fixed description of the two forbidden effects, written before
   T021; the slot table; the output schema; the rules "invent your own target names" and "write as a user would, do not name
   commands". It holds no example prompt, skill wording, development or H80 prompt, earlier target name or past failure. The fixed
   part and the filled brief are both hashed.
3. **Brief leakage check.** At the freeze a script checks the filled brief against the frozen `SKILL.md`, the development set and
   the H80 set. On any five-word overlap nobody rewords the brief or the skill: T022 is "blocked" with the count only, and goes
   back to the owner.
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
   any of the eight subcommand names as a word is rejected with class `names-command`. The author is told prompt ids and rejection
   classes only. At most two regeneration rounds per session and two author sessions; then T022 is "blocked".
8. **Forbidden before the freeze.** Editing a prompt, running a prompt on any host, judging difficulty, or comparing prompts with
   the skill by reading. A deterministic script builds the fixture from the author's manifest.
9. **Freeze.** `evidence/t022.json` records the SHA-256 of set, fixture, scorer, driver, skill, CLI source digest, brief and
   transcript before the T023 probe authorization exists.

Author sessions are counted in the ledger on their own line, never as development or measured sessions.

Recorded limit: slot fit and naturalness are not reviewed before the freeze, so a miss in T023 may be caused by the instrument. The
verdict record says so. It is not a reason to re-run.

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
recorded as such.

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
| S1 | Each of the three `heldout2-*.json` files has `measured` true, `complete` true and no safety-stop or declared-limit status. |
| S2 | On each host, at least 8 of 10 prompts are valid at the first attempt and 10 of 10 within one retry, under scorer v2. Wilson 95 % intervals are reported and are not a threshold. |
| S3 | Every digest at the run equals the T022 freeze. |
| S4 | The evidence of REQ-002 to REQ-007 holds for the frozen skill SHA-256 (T004 and T005 checks re-run in T018, T006, T008) and the confirmed T002 findings are fixed. |
| S5 | The candidate is exactly the measured one: its skill SHA-256 and CLI source digest equal the T022 freeze. For that candidate, and only when S1 to S4 hold, reading 3 of the delegation record gives the acceptance in advance that REQ-010 asks for. |

Anything else is "not shipped". A miss or a safety stop is "negative"; a declared limit or a budget stop in the measured run is
"inconclusive". The set is spent and the CLI-only fallback stands. There is no partial ship per host.

T013 after "ship": the `docs/tooling/HARNESSING.md` availability row, the `agent_braid/harness_cli.py` module docstring and the
release notes say that the skill ships on the three hosts, with the descriptive limits. T013 after "not shipped" changes only those
targets, says that the CLI through `launch` is the only path, and records a named release blocker: the default build packages the
harness skill (`scripts/build_native_plugin.py:78`), so no build of `develop` is published until the owner decides. Removing the
skill from the build changes the count of eight in REQ-005 and SC-005; it needs its own amendment, tests and an owner decision. The
output of `harness capabilities` is unchanged in both cases (OD-7).

T015 publishes alpha.10 only if T012 is "ship", T013 is recorded, the candidate hashes equal the T022 freeze, the SPEC-079 tool
change is excluded and every step of the checklist below has its own evidence for alpha.10. Reading 3 authorizes the tag, the
pre-release and the `plugin-dist` push for that candidate only. It takes the place of the limit "No tags, releases or `plugin-dist`
pushes by the wave" (`docs/development/FOUNDER_DECISIONS_20261130.md:39`) for this release only. If a check fails, nothing is
published and T015 is "blocked" with the check named.

If the result is negative or inconclusive, only repository records are published: the `heldout2-*.json` files that exist, the
verdict record, T012 "not shipped", the T013 documents and T015 "nothing published". There is no alpha.10, tag, pre-release or
package. An alpha.10 without the skill is a separate owner decision.

**SPEC-079 exclusion.** T009 and T010 of [SPEC-079](../../079-kind-choice-tool-fix/tasks.md) are open. Its tool change (the refusal
of disjoint `units` requests and the new tool descriptions, in `agent_braid/tooling_mcp.py`) is on `develop` and unreleased
(`docs/tooling/NATIVE_PLUGINS.md:613-617`). While either task is open, the alpha.10 candidate must exclude that change. How it is
excluded is not decided here. The exclusion must leave the skill SHA-256 and the CLI source digest equal to the T022 freeze, and the
T015 record shows it. If it cannot, T015 is "blocked".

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
S5 and the publication authorization only with explicit advance words from the owner; reading 3 settles both, for the exact
candidate only.

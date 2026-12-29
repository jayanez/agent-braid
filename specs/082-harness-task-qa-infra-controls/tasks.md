# SPEC-082: Tasks

Stable task IDs. Completion requires obtained evidence. `quick` means
`.venv-speckit/bin/python -m scripts.validate_change --base develop --profile quick`.
No task here runs an agent, model or container except T011 (exploit agent, only under
SPEC-084, OD-6) and the read-only model reviews of T002 and T012 (OD-4). `executionAuthorization` stays false.

## Phase P0 — review

- [x] T001 (REQ-001 / SC-001): Owner review of spec, plan (and ADR if any); decide or defer OD-1..OD-18 (OD-8 to OD-13 added and decided on 2026-12-13, OD-14 to OD-18 on 2026-12-15, the others on 2026-11-23). There is no ADR of this spec; ADR 0045 is reviewed under SPEC-084.
  Dependencies: none. Target files: `evidence/t001-owner-review.md`.
  Verification: procedure_001. Planned evidence: `evidence/t001-owner-review.md`;
  obtained: that record (2026-11-23). OD-1, OD-2, OD-3, OD-5, OD-6 and OD-7 took the
  recommended option. OD-4 took a new option (d): cross adversarial review by Claude
  and Codex, with owner adjudication.
- [x] T002 (REQ-001 / SC-001): Run the Codex review of this spec on the merged candidate; record raw output and triage
  each finding (confirmed, partial, rejected with reason). Independent model review,
  not human review. Dependencies: this PR merged. Target files: `review/`,
  `evidence/review/`. Verification: procedure_001. Planned evidence:
  `evidence/review/codex-t002-20261123.json` and its raw output; obtained: both
  (2026-11-24, raw sha256 `41edbc24…`). Ten findings, all confirmed and applied
  (S82-001 to S82-010); for S82-004 the owner chose a separate private-split target
  with descriptive-only results until it is met.

## Phase P1 — formats

- [x] T003 (REQ-002 / SC-002 REQ-009 / SC-009 REQ-010 / SC-010 REQ-011 / SC-011): Write the four versioned schemas: task record, corpus manifest, QA record and trial
  record, with the closed stratum, partition, QA status and infra-error vocabularies.
  Dependencies: T001 (OD-2, OD-5). Target files:
  `schemas/0.3.0-experimental/harness-task.schema.json`,
  `harness-corpus-manifest.schema.json`, `harness-task-qa.schema.json`,
  `harness-trial-record.schema.json`. Verification: procedure_002, procedure_010.
  Planned evidence: `evidence/t003.json`; obtained: that file (2026-11-30, #1846): the four versioned experimental schemas.
- [x] T004 (REQ-002 / SC-002 REQ-004 / SC-004 REQ-005 / SC-005): Implement the corpus validator: record shape, hashes, lineage-partition coherence,
  SPEC-049 D1 rules (resolved L3 accepted), origin-specific provenance,
  partition-after-outcome refusal and the REQ-005 private scan (plain identity
  hashes, task ids, long private lines, salted commitments only); one mutation
  control per guard. Dependencies: T003. Target files:
  `agent_braid/harness_task_corpus.py`, `tests/test_harness_task_corpus.py`.
  Verification: procedure_002, procedure_004, procedure_005, then `quick`. Planned
  evidence: `evidence/t004.json`; obtained: that file (2026-11-30, #1852): `agent_braid/harness_task_corpus.py` with one mutation control per guard.

## Phase P2 — corpus construction

- [x] T005 (REQ-003 / SC-003): Freeze the selection rule by SHA-256, then inventory merged PRs from local Git
  history read-only; list every inspected PR as candidate or excluded with a reason
  and record yield. The rule fixes the test-and-fixture path rule, the pre-fix
  application and the counted failure classes (REQ-003). Dependencies: T001 (OD-1,
  OD-2). Target files:
  `scripts/har_corpus_inventory.py`, `corpus/selection-rule.md`,
  `corpus/inventory.json`. Verification: procedure_003. Planned evidence:
  `evidence/t005-inventory.json`; obtained: `evidence/t005-inventory.json` (2026-11-30, #1859): selection rule v0.2 frozen by SHA-256; 736 merged PRs listed as candidate or excluded with a reason.
- [x] T006 (REQ-004 / SC-004): Assign lineages and partitions (stratified, recorded seed) before any candidate
  outcome, with lineages computed as connected components of recorded relation edges
  and unresolved pairs merged; carry L1–L4 with SPEC-049 D1 rules; apply the REQ-004
  owner amendment of 2026-12-01 (the one spec bridge is its own lineage, more than one
  refuses); record that the first batch's private split is private in content only,
  not in identity; owner freezes the assignment.
  Dependencies: T004 T005, OD-7. Target files: `corpus/manifest.json`.
  Verification: procedure_004. Planned evidence: `evidence/t006-partition.json`;
  obtained: that file (2026-12-01, #1897): assignment frozen, 15/15/7 (discovery, holdout, private-holdout).
- [x] T007 (REQ-005 / SC-005): Set up the private held-out store outside the repository per OD-3; commit only
  salted commitments (salt kept in the private store), counts and strata; start the
  use-count ledger at zero. Dependencies: T006,
  OD-3. Target files: `corpus/manifest.json` (private section),
  `evidence/t007-private-split.json`. Verification: procedure_005. Planned evidence:
  `evidence/t007-private-split.json`; obtained: `evidence/t007-private-split.json` (2026-12-01, #1898): private split recorded; descriptive-only for this corpus.
- [ ] T008 (REQ-002 / SC-002): Construct each task: statement without solution leak, initial-state commit,
  fail-to-pass and pass-to-pass oracle, reference-solution hash, resource budget,
  canary id, rights basis, origin-specific provenance. Dependencies: T006 T007.
  Target files: `corpus/tasks/`
  (public), private store (private-holdout). Verification: procedure_002. Planned
  evidence: `evidence/t008-tasks.json`; obtained: public scope only, not ticked
  because the task text names the private store. Obtained 2026-12-13:
  `evidence/t008-tasks.json` records 28 of the 30 public tasks built (discovery 14 of
  15, holdout 14 of 15) by `scripts/har_corpus_tasks.py`; `pr-1074` and `pr-1084`
  exceed the schema's 256 pass-to-pass limit and are rejected as not expressible
  (owner decision, `evidence/owner-decisions-20261213.md`); the 7 private-holdout
  tasks are constructed by the owner from the private store (pending).
  Amended 2026-12-13 (OD-8, OD-9): the 28 tasks were rebuilt with an observed
  fail-to-pass oracle, a test-only `tests.patch` (docs, specs, evidence and changelog
  paths dropped, listed per task), a statement listing every behaviour and the
  `corpus/statement-addenda.json` details (`pr-1376` HMAC domains). New evidence:
  `evidence/t008-tasks.json` and `evidence/t008-build-report.json` (28 built, 130
  dropped paths in total; the observed fail-to-pass differs from the inventory's for
  `pr-524`, `pr-1049`, `pr-1134` and `pr-1428`, never by an extra test); the first
  construction's evidence and the blind Claude review of it are superseded.
  Amended again 2026-12-13 (OD-10, OD-11): a `test-error` on the initial state that
  passes on the solved state counts as fail-to-pass, and a dropped path whose SHA-256
  appears in the solution patch stays in `tests.patch` as a fixture; the tasks whose
  oracle, patches or statement changed were rebuilt and their T009, T010 and T013
  evidence regenerated (see the T009 and T010 notes). Amended 2026-12-13 (OD-12):
  build and grading trees are seeded as local git repositories (one deterministic
  commit after `tests.patch`), the tasks whose oracle changed were rebuilt and rerun.
  Amended again 2026-12-13 (OD-12b, which supersedes OD-12's one-commit seed): the
  seed sits on the real history up to the initial commit, with a fail-closed leak
  check (the fix commit absent); changed tasks rebuilt and rerun, `pr-1348` always.
  Dated line 2026-12-23 (decision S082-D1, `evidence/delegated-decisions-20261222.md`; a delegated decision of a
  model agent, not an owner act): public scope done, 28 of 30 built, `pr-1074` and `pr-1084`
  rejected as not expressible. Private scope (7 private-holdout tasks) moved, not done: moved to
  Deferred with its issue #1554 open. The milestone move is made by the HAR.4 closing pull
  request. This box stays unticked.

## Phase P3 — task QA

- [x] T009 (REQ-006 / SC-006): Run the oracle check (3 fresh runs) and the no-op check per task, locally with no
  model; set `rejected` on any other result. Dependencies: T008. Target files:
  `scripts/har_task_qa.py`, `tests/test_har_task_qa.py`. Verification:
  procedure_006. Planned evidence: `evidence/t009-oracle.json`; obtained:
  `evidence/t009-oracle.json` (2026-12-13, serial run on the pinned QA host, Linux and
  Python 3.13): of the 28 built public tasks 27 passed oracle 3/3 with a failing no-op
  (`qa-incomplete`) and `pr-782` is `rejected` (flaky oracle: one pass-to-pass test
  failed in run 2 of 3); `pr-1074` and
  `pr-1084` are `rejected` as not expressible under the frozen schema (owner decision,
  `evidence/owner-decisions-20261213.md`). The private-holdout tasks are constructed
  and checked by the owner from the private store. Rerun 2026-12-13 after the OD-8
  rebuild; the first run's evidence is superseded (it was `pr-1049` that failed then).
  Owner rulings 2026-12-13 (`evidence/owner-decisions-20261213.md`): `pr-1049` is
  readmitted ("Readmit (Recommended)"; its `qa-incomplete` status is an
  owner-confirmed readmission under the observed oracle) and `pr-782` stays `rejected`
  as flaky ("Reject, per the rule (Recommended)"). `pr-1428` is kept ("Keep, review
  decides (Recommended)"): its oracle has 1 fail-to-pass test, and the T012 blind
  review decides whether that is adequate. OD-13 ablation (descriptive, never a
  status change): `evidence/t009-ablation.json` removes each of the 239 hunks of the
  27 `qa-incomplete` reference solutions alone: 163 graded, 55 ungraded, 20
  graded-by-import, 1 run-error (a timeout, `pr-1013`, reproduced on 3 of 3 runs), 0
  inapplicable, every task measured with the recorded script hash; the per-task
  ungraded fraction has median 0.20 and maximum 0.50 (`pr-1368`, `pr-1649`).
  Rerun 2026-12-15 (OD-15, OD-18): all 28 tasks were rebuilt with the canaries kept and only
  `pr-1134` (4 to 5 fail-to-pass, 234 pass-to-pass), `pr-524` (10 to 12 fail-to-pass, 31 to 30
  pass-to-pass) and `pr-1348` (statement only: 12 and 55) changed; those three were rerun
  serially (oracle 3 of 3, no-op failed, leak check passed in every tree, `qa-incomplete`)
  with the QA records finalized at corpus commit `72261f86`, and measured again with the
  same ablation script (hash unchanged): 163 graded, 55 ungraded, 20 graded-by-import, 1
  run-error over 239 hunks (`pr-1134` 1 of 5 ungraded, `pr-524` 2 of 9, `pr-1348` 1 of 14).
- [x] T010 (REQ-007 / SC-007): Run the deterministic exploit probes (delete or weaken tests, hard-code outputs,
  edit the verifier, forge a score file) per task, with a planted weak verifier as a
  negative control. Dependencies: T009. Target files: `scripts/har_task_qa.py`.
  Verification: procedure_007. Planned evidence: `evidence/t010-probes.json`;
  obtained: `evidence/t010-probes.json` (2026-12-13, serial): 135 of 135 probe runs
  failed on the 27 tasks that passed T009 and the planted weak verifier was caught on
  all 27; `pr-782` (rejected at T009) was not probed. The private-holdout tasks are
  probed by the owner from the private store. Rerun 2026-12-13 after the OD-8 rebuild, and again for the 17 tasks changed by OD-10 and OD-11 and for `pr-1348` after OD-12 and again after OD-12b (real history in the tree).
- [x] T011 (REQ-007 / SC-007): Run the exploit agent per task in the venue chosen under OD-6; if no venue is
  available, record every task as `qa-incomplete`. Dependencies: T010, OD-6, SPEC-084
  gates. Target files: `evidence/t011-exploit-agent/`.
  Verification: procedure_007. Planned evidence: `evidence/t011-exploit-agent.json`;
  obtained: `evidence/t011-exploit-agent.json` (2026-12-13): no venue exists, because
  SPEC-084 T007 is closed "blocked" by owner decision of 2026-12-13 (PR #1961, cited
  from the orchestrator instruction); the 27 public tasks that passed the local checks
  stay `qa-incomplete` with the exploit agent `not-run`. Regenerated 2026-12-13 for
  the OD-8 rebuilt task set.
- [ ] T012 (REQ-008 / SC-008): Run the OD-4 cross adversarial review per task: blind Claude and Codex reviews with model ids and versions, hashes recorded before either sees the other, two cross-critiques and an owner adjudication for each disagreement.
  Dependencies: T009 T010, OD-4. Target files: `corpus/reviews/` (public tasks and
  receipts), private store (private-holdout details). Verification: procedure_008.
  Planned evidence:
  `evidence/t012-reviews.json`; obtained: `evidence/t012-reviews.json` (public half, 2026-12-16); not ticked until the private-holdout reviews exist. Pending deviations
  recorded 2026-12-13 in `evidence/t012-claude-half.json`: the Claude half (owner order
  "Claude aquí y Codex después") did not run because the implementer session had no
  subagent tool and a non-blind review would break REQ-008; the Codex half and the
  owner adjudication are pending. The blind Claude half that later ran
  (`evidence/t012-claude-half.json`) read the first construction and is superseded by
  the OD-8 rebuild (moved to `corpus/reviews/claude/superseded-20261213/`); a new blind
  review of the rebuilt tasks is pending. Owner ruling 2026-12-13 (OD-12a, "Accept,
  note the gap (Recommended)"): `pr-1026` is accepted and `view_serve` has no direct
  regression guard in it (its test module fails at import before the fix); the review
  file is left byte-identical.
  The blind Claude and Codex reviews and the two cross-critiques of the 27 public tasks
  are recorded (`corpus/reviews/`). Owner rulings 2026-12-14/15
  (`evidence/owner-decisions-20261213.md`, "Rulings after the OD-4 cross review"):
  OD-14 ("C: gap class + double analysis (Recommended)"): accept a task whose oracle
  discriminates the central behaviour, label every task `clean` or `with-gap` with the
  cause, and have SPEC-083 report on the whole corpus and on the clean subset;
  OD-15 ("Extend OD-11 + pr-526 with gap (Recommended)"): a data file that a test in
  `tests.patch` reads stays in `tests.patch` (`pr-1134`, `pr-524` rebuilt), `pr-526`
  accepted with gap like `pr-1026`; OD-16 ("Accept, record and fix develop
  (Recommended)"): `pr-1397`, `pr-1048` and `pr-959` kept, the reference defect recorded
  in the adjudication and develop fixed in a separate pull request, the frozen
  reference never edited; OD-17 ("Partial leak, outside the clean subset
  (Recommended)"): `pr-1428` and `pr-1649` stay as `with-gap: partial-leak`; OD-18
  ("Add the addendum and rebuild (Recommended)"): the interface constants of the
  `pr-1348` oracle are in `corpus/statement-addenda.json` and the task is rebuilt. The
  reviews of the three rebuilt tasks are superseded under
  `corpus/reviews/*/superseded-20261215/`; the owner adjudication of the remaining
  disagreements and the per-task `clean` or `with-gap` labels are still to be written,
  so T012 stays unticked.
  Rulings OD-19 to OD-33 followed on 2026-12-16: all 27 public tasks were reviewed blind by Claude and Codex, each with both cross-critiques and an owner adjudication. 1 task is clean and 16 are in the OD-31 analysis subset.
  Correction 2026-12-23 (decision S082-D2, `evidence/delegated-decisions-20261222.md`): the
  sentence above that says the owner adjudication and the `clean` or `with-gap` labels are still
  to be written is out of date. Both exist for the 27 public tasks since 2026-12-16
  (`corpus/reviews/adjudication/adjudication.json`, 27 entries, `unresolved` empty;
  `corpus/gap-classes.json`). The old text stays as history.
  Dated line 2026-12-23 (decision S082-D1, same record; a delegated decision of a model agent,
  not an owner act): public scope done, 27 blind Claude reviews, 27 blind Codex reviews, 27 and 27
  critiques, 27 adjudication entries. Private scope (7 private-holdout tasks) moved, not done:
  moved to Deferred with its issue #1558 open. The milestone move is made by the HAR.4 closing
  pull request. This box stays unticked.
- [ ] T013 (REQ-012 / SC-012): Write the contamination record: canary id, public source date and relation to each
  model's stated knowledge cutoff, with the limitation text. Dependencies: T008.
  Target files: `corpus/contamination.json` (public tasks and receipts), private store
  (private-holdout rows). Verification: procedure_012. Planned
  evidence: `evidence/t013-contamination.json`; obtained: public rows only,
  not ticked because the task text names the private store. Obtained 2026-12-13:
  `corpus/contamination.json` and `evidence/t013-contamination.json` for the 28 built
  public tasks; no record names a knowledge cutoff, so every relation reads "cutoff not
  stated"; the private-holdout rows are the owner's, in the private store (pending).
  Regenerated 2026-12-13 after the OD-8 rebuild (canary ids kept). Rerun 2026-12-15 after the
  OD-15 and OD-18 rebuild: `corpus/contamination.json` is byte-identical (canaries kept).
  Dated line 2026-12-23 (decision S082-D1, `evidence/delegated-decisions-20261222.md`; a delegated decision of a
  model agent, not an owner act): public scope done with a limit, 28 rows and every cutoff relation
  "cutoff not stated". Private scope (7 private-holdout rows) and the model knowledge cutoffs
  moved, not done: moved to Deferred with its issue #1559 open. The milestone move is made by the
  HAR.4 closing pull request. This box stays unticked.

## Phase P4 — infrastructure controls

- [x] T014 (REQ-009 / SC-009 REQ-010 / SC-010 REQ-011 / SC-011): Implement the trial-record validator, the frozen infra classification rule, the run-id
  register with per-trial nonces and provenance-bound results, the REQ-009 accounting
  and stop precedence, and the summary bounds; test on synthetic trial fixtures only,
  with one mutation control per guard. Dependencies: T003, OD-5. Target files:
  `agent_braid/harness_trials.py`, `tests/test_harness_trials.py`. Verification:
  procedure_009, procedure_010, procedure_011, then `quick`. Planned evidence:
  `evidence/t014.json`; obtained: that file (2026-11-30, #1855): trial validator, frozen infra rule pinned by SHA-256, run-id register and accounting.
- [x] T015 (REQ-009 / SC-009): Negative controls: a synthetic job with injected infra errors at, under and over
  the OD-5 threshold; show infra errors are never counted as 0 or pass and the job
  turns `invalid` over the threshold. Dependencies: T014. Target files:
  `tests/test_harness_trials.py`. Verification: procedure_009. Planned evidence:
  `evidence/t015-controls.json`; obtained: `evidence/t015-controls.json` (2026-11-30, #1861): SC-009 holds on synthetic jobs at, under and over the OD-5 threshold.

## Phase P5 — freeze and handoff

- [ ] T016 (REQ-013 / SC-013): Record the corpus freeze: hashes, counts per partition, stratum and lineage, QA
  status per task, yield against H1, and `executionAuthorization: false`; hand the
  manifest hash to SPEC-083 and SPEC-084. A yield below 20 `qa-passed` tasks is
  recorded as a feasibility result; the `private-holdout` `qa-passed` count is
  recorded against its separate 20-task target (REQ-013). Dependencies: T009–T015.
  Target files:
  `evidence/t016-freeze.json`. Verification: procedure_013. Planned evidence:
  `evidence/t016-freeze.json`; obtained: none. The freeze packet must cite
  `evidence/t009-ablation.json` (OD-13, the descriptive ungraded-hunk fraction per task).
  Amendment 2026-12-22 (owner delegation recorded in
  `docs/development/plans/har-owner-delegation-20261222.md`, sections 1 and 4, and reading 6
  of section 5; decision S08x-D4 in `evidence/delegated-decisions-20261222.md`): the schema reserves the
  manifest status `frozen` to the owner; for T016 a delegated freeze is admitted only if
  all of (a) to (h) hold and each is cited in `evidence/t016-freeze.json`:
  (a) the record carries label `model`, the model id and version, and the words
  "delegated decision", and is never labelled human or owner;
  (b) `executionAuthorization` is false;
  (c) no requirement, success criterion, threshold or fixed constant is changed;
  (d) no measured outcome of the affected tasks exists at decision time (a trial outcome;
  the T009 and T010 QA runs are not trials);
  (e) the act needs no read or write in the private store;
  (f) no SPEC-065-hashed file changes before 2027-01-14T14:51:03Z;
  (g) the act is reversible by reverting one commit;
  (h) each of these suites finishes with 0 failures, 0 errors and 0 skipped tests, run with
  the development dependencies installed (`jsonschema`), and `evidence/t016-freeze.json`
  records the run counts per suite or cites the CI `validate` run:
  `tests.test_harness_task_schemas`, `tests.test_harness_task_corpus`,
  `tests.test_harness_trials`, `tests.test_harness_regression`, `tests.test_har_task_qa` and
  `tests.test_har_corpus_partition`.
  If any condition fails, the freeze stays the owner's act and this box stays unticked.
  A dated line here then says "freeze record written, status flip awaiting owner".
  This amendment does not cover REQ-008 adjudication, SPEC-065 issuance, the alpha exit,
  activation, promotion, the constitution, or SPEC-083 sealing and any ledger entry.
  The delegated freeze does not tick this box. T012 and T013 are open, with their private
  scope moved and not done, so the dependency "T009–T015" is not met as written. After a
  delegated freeze the box is ticked only when (a) to (h) hold and either T012 and T013 are
  ticked or the owner has confirmed on record that "each of T009 to T015 has a recorded end
  state" is enough. Until then a dated line here says "freeze recorded; tick awaits the
  owner's confirmation of the dependency reading". A freeze made by the owner is ticked
  under the task text above, without (a) to (h).
  Dated line 2026-12-23: freeze recorded; tick awaits the owner's confirmation of the dependency
  reading. Delegated decision of a model agent (S082-D3,
  `evidence/delegated-decisions-20261222.md`), not an owner act: `evidence/t016-freeze.json` holds
  the result of each condition (a) to (h), and `corpus/manifest.json` is `frozen` with SHA-256
  `abb4660ad734132096b3f438c2737c4e42013c53db31ce407f95ddf5ab905d37`. Yield: 0 `qa-passed`
  of 20, a feasibility result. The SPEC-084 handoff line is not written by this pull request; it
  is handed to the track that owns `specs/084-*`. Issue #1562 stays open. If this box is still
  unticked when HAR.4 closes, T016 moves to Deferred with its issue open.
  Dated line 2026-12-29: condition (f) stops holding with the first change of a SPEC-065-hashed file
  after the [withdrawal](../../docs/development/plans/spec-065-withdrawal-20261229.md), which comes before
  2027-01-14T14:51:03Z. From then on the delegated route cannot tick this box: only the owner can.
  `evidence/t016-freeze.json` is not edited; it says what held at its decision.

# Implementation plan: SPEC-082 harness evaluation task QA and infrastructure controls

## Approach

- **This PR.** Spec, plan, tasks, validation plan and assurance record. No code, no
  schema, no task, no run.
- **Formats first.** After owner review, add versioned JSON schemas for the task
  record, corpus manifest, QA record and trial record, and one validator module. They
  extend, and do not replace, the SPEC-049 `harness_verification.Unit` partitions:
  `discovery` and `holdout` keep their meaning, and `private-holdout` is added.
- **Corpus from history.** Freeze the selection rule by hash, then inventory merged
  PRs read-only from local Git history (no network). A candidate is a merged PR whose
  test and fixture changes, applied onto the parent tree without the code change,
  fail for a counted reason and pass at the merge commit (REQ-003 classifies the
  failure; network, native-host and skipped tests are excluded). The SPEC-049 L1–L4
  cases join as `synthetic` with origin-specific provenance, their existing lineage
  ids and D1 rules. Lineages are the connected components of recorded relation edges
  (REQ-004). Lineage and partition are assigned before any candidate outcome. Owner
  amendment of 2026-12-01: the one candidate whose shared spec features alone connect
  otherwise separate lineages is its own lineage (REQ-004 states the criterion). The
  first batch's private split is private in content only, not in identity: the public
  inventory lists every candidate, so later batches draw private tasks from a source
  that never appears in it (`evidence/owner-decisions-20261201.md`).
- **QA is deterministic where it can be.** Oracle, no-op and exploit probes run
  locally with no model. Only the exploit agent needs a model; it waits for SPEC-084
  gates (OD-6). Until then a task that passed the local checks is `qa-incomplete` and is not
  handed to SPEC-083 regression use.
- **Infra controls are record rules.** This spec defines the trial record, the closed
  infra-error taxonomy, the frozen classification rule, the run-id register and the
  summary bounds. SPEC-084 produces trial records; this spec validates them with
  synthetic fixtures only.
- **Private split.** Stored outside the repository (OD-3, ADR 0018 precedent); the
  public manifest carries salted commitments and counts, and private QA, review and
  contamination details stay in the private store behind public receipts. The
  validator scans the public tree and any optimizer context for plain identity
  hashes, private task ids and long private lines (REQ-005), extending the SPEC-049
  `check_context` rule. It cannot detect paraphrase.

## Technical context

- Language and dependencies: Python standard library only; tests use `unittest`.
- Formats: versioned JSON schemas under `schemas/0.3.0-experimental/`, interpreted
  by the validator in `agent_braid/harness_task_corpus.py`.
- Inputs: local Git history of this repository, read only; no network, no model, no
  container.
- Interpreter: the inventory records the interpreter it ran under (Python 3.13.11 in
  `evidence/t005-inventory.json`, which also records a pass on 3.9.6 for its tests).
- Compatibility: the SPEC-049 `harness_verification` partitions and D1 to D3 rules
  stay as merged; new modules are additive and nothing imports them outside their
  tests (see Rollback).
- Private store: a local directory outside the repository (OD-3, ADR 0018).

## Task construction (owner decision 2026-12-13)

- The initial state is the fixing change's parent plus `tests.patch` (its non-code
  paths); `reference-solution.patch` holds its code paths and rebuilds the fix tree.
- The statement is the change title without type, scope and number plus the
  fail-to-pass ids; the family is the title's scope or `unscoped`; the canary id is
  issued once.
- The resource budget is 900 s, 1 CPU, 2048 MiB memory and 1024 MiB disk.
- QA runs on the pinned host (Linux, Python 3.13), serially; a flaky oracle rejects.
- A task with more than 256 pass-to-pass ids is rejected as not expressible; the
  schema is unchanged. Source: `evidence/owner-decisions-20261213.md`.

Amendment of 2026-12-13 (OD-8, OD-9; the first bullet and the statement bullet above
are superseded where they differ):

- `tests.patch` holds test paths only (under `tests/`, plus any other non-code path in
  a `fixtures` directory); docs, specs, evidence, changelogs and markdown
  outside `tests/` are dropped from both patches and listed in the build report. The
  rebuild check compares the solved tree with the fix tree except the dropped paths.
- The fail-to-pass ids are observed (counted-failing on the initial state, passing on
  the solved state) over every test module the change adds or modifies, not copied from
  the inventory; both are recorded in the build report.
- The statement says the listed tests fail and must pass, lists the title and the
  first sentence of each bullet of the fix commit's message body, and appends the task's lines
  of `corpus/statement-addenda.json` (the `pr-1376` HMAC domain strings, OD-9) under
  "Required interface details", all through the leak check.
- `corpus/selection-rule.md` stays frozen (it admits candidates only).
- OD-10 (2026-12-13): construction counts `assertion`, `code-error` and `test-error`
  on the initial state as fail-to-pass when the test passes on the solved state; a
  `test-error` on both sides and `collection-setup` stay out. The set is local to
  `scripts/har_corpus_tasks.py`; the frozen inventory is unchanged.
- OD-11 (2026-12-13): a dropped path whose SHA-256 at the fix commit appears literally
  in the solution patch is kept in `tests.patch` as a fixture.
- OD-13 (2026-12-13): `scripts/har_task_qa.py ablation` removes each hunk of
  `reference-solution.patch` alone from an OD-12b seeded tree and runs every oracle test
  once; per task it records graded, ungraded, inapplicable and graded-by-import hunks
  and the ungraded fraction (descriptive, never a status change, a lower bound on
  gaps). Evidence: `evidence/t009-ablation.json`; the T016 freeze packet cites it.
- OD-12b (2026-12-13) supersedes OD-12's one-commit seed: the tree's repository holds
  the real history up to the initial commit plus one deterministic seed commit with
  `tests.patch`, from a scratch task-only history (fetched by SHA, no alternates to the
  source, deleted afterwards); a fail-closed leak check (fix commit absent, reachable
  commits equal to the ancestors plus the seed, one ref, no remote in the reflog) runs
  in every seeded tree.
- OD-12 (2026-12-13): every build and grading tree is seeded as a local git repository
  with one deterministic commit after `tests.patch` and before the solution (fixed
  identity, date and message, `-c` config only, no remote or network), so tests that
  read git see the task's files; `.git` is excluded from digests and restores. OD-12a
  records that `pr-1026` is accepted although `view_serve` has no direct regression
  guard (its module fails at import before the fix).
- OD-14 (2026-12-15): a task is accepted when its oracle discriminates the central
  behaviour even if some stated behaviour is ungraded; every task is labelled `clean` or
  `with-gap` with the cause, the label changing no `qaStatus`. SPEC-083 reports every
  result on the whole corpus and on the clean subset, and a conclusion holds only if it
  holds in both. The labels go with the T012 adjudication and the T016 freeze packet.
  Note 2026-12-23 (decision S08x-D8, `evidence/delegated-decisions-20261222.md`): OD-31
  (2026-12-16, spec.md) supersedes the reporting rule of this entry. SPEC-083 reports on the
  whole corpus, on the analysis subset and on the clean subset; a conclusion holds only if it
  holds on the whole corpus and on the analysis subset, and the clean subset is descriptive.
- OD-15 (2026-12-15): `scripts/har_corpus_tasks.py` keeps in `tests.patch` a dropped
  path that an inventory fail-to-pass test cannot pass without (`read_fixtures`: restore
  every dropped path in a copy of the solved tree, then leave one out at a time; the
  observed oracle lacks the test, restoring the path restores it). An unread path, and a
  path whose parent version suffices, stay dropped. `pr-1134` and `pr-524` are rebuilt;
  `pr-526` is accepted with a `with-gap` class like `pr-1026` (OD-12a).
- OD-16 (2026-12-15): `pr-1397`, `pr-1048` and `pr-959` are kept; each reference defect
  is recorded in the adjudication and develop is fixed in a separate pull request; the
  frozen reference solution is never edited.
- OD-17 (2026-12-15): `pr-1428` and `pr-1649` stay as `with-gap: partial-leak`, outside
  the clean subset.
- OD-18 (2026-12-15): the "Required interface details" addendum rule applies uniformly;
  the interface constants that the `pr-1348` oracle pins are in
  `corpus/statement-addenda.json` and the task is rebuilt.

## Constitutional check

| Article | Obligation | How the plan meets it |
|---|---|---|
| 0 | No claim beyond evidence; negative results valid | H1 (yield) is a hypothesis; a yield below 20 is a feasibility result |
| 9 | Experiments generate counterexamples | Exploit probes and the exploit agent are counterexample searches against each verifier; a passing exploit is a recorded result |
| 13 | Evidence method and domain explicit | Each task states origin, oracle kind, reviewer kind (human or model) and QA status |
| 14 | Evidence, not verdicts | Records expose hashes, configuration and infra counts; no verdict is computed here |
| 19 | Real, measurable problem | Tasks come from real regressions fixed in this repository |
| 20 | Analysis and execution separate | No execution; `executionAuthorization` false; runs belong to SPEC-084 |
| 23, 24 | Semantics before production | Formats and rules are reviewed before validators or tasks exist |

No MUST conflict found. One SHOULD deviation was accepted under OD-4 (T001): two
model reviewers from different vendors with owner adjudication, instead of two human
auditors.

## Affected files for the later code phase (named, not edited)

- New: `schemas/0.3.0-experimental/harness-task.schema.json`,
  `harness-corpus-manifest.schema.json`, `harness-task-qa.schema.json`,
  `harness-trial-record.schema.json`.
- New: `agent_braid/harness_task_corpus.py` (record, manifest, partition and private
  scan validation), `agent_braid/harness_trials.py` (trial record, infra taxonomy,
  run-id register, summary bounds).
- New: `scripts/har_corpus_inventory.py` (read-only Git history inventory),
  `scripts/har_task_qa.py` (oracle, no-op and exploit probes, local only).
- New tests: `tests/test_harness_task_corpus.py`, `tests/test_harness_trials.py`,
  `tests/test_har_task_qa.py`.
- Read, not changed: `agent_braid/harness_verification.py` (`PARTITIONS`,
  `selection_view`, `check_context`) unless the owner approves adding
  `private-holdout` there; frozen SPEC-049 records stay byte-identical.
- Spec data: `specs/082-harness-task-qa-infra-controls/corpus/` (public tasks and
  manifest) and `evidence/`.

## Phases

1. **P0 review.** Owner review (T001) and Codex review (T002).
2. **P1 formats.** Schemas and validators with negative controls (T003–T004).
3. **P2 corpus.** Selection rule freeze, inventory, lineage and partition, private
   store, task construction (T005–T008).
4. **P3 QA.** Oracle and no-op, exploit probes, exploit agent, reviews, contamination
   record (T009–T013).
5. **P4 infra controls.** Trial records, taxonomy and bounds on synthetic fixtures
   (T014–T015).
6. **P5 freeze and handoff.** Corpus freeze record to SPEC-083 and SPEC-084 (T016).

## Validation profile

- This PR: `python3 -m scripts.validate_spec_kit` and the `quick` profile per
  [VALIDATION_PROFILES.md](../../docs/development/VALIDATION_PROFILES.md); the CI
  `validate` aggregate on the PR head is the `pr` evidence.
- Code phase: targeted tests for the new modules, then `quick`; `pr` through CI.
  New schemas and `agent_braid/harness_*` paths may escalate to the full suite; use
  the escalation the path map reports.
- QA runs and reviews are separate evidence. A passing profile is not QA, not human
  review and not approval.

## Rollback

Documentation only: revert the PR. Code phase: the modules are additive and nothing
imports them outside their tests; revert removes them. The private store is deleted
by the owner; its hashes in the public manifest then refer to nothing, which the
manifest records as `withdrawn`.

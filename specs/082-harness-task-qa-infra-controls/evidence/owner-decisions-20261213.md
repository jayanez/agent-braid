# SPEC-082: owner decisions on T008 to T013 (2026-12-13)

The owner answered the open questions of the T008 to T010 run in the orchestrator
session on 2026-12-13. Answer labels are quoted verbatim. This record authorizes no run
and no execution (`executionAuthorization` false). It names no private task, path or
salt. The same day the owner instructed that every verification runs on this repository
or on synthetic data and that the owner does no manual checks.

| Item | Answer (verbatim label) | What it means |
|---|---|---|
| 1. `passToPass` above 256 ids | "Rechazarlas como no expresables (Recomendado)" | `pr-1074` and `pr-1084` are rejected as not expressible under the frozen task schema (`testIds` maxItems 256). The schema does not change. This is a recorded limit of the corpus, not a QA result of a built task. |
| 2. Resource budget | "Aceptar la propuesta (Recomendado)" | `timeoutSeconds` 900, `cpus` 1, `memoryMiB` 2048, `diskMiB` 1024 for every task. |
| 3. Conventions | "Aceptarlas (Recomendado)" | The statement (the fixing change title without type, scope and number, plus the fail-to-pass ids), `family` (the conventional-commit scope, or `unscoped`), the initial-state commit (the fix's parent, with `tests.patch` applied on top) and the canary id (`braid-082-` and 24 random hex characters, kept on rebuild) are as defined in `scripts/har_corpus_tasks.py`. |
| 4. Host and flakiness | "Oráculo fijado al host de QA y flaky = rechazo (Recomendado)" | The oracle is pinned to the QA host (Linux, Python 3.13). Oracle and probe runs use no parallelism. QA was rerun serially; any remaining oracle failure rejects the task (REQ-006). `pr-1049` stays rejected. |
| 5. T012 order | "Claude aquí y Codex después (Recomendado)" | The Claude half of the OD-4 review runs in this session, the Codex half and the owner adjudication follow later. |

## How the answers were applied

- Item 1: both tasks are `rejected` in the manifest with no task record; the limit is in
  `evidence/t008-tasks.json`.
- Item 2: unchanged from the values built into the task records.
- Item 3: recorded as a dated decision in `spec.md` (REQ-002) and `plan.md`.
- Item 4: `scripts/har_task_qa.py run --jobs 1` over every built public task; results in
  `evidence/t009-oracle.json` and `evidence/t010-probes.json`.
- Item 5: see `evidence/t012-claude-half.json`.

## Limits

- The owner decides as owner, not as an independent reviewer.
- A pinned QA host means a task that depends on another host is rejected, not repaired.

## Amendment of the construction rule (2026-12-13, after the blind Claude review)

The blind Claude review of the 27 public tasks (`corpus/reviews/claude/`, now superseded
under `corpus/reviews/claude/superseded-20261213/`) found three construction defects in
`scripts/har_corpus_tasks.py`: the oracle's fail-to-pass ids came from the frozen inventory
and omitted tests the change itself adds or changes; the statement said that one behaviour
was wrong although a change often alters several; and `tests.patch` carried every non-code
path (documentation, specifications, evidence, changelogs), which leaks the fix narrative.
The owner answered in the orchestrator session, labels quoted verbatim. This record
authorizes no run and no execution (`executionAuthorization` false).

| Item | Answer (verbatim label) | What it means |
|---|---|---|
| 6. Construction defects | "Enmendar y reconstruir (Recomendado)" | The construction is amended (OD-8 in `spec.md`) and the 27 public tasks are rebuilt, then T009, T010 and T013 are rerun on the rebuilt tasks. `pr-1074` and `pr-1084` stay rejected as not expressible; `pr-1049` stays rejected; the frozen manifest assignment does not change. |
| 7. `pr-1376` HMAC domains | "Dar las cadenas (Recomendado)" | The `pr-1376` statement gives the exact HMAC domain strings the oracle requires, through the per-task statement addendum (OD-9 in `spec.md`; `corpus/statement-addenda.json`). They are interface constants, not solution logic. |

The pinned selection rule (`corpus/selection-rule.md`, frozen by SHA-256) is not edited:
it admits candidates only and its steps 7 and 8 describe the inventory's pre-fix state.
The amendment applies to task construction, not to admission.

## Rulings after the rebuild QA (2026-12-13)

The owner answered three questions raised by the rebuilt-corpus QA (`evidence/t009-oracle.json`,
`evidence/t008-tasks.json`). Labels verbatim. This record authorizes no run (`executionAuthorization` false).

| Item | Question and evidence | Answer (verbatim label) | What it means |
|---|---|---|---|
| 8. `pr-1049` | Item 4 above said it stays rejected. Under the observed oracle (OD-8) it passes oracle 3 of 3 with a failing no-op: 6 fail-to-pass and 103 pass-to-pass; the 46 inventory ids that failed on this host were macOS-only and no longer count. | "Readmit (Recommended)" | Its `qa-incomplete` status is an owner-confirmed readmission; it supersedes "stays rejected" in item 4. |
| 9. `pr-782` | Oracle run 2 of 3 failed one pass-to-pass test (`test_harness_lab.ChildFailureTests.test_timeout_is_interrupted_and_group_is_settled`) in the serial rerun; the same test failed in the earlier parallel run. | "Reject, per the rule (Recommended)" | Rejected as flaky (item 4, REQ-006); manifest, task record and QA record read `rejected`. |
| 10. `pr-1428` | The observed oracle has 1 fail-to-pass test (9 in the inventory; 8 need documentation or specification files that `tests.patch` no longer carries). | "Keep, review decides (Recommended)" | The task is kept; the T012 blind review decides whether 1 fail-to-pass test is adequate. |

## Rulings after the blind review of the rebuilt corpus (2026-12-13)

The blind Claude review of the OD-8 corpus accepted 23 tasks, rejected `pr-1069`,
`pr-1078` and `pr-1134` as oracle-too-thin, and left `pr-1428` to the owner. Labels
verbatim. This record authorizes no run (`executionAuthorization` false).

| Item | Question and evidence | Answer (verbatim label) | What it means |
|---|---|---|---|
| 11. `test-error` rule | Tests that cannot run before the fix (their helper is missing) are classed `test-error`, which the construction did not count, so the oracles of the thin tasks lacked tests that fail before and pass after. | "A: Contar test-error→pass (Recomendado)" | OD-10 in `spec.md`: `test-error` on the initial state and pass on the solved state is fail-to-pass; `test-error` on both sides and `collection-setup` stay out. |
| 15. Real history | The blind review of `pr-1348` found 5 tests that run `git show 8f63c606:<skill>`; that commit is an ancestor of the initial commit, so with OD-12's one-commit seed they fail on both sides and 3 parts of the fix go ungraded. | "A: Real history (Recommended)" | OD-12b in `spec.md`: the tree's git repository holds the real history up to and including `preFixCommit` and nothing else, with `tests.patch` as one deterministic seed commit; the fix commit and every non-ancestor commit are unreachable and absent. |
| 13. `pr-1026` | The blind review of the OD-10/OD-11 corpus accepted 26 tasks and left this one to the owner: its `test_view_serve` module fails at import before the fix, so it is `collection-setup` and its 93 tests are not graded; `view_serve` has no direct regression guard. | "Accept, note the gap (Recommended)" | OD-12a in `spec.md`: accepted, gap recorded here and in the T012 note; the review file is not changed. |
| 14. QA host | `pr-1348`: 6 new tests and 5 regression tests read the code through git, but the QA and build trees are exports with no `.git` directory, so they fail on both sides and drop out of the oracle. | "Yes, git in the trees (Recommended)" | OD-12 in `spec.md`: every build and grading tree is seeded as a local git repository with one deterministic commit. |
| 12. `pr-1428` | The observed oracle has 1 fail-to-pass test; the other 8 inventory ids read a file that OD-8 dropped, and the reference solution pins that file's content. | "Keep the file as a fixture (Recommended)" | OD-11 in `spec.md`: a dropped path whose SHA-256 at the fix commit appears in the solution patch stays in `tests.patch`. |

## Ruling on the ungraded-hunk measurement (2026-12-13)

A review of `pr-1348` removed parts of its reference solution one at a time; for 9 of 27
parts every oracle test still passed (for example, the script never calls the new helper
`merge_evidence`). The owner decided how to treat this. Label verbatim. This record
authorizes no run (`executionAuthorization` false).

| Item | Question and evidence | Answer (verbatim label) | What it means |
|---|---|---|---|
| 16. Ungraded fraction | Whether to reject tasks whose reference solution has parts no oracle test grades, or to measure it. Evidence: 9 of 27 parts of `pr-1348` are ungraded. | "Measure on the whole corpus, descriptive (Recommended)" | OD-13 in `spec.md`: measure the ungraded-hunk fraction for every `qa-incomplete` task; descriptive only, no task is rejected because of it. |

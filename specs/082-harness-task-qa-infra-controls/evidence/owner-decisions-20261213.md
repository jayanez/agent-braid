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

## Rulings after the OD-4 cross review (2026-12-14/15)

The OD-4 cross review of the 27 public tasks is complete: the blind Claude review
(`corpus/reviews/claude/`: 26 accept, 1 needs-owner), the blind Codex review
(`corpus/reviews/codex/`: 22 reject, 5 accept; the two reviews disagree on 22 tasks and agree
on `pr-1318`, `pr-1357`, `pr-1376`, `pr-1380` and `pr-1488`, all accept) and the two
cross-critiques (`corpus/reviews/cross-critiques/claude-on-codex/`: 21 accept, 6 needs-owner;
`corpus/reviews/cross-critiques/codex-on-claude/`: 18 accept, 3 reject, 6 needs-owner). The owner
answered five questions in chat on 2026-12-14 and 2026-12-15. Labels verbatim. This record
authorizes no run (`executionAuthorization` false). It fixes the acceptance bar and four
task-level questions; it does not decide a review verdict by itself.

| Item | Question and evidence | Answer (verbatim label) | What it means |
|---|---|---|---|
| Q1. Acceptance bar | Which bar decides a task when the reviews split (Codex rejects 22 of 27 on gaps in what the oracle grades; Claude accepts 26)? Evidence: the 22 disagreements between `corpus/reviews/claude/index.json` and `corpus/reviews/codex/index.json`, and the policy disagreements in `corpus/reviews/cross-critiques/claude-on-codex/pr-1048.json`, `pr-959.json` and `pr-1348.json` and in `corpus/reviews/cross-critiques/codex-on-claude/pr-1348.json`. | "C: gap class + double analysis (Recommended)" | OD-14 in `spec.md`: a task is accepted when its oracle discriminates the central behaviour, even if some stated behaviour is ungraded. Every task is labelled `clean` or `with-gap`, with the cause. SPEC-083 reports every result on the whole corpus and on the clean subset; a conclusion holds only if it holds in both. |
| Q2. Tests that can never pass | A test that `tests.patch` adds needs a non-test data file that OD-8(b) dropped, so it fails on both trees and falls outside the oracle (`pr-1134`: `founder-decisions-20261106.json`; `pr-524`: `github-tracking.json` and the specs/045 T007 owner disposition); `pr-526`'s resource-catalogue module fails at import before the fix. Evidence: `corpus/reviews/cross-critiques/claude-on-codex/pr-1134.json`, `pr-524.json` and `pr-526.json` (all `needs-owner`; for `pr-526` the recommendation is the OD-12a treatment) and `corpus/reviews/cross-critiques/codex-on-claude/pr-1134.json`, `pr-524.json`. | "Extend OD-11 + pr-526 with gap (Recommended)" | OD-15 in `spec.md`: OD-11 is extended, so a non-code data file that a test in `tests.patch` reads stays in `tests.patch` as a fixture (`pr-1134`, `pr-524`); `pr-526` is accepted with a `with-gap` class like `pr-1026` under OD-12a. `pr-1134` and `pr-524` are rebuilt and their reviews superseded. |
| Q3. Reference defects | The historical fix is itself defective on an input no test covers: `pr-1397` turns a fail-closed `unknown-event-type` into an uncaught `TypeError` for a list or object subtype (still on develop); smaller gaps in `pr-1048` (`_locate` drops a multiline finding from the diagnostic report) and `pr-959` (`credential_values` skips silently). Evidence: `corpus/reviews/cross-critiques/claude-on-codex/pr-1397.json` (`needs-owner`), `pr-1048.json` and `pr-959.json` (`accept`; the second asks to record the gap "in the adjudication"). | "Accept, record and fix develop (Recommended)" | OD-16 in `spec.md`: `pr-1397`, `pr-1048` and `pr-959` are kept; each reference defect is recorded in the adjudication; develop is fixed in a separate pull request; the frozen reference solution is never edited. |
| Q4. Leaks | The `tests.patch` of `pr-1428` and `pr-1649` quotes a line of the reference verbatim (`pr-1649`: the guard `_require(type(executor) is ContainedExecutor, "executor-not-contained")`; `pr-1428`: text inside the hash-pinned fixture, which cannot be redacted without breaking the pin). Evidence: `corpus/reviews/cross-critiques/claude-on-codex/pr-1649.json` (`needs-owner`) and `pr-1428.json` (`accept`), `corpus/reviews/cross-critiques/codex-on-claude/pr-1649.json` (`reject`) and `pr-1428.json` (`needs-owner`). | "Partial leak, outside the clean subset (Recommended)" | OD-17 in `spec.md`: `pr-1428` and `pr-1649` stay, classed `with-gap: partial-leak`, and are outside the clean subset. |
| Q5. `pr-1348` | The oracle pins interface constants (`resume-diverged`, `source-unavailable`, `seed-source-mismatch`) that its statement does not give, although the "Required interface details" rule applies when an oracle pins a constant. Evidence: `corpus/reviews/cross-critiques/codex-on-claude/pr-1348.json` (`needs-owner`), `corpus/reviews/cross-critiques/claude-on-codex/pr-1348.json` (`accept`, a policy disagreement) and `corpus/reviews/codex/pr-1348.json`. | "Add the addendum and rebuild (Recommended)" | OD-18 in `spec.md`: the addendum rule applies uniformly. The interface constants that the `pr-1348` oracle pins are added to `corpus/statement-addenda.json` and the task is rebuilt. |

## Limits of the 2026-12-14/15 rulings

- The owner decides as owner, not as an independent reviewer. The rulings change the acceptance
  bar and the construction of three tasks (`pr-1134`, `pr-524`, `pr-1348`); the reviews of those
  three are superseded under `corpus/reviews/*/superseded-20261215/` and are not rewritten.
- A `with-gap` label is a property of the task, not a rejection; it does not change `qaStatus`.

## Rulings after the 2026-12-16 cross-critiques

Evidence: the supplementary Codex pass (`corpus/reviews/codex-supplementary/`, 27 of 27:
26 reject, 1 accept; seven verdicts differ from the canonical ones), the critiques of the
three rebuilt tasks (`corpus/reviews/cross-critiques/codex-on-claude/` and
`claude-on-codex/`, `pr-1134`, `pr-524`, `pr-1348`) and the Claude critiques of the seven
supplementary disagreements (`corpus/reviews/cross-critiques/claude-on-codex-supplementary/`).
The owner answered four questions in chat on 2026-12-16. Labels verbatim. This record
authorizes no run (`executionAuthorization` false).

| Item | Question | Answer (verbatim label) | What it means |
|---|---|---|---|
| Q1. Addendum for `pr-524`, `pr-1376` | The oracles pin constants the addenda omit (OD-18). | "Añadir anexo y reconstruir (Recomendado)" | OD-19 in `spec.md`. |
| Q2. `pr-1348` addendum line 1 | The line contradicts a pass-to-pass test. | "Reformular la línea y reconstruir (Recomendado)" | OD-20 in `spec.md`. |
| Q3. `pr-1134` fixture | Partial leak under OD-17, or not? | "Aceptar con with-gap, no es fuga (Recomendado)" | OD-21 in `spec.md`. |
| Q4. Supplementary disagreements | `pr-1318`, `pr-1357`, `pr-1380`, `pr-1488`, `pr-462`. | "Aceptar con etiqueta with-gap (Recomendado)" | OD-22 in `spec.md`. |

The three rebuilt tasks (`pr-524`, `pr-1376`, `pr-1348`) need new blind reviews and critiques
before T012 can close; their current records move to a superseded folder unedited.

## Rulings before the adjudication (2026-12-16)

After the cross-critiques of the rebuilt tasks, the verdict matrix of the 27 public tasks left
four questions that no earlier ruling settles. The owner answered them in chat on 2026-12-16.
Labels verbatim; no run is authorized (`executionAuthorization` false).

| Item | Question | Answer (verbatim label) | What it means |
|---|---|---|---|
| Q5. Uniform addendum | `pr-1013` pins a constant its statement omits (`cross-critiques/codex-on-claude/pr-1013.json`); others may too. | "Auditar las 27 y reconstruir (Recomendado)" | OD-23 in `spec.md`. |
| Q6. `pr-1078` | Oracle requires implementation forms (`cross-critiques/codex-on-claude/pr-1078.json`). | "Aceptar con with-gap (Recomendado)" | OD-24 in `spec.md`. |
| Q7. `pr-1477` | Requirements only in the tests (`cross-critiques/codex-on-claude/pr-1477.json`). | "Aceptar con with-gap (Recomendado)" | OD-25 in `spec.md`. |
| Q8. `pr-1077`, `pr-1069` | Weak oracle; host-limited oracle (`cross-critiques/codex-on-claude/pr-1077.json`, `claude-on-codex/pr-1069.json`). | "Aceptar ambas con with-gap (Recomendado)" | OD-26 in `spec.md`. |

| Q9. Scope of OD-23 | The audit (`evidence/t012-od23-audit/`) finds pinned constants missing from 12 statements; some are private names or exact reference lines, and the audit is not exhaustive. | "Anexo solo de interfaz pública (Recomendado)" | OD-27 in `spec.md`. |
| Q10. Missed public constants | `pr-1026`, `pr-668`, `pr-959` (`cross-critiques/codex-on-claude/` and `claude-on-codex/` of 2026-12-16). | "with-gap y fuera del limpio (Recomendado)" | OD-28 in `spec.md`. |
| Q11. Disclosures | `pr-1049` sandbox rules in `tests.patch`; `pr-668` single-`lstat` bullet. | "Fuga parcial, fuera del limpio (Recomendado)" | OD-29 in `spec.md`. |
| Q12. `pr-1069` | Supervisor integration ungraded. | "Aceptar fuera del limpio (Recomendado)" | OD-30 in `spec.md`. |

For Q10 to Q12 the owner's first answer was "Qué nos proporciona más precisión y fiabilidad?
Pregunta interactiva de nuevo", read as a criterion and a request to re-ask, not a decision.
| Q13. Clean subset of one | OD-14 leaves one clean task (draft `corpus/gap-classes.json`). | "Dos niveles, preregistrados ya (Recomendado)" | OD-31 in `spec.md`. |
| Q14. Superseded evidence and new defects | Draft adjudication `unresolved` U1, U2, U3, U6. | "Registrar lo reproducido (Recomendado)" | OD-32 in `spec.md`. |
| Q15. Consistency | Draft adjudication `unresolved` U4, U5. | "Sí, mismo trato (Recomendado)" | OD-33 in `spec.md`. |

After the 2026-12-16 supersessions, the live supplementary index holds 13 records (see `corpus/reviews/codex-supplementary/index.json`).

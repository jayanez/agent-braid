# Owner rulings that bind a SPEC-082 T012 cross-critique

Built on 2026-12-16 for the cross-critiques of pr-1134, pr-524 and pr-1348 run with
`critique.py`. It quotes, unedited, the construction and acceptance rulings OD-8 to
OD-18 from `spec.md` and the section "Rulings after the OD-4 cross review" from
`evidence/owner-decisions-20261213.md`. It grants no authority.

This copy has one relative link rewritten so it resolves from this folder. The bytes the
critics read (SHA-256 5141d151d1d42b5c37a5e17575426ce29800b9303c82d14729a9c2c287dbf579, the
`policy.sha256` cited by every critique) are kept unchanged in `policy-20261216.txt`.

## spec.md, OD-8 to OD-18

- **OD-8 Task construction amendment (2026-12-13).** Answer "Enmendar y reconstruir
  (Recomendado)" ([record](../../../evidence/owner-decisions-20261213.md)), after the blind
  Claude review found systemic construction defects. This amends the construction
  conventions above and supersedes them where they differ; the conventions on family,
  canary, resource budget, pinned host and the 256-id limit stand. (a) The
  fail-to-pass ids are the tests of every test module the change adds or modifies
  (the union of the change's `tests/test_*.py` paths and the inventory's modules) that
  are counted-failing (`assertion` or `code-error`) on the initial state and pass on
  the solved state, minus skip-guarded ids; pass-to-pass ids are those passing on both
  over the same modules. The inventory's fail-to-pass ids are recorded next to the
  observed ones in the build report; a difference is recorded, not hidden. (b)
  `tests.patch` holds only test paths: those under `tests/` (fixtures included) and
  any other non-code path with a `fixtures` directory component (for example
  `specs/NNN-x/fixtures/...`), because a test reads them. Every other non-code path
  (`docs/`, `specs/`, evidence, changelogs, markdown outside `tests/`) is dropped from both patches and listed in the build report and the
  evidence. The rebuild check becomes: the parent tree plus both patches equals the fix
  tree on every path except the dropped ones; a differing code path refuses. The task
  record has no field for dropped paths (the frozen schema does not change). (c) The
  statement no longer says that one behaviour is wrong: it says the tests below fail and
  must pass, lists the title and the first sentence of each bullet of the fix commit's
  message body (at most 8 items; no `chore`, `docs` or `test` entries, no file name, no
  item over 200 characters, no line of 40 or more characters of the solution), and appends the lines of `corpus/statement-addenda.json`
  for the task under "Required interface details", through the same leak check. `pr-1074`
  and `pr-1084` stay rejected as not expressible; `pr-1049` is readmitted (owner, "Readmit
  (Recommended)", 2026-12-13) and `pr-782` is rejected as flaky; the frozen
  manifest assignment is unchanged. The pinned selection rule is not edited: it admits
  candidates only. T009, T010 and T013 evidence invalidated by the rebuild is regenerated;
  the blind Claude review of the earlier construction is superseded.
- **OD-9 `pr-1376` statement gives the HMAC domain strings (2026-12-13).** Answer "Dar
  las cadenas (Recomendado)". The oracle of `pr-1376` pins one pseudonym per name kind,
  so the statement states the exact domain strings (interface constants, not solution
  logic) through the OD-8 addendum.
- **OD-10 `test-error` counts at construction (2026-12-13).** Answer "A: Contar
  test-error→pass (Recomendado)". Task construction counts a test classed
  `test-error` on the initial state that passes on the solved state as fail-to-pass,
  like `assertion` and `code-error` (a test that cannot even run before the fix, for
  example because a helper it calls is missing). A `test-error` on both sides stays
  out of both lists; `collection-setup` (import or setUp errors) stays excluded. The
  set is local to `scripts/har_corpus_tasks.py`; the frozen inventory and its pinned
  selection rule are history and are not changed, and the build report keeps the
  fields that compare the observed oracle with the inventory's.
- **OD-11 Hash-pinned fixtures stay in `tests.patch` (2026-12-13).** Answer "Keep the
  file as a fixture (Recommended)" (for `pr-1428`). A path that OD-8 would drop is kept
  in `tests.patch` as a fixture when the reference solution pins its content: the
  file's SHA-256 at the fix commit appears literally in the solution patch.
- **OD-12 Trees are seeded as local git repositories (2026-12-13).** Answer "Yes, git
  in the trees (Recommended)" (for `pr-1348`, whose tests read the code through git
  while the exported trees have no `.git` directory). Every build tree and every
  grading tree is seeded as a local git repository with one deterministic commit of its
  state, made after `tests.patch` is applied and before the solution: a fixed author,
  committer, date and message, `-c` configuration only (no global or system
  configuration, no remote, no network). The initial and solved trees are seeded the
  same way, so a test that reads git sees the task's own files, and the solution shows
  as uncommitted changes, as an agent's tree does. `.git` is excluded from tree
  digests and from protected-path restoration.
- **OD-12b Real history in the trees (2026-12-13).** Answer "A: Real history
  (Recommended)", after the blind review of `pr-1348` found 5 tests that run
  `git show <ancestor of the initial commit>:<file>`, which fail on both sides with a
  one-commit seed. OD-12b supersedes OD-12's one-commit seed: the tree's git
  repository holds the real history up to and including the task's initial commit
  (`preFixCommit`) and nothing else, with `tests.patch` committed as one deterministic
  seed commit on top (same fixed identity, date and message). The history comes from a
  scratch task-only repository fetched by SHA over the local transport (no `--shared`,
  alternates or `--reference` against the source), deleted after the build and QA. The
  fix commit and every commit that is not an ancestor of the initial commit are
  unreachable and absent as objects; a leak check fails closed in every seeded tree and
  its result is recorded in the build report and the QA records.
- **OD-13 Ungraded-hunk measurement (2026-12-13).** Answer "Measure on the whole
  corpus, descriptive (Recommended)", after a review of `pr-1348` removed parts of its
  reference solution one at a time and found that for 9 of 27 parts every oracle test
  still passed. For each `qa-incomplete` public task, a part is one hunk of
  `reference-solution.patch` (git's default diff hunks). Per task the hunk's status is
  recorded: `graded` if removing it alone makes at least one oracle test fail,
  `ungraded` otherwise, and `inapplicable` (the reduced patch does not apply) or
  `graded-by-import` (a test module fails to import) kept apart from both. The
  per-task ungraded fraction is the ungraded hunks divided by all hunks. It is
  descriptive only: it never changes `qaStatus` and rejects no task, and it is
  reported in the T009 evidence (`evidence/t009-ablation.json`) and the T016 freeze
  packet. Hunk-level ablation is a lower bound on gaps: a hunk can mix graded and
  ungraded code, and a graded hunk may be graded by one test only. Trees follow
  OD-12b; work is capped at 200 hunks per task (deterministic stride sample above it).
- **OD-12a `pr-1026` accepted with a recorded gap (2026-12-13).** Answer "Accept, note
  the gap (Recommended)". Before the fix `test_view_serve` fails at import
  (`collection-setup`), so its 93 tests are not graded; the task is accepted and
  `view_serve` has no direct regression guard in this task.
- **OD-14 Acceptance bar: gap class and double analysis (2026-12-15).** Answer "C: gap
  class + double analysis (Recommended)", after the blind Claude and Codex reviews and the
  two cross-critiques disagreed on 22 of 27 tasks (`evidence/owner-decisions-20261213.md`,
  "Rulings after the OD-4 cross review"). A task is accepted when its oracle discriminates
  the central behaviour of the fix, even if some stated behaviour is ungraded. Every task
  is labelled `clean` or `with-gap`, with the cause (for example `ungraded-hunk`,
  `collection-setup`, `reference-defect`, `partial-leak`). The label describes the task and
  changes no `qaStatus`; a task with a `with-gap` label is not rejected for it. SPEC-083
  MUST report every result on the whole corpus and on the clean subset (the tasks labelled
  `clean`), and a conclusion holds only if it holds in both. The label is written with the
  owner adjudication of T012 and cited in the T016 freeze packet; it adds no field to the
  frozen task schema.
- **OD-15 Read data files stay in `tests.patch` (2026-12-15).** Answer "Extend OD-11 +
  pr-526 with gap (Recommended)". OD-11 is extended: a non-code data file that a test in
  `tests.patch` reads stays in `tests.patch` as a fixture, instead of being dropped by
  OD-8(b). Rule, deterministic and local to `scripts/har_corpus_tasks.py`
  (`read_fixtures`): when the inventory's fail-to-pass ids include tests that the observed
  oracle lacks (and that are not skip-guarded), the construction restores every dropped path
  to its fix-commit state in a copy of the solved tree and runs the test modules once. The
  missing ids that pass then depend on a dropped path. A dropped path is kept when
  restoring all the others but it makes one of those ids fail again (leave-one-out, paths in
  sorted order, no model, no network): a test reads it and fails only for want of it. The task is then rebuilt
  once with the kept paths in `tests.patch` (build report field `readFixtures`). A path no
  test reads is still dropped, and so is a path a test reads when the parent version of the
  file suffices (the literal-path rule was rejected: it would also move the documents that
  `pr-1013` and `pr-1026` merely read). The rule changed `pr-1134`
  (`founder-decisions-20261106.json`) and `pr-524` (`docs/development/github-tracking.json` and the
  specs/045 T007 owner disposition); the other 25 tasks are unchanged. `pr-526` is accepted
  with a `with-gap` class like `pr-1026` under OD-12a: its resource-catalogue module fails
  at import before the fix (`collection-setup`), so the resource profile binding is
  ungraded. The reviews of the changed tasks are superseded
  (`corpus/reviews/*/superseded-20261215/`), not rewritten.
- **OD-16 Reference defects are recorded, not edited (2026-12-15).** Answer "Accept,
  record and fix develop (Recommended)". `pr-1397`, `pr-1048` and `pr-959` are kept. The
  adjudication records each defect of the historical fix that no oracle test covers
  (`pr-1397`: a list or object event subtype raises an uncaught `TypeError` instead of
  failing closed with `unknown-event-type`; `pr-1048`: `_locate` drops a multiline
  finding from the diagnostic report; `pr-959`: `credential_values` skips silently).
  develop is fixed in a separate pull request. The frozen reference solution is never
  edited; the tasks are labelled `with-gap: reference-defect` (OD-14).
- **OD-17 Partial leaks stay, outside the clean subset (2026-12-15).** Answer "Partial
  leak, outside the clean subset (Recommended)". `pr-1428` and `pr-1649` stay, classed
  `with-gap: partial-leak`, and are outside the clean subset: their `tests.patch` quotes
  a line of the reference solution verbatim (a guard in `pr-1649`; text of the hash-pinned
  fixture in `pr-1428`).
- **OD-18 The addendum rule applies uniformly (2026-12-15).** Answer "Add the addendum
  and rebuild (Recommended)". OD-9's per-task "Required interface details" apply to every
  task whose oracle pins an interface constant, not to `pr-1376` alone. The constants
  that the `pr-1348` oracle pins (refusal codes, message fragments, the refusal line and
  exit code, the journal `models` shape and the new keyword and helper names) are added to
  `corpus/statement-addenda.json` and the task is rebuilt through the same leak check.

## evidence/owner-decisions-20261213.md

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

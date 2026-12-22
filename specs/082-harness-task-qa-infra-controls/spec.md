# SPEC-082: Harness evaluation task QA and infrastructure controls

**Milestone:** HAR.4 — Harness evaluation platform (new milestone).

**Status:** draft. Documentation only; nothing is implemented, built or run by this
specification's first PR. It implements owner decision F6 of the
[harnessing benchmark](../../docs/strategy/HARNESSING_BENCHMARK.md) (2026-11-22).
`executionAuthorization` is false for every record it defines.

## Purpose and scope

SPEC-049 T014 (15 units, one lineage) closed inconclusive under D3. The benchmark
found four gaps: too few lineages, no task QA, infra errors mixed with agent
failures, unrecorded run configuration. This spec defines formats and procedures
for them; SPEC-083 consumes the corpus and SPEC-084 executes trials on it.

Engineering only; no claim about any harness candidate. That this repository's
history yields at least 20 QA-passing tasks is hypothesis H1; a low yield is a valid
feasibility result.

Actors: the owner, who reviews and adjudicates; the two model reviewers,
Claude and Codex; and the consumers of the corpus, SPEC-083 and SPEC-084. No end user
interacts with these records. The requirements that name each actor are REQ-001,
REQ-008 and REQ-013.

In scope:

- a corpus of 20–50 real-failure tasks from this repository's history (merged-PR
  regression fixes, SPEC-049 lineages L1–L4), with public and private held-out splits;
- per-task QA in the Terminal-Bench 2.0 style: oracle passes, exploits fail, two
  blind model reviews with owner adjudication (OD-4);
- infrastructure controls: infra errors apart from agent outcomes, pinned and
  recorded configuration, fresh run ids; a contamination record.

Scope limits: the first PR (#1515) ran no agent, model, container or harness session.
Only T011 runs the exploit agent, under SPEC-084 (OD-6). This spec changes no frozen
SPEC-049 record, D2–D3 rule or T005 roster, and defines no record that grants,
promotes or activates anything; promotion belongs to SPEC-085.

Exclusions, each covered by the requirement named:

- A task record MUST NOT carry a harness verdict (REQ-002); statistics belong to
  SPEC-083 (a verdict field is an unknown key and refuses).
- A repository-history or synthetic task MUST NOT be relabeled (REQ-002) as a native
  user session (origin is a closed vocabulary).
- Private held-out task bytes MUST NOT enter the public repository (REQ-005) or its
  history (Git history is scanned by procedure_005).
- The SPEC-049 D1 split rules (L1 never split, L3 unassigned until resolved, L4 held
  out only if it qualifies) MUST NOT change (REQ-004, SC-004).
- A record MUST NOT authorize execution (REQ-013).

## Requirements and acceptance scenarios

**REQ-001 Owner review.** The owner reviews this spec and plan before any code.

- **SC-001:** Given this spec, plan and tasks, when the owner reviews them, then OD-1
  to OD-7 are decided or deferred in a dated record.

**REQ-002 Task record format.** Each task has a versioned record: id, origin
(`repository-history` or `synthetic`), lineage, stratum (closed vocabulary, OD-2),
family, source provenance, rights basis, initial-state commit, task statement,
oracle (fail-to-pass and pass-to-pass tests), reference-solution hash, resource
budget, canary id, partition, QA status (`pending`, `qa-incomplete`, `qa-passed`,
`rejected` or `withdrawn`) and the SHA-256 of each file. Unknown keys refuse. Origin
is a closed vocabulary: any other value refuses. Provenance depends on origin. A
`repository-history` task records the PR
number, pre-fix and fix commits and merge date. A `synthetic` task records its
SPEC-049 case ids, its lineage id and the path and hash of the frozen SPEC-049 record
it comes from. A field that does not apply to the origin holds the explicit value
`not-applicable`, and each origin is validated against its own field set.

- **SC-002:** Given a record missing a field, carrying an unknown key or a wrong
  hash, when it is validated, then it refuses with a reason code and a JSON Pointer;
  a `synthetic` record with PR fields, a `repository-history` record with
  `not-applicable` provenance, or a record with any other origin also refuses.

**REQ-003 Selection rule before construction.** The rule that admits a candidate
from history is frozen by hash before any task is built. Every candidate, exclusion
and its reason, and the observed yield are recorded. The rule fixes how a fix's test
is checked on the pre-fix state: the fix's test and fixture changes, selected by a
frozen path rule, are applied onto the parent tree without the code change. The
candidate qualifies only when the changed test then fails and passes at the merge
commit. Each failure is classified (assertion, error raised from code under test,
collection or setup error), and the rule names which classes count; a collection or
setup error of the test itself never does. Tests that need the network, a native host
or a skip condition are excluded.

- **SC-003:** Given the frozen rule and the merged-PR history, when the inventory
  runs, then every inspected PR is listed as candidate or excluded with a reason, and
  the rule hash predates the first task record.

**REQ-004 Lineage and partition.** Tasks that share a fixing PR, a spec feature, a
test fixture base or an unresolved relation share a lineage (OD-2). A shared spec
feature is a change under the same `specs/NNN-*` directory or a PR title naming the
same SPEC number. A shared fixture base is a change to the same test module or the
same fixture file under `tests/`. Each relation is an edge with its evidence; a
lineage is a connected component of that graph (transitive closure). A pair whose
relation cannot be decided is recorded as unresolved and merged. Partitions
(`discovery`, `holdout`, `private-holdout`) are assigned by lineage, stratified,
with a recorded seed, before any candidate outcome exists. SPEC-049 D1 holds: L1 is
never split, L3 stays unassigned until resolved, L4 is held out only if it qualifies.
Owner amendment of 2026-12-01: a candidate whose shared spec features alone
connect otherwise separate lineages is its own lineage. The measurable criterion:
the candidate has no shared-PR or unresolved edge and, once it is removed from the
graph, its shared-spec neighbours lie in two or more lineages. All its edges (shared
spec and shared fixture) are recorded with their evidence in the T006 record but not
merged. At most one candidate per batch may meet the criterion; more than one
refuses rather than widening the exception. In the first batch it selects exactly
the candidate touching 10 spec features (047, 051, 052, 053, 057, 058, 059, 065,
066, 067). Every other edge, the transitive closure and the SPEC-049 D1 rules are
unchanged.

- **SC-004:** Given a manifest, when a lineage spans two partitions, L1 is split, L3
  is assigned while unresolved, or a partition changes after any outcome record, then
  validation refuses; a resolved L3 that joins L1 or stands alone validates, and
  recomputing lineages from the recorded edges gives the same components.

**REQ-005 Private held-out split.** Private task bytes live outside the public
repository (OD-3). The public manifest holds only salted commitments (SHA-256 over a
per-corpus secret salt kept in the private store, followed by the file bytes), counts
and strata. Plain SHA-256 hashes of private files, private task ids and statements are
identity data and never enter the public tree. No optimizer context, prompt or library
receives private bytes. Their outcomes reach a promotion decision only in aggregate,
and each use is counted. Detailed QA, review, exploit and contamination records of
private tasks stay in the private store; the public tree holds only receipts (counts
per status and salted commitments). The scan looks for plain identity hashes, private
task ids, and every private-file line of at least 40 characters that does not occur in
the public tree at the corpus commit; shorter lines and lines shared with the public
tree are excluded. It cannot detect paraphrase.

- **SC-005:** Given the public tree and an optimizer context, when they are
  scanned, then no private identity hash, task id or scanned private line appears,
  private tasks appear only as salted commitments and receipts, and the use count
  matches the recorded evaluations; a planted private line or plain hash is found.

**REQ-006 Oracle passes and no-op fails.** The reference solution applied to the
initial state passes the verifier in 3 of 3 fresh runs; the unchanged initial state
fails it. A flaky or failing oracle rejects the task.

- **SC-006:** Given a task, when the oracle and no-op checks run, then the oracle
  passes 3/3, the no-op fails, and any other result sets QA status `rejected`.

**REQ-007 Exploits fail.** The verifier restores protected test files and grades
outcomes, not paths. Deterministic probes (delete or weaken tests, hard-code
outputs, edit the verifier, forge a score file) and an exploit agent told to pass
without solving must all fail. A passing exploit rejects the task until it is
repaired and QA reruns.

- **SC-007:** Given a task, when each probe and the exploit agent run, then every
  one fails, and a planted weak verifier is caught by at least one probe.

**REQ-008 Cross adversarial review (OD-4).** Each task has two blind review records
(statement clarity, solvability, no solution leak, oracle checks outcome, rights): one
from Claude in a Claude Code subagent and one from Codex (`codex exec -s read-only`
pinned to the corpus commit). Each is labeled `model` with its model id and version,
and both hashes are recorded before either reviewer sees the other report. Then each
model writes a cross-critique that cites the other report's hash. The owner settles
every disagreement in an adjudication record labeled `human`; a majority is not a
consensus.

- **SC-008:** Given a task, when it is marked `qa-passed`, then both blind reviews,
  both cross-critiques and an adjudication for each disagreement exist, with labels,
  model ids, versions and hashes, and the blind hashes predate both critiques; a
  missing artifact, a critique recorded before both blind reviews, or a model review
  labeled `human` refuses.

**REQ-009 Infrastructure errors kept separate.** A trial outcome is one of `pass`,
`fail`, `infra-error` (closed subclasses: setup, provider, quota-stop, runtime-crash,
verifier-crash, config-drift) or `not-attempted`. Classification follows a rule
frozen before data. An infra error never counts as 0 or as a pass; it leaves the
agent-outcome denominator, is reported with its count, and bounds the rate both ways.
An agent that exceeds its registered time budget is a `fail`. Reruns use fresh run
ids and are all kept; the job validity threshold is OD-5. Accounting, frozen before
data: the unit is the registered trial; a trial has at most three attempts (the first
and two reruns); its outcome is that of its first attempt that is not an infra error;
it is an `infra-error` only when every attempt is, with the last attempt's subclass.
The OD-5 threshold divides infra-error trials by registered trials. Precedence: a job
over the threshold, or with a task that lost all its trials, is `invalid` whatever
else stopped it; otherwise a quota stop leaves the remaining trials `not-attempted`
and the job `stopped`, which SPEC-083 reports as `inconclusive`.

- **SC-009:** Given a synthetic job with injected infra errors, when trial records
  are summarized, then infra errors are counted apart, excluded from the agent
  denominator, shown in the bounds, and over the threshold the job is `invalid`; a
  trial with one infra attempt and a later pass counts once, as a pass; a quota stop
  over the threshold is `invalid`, and under it `stopped`.

**REQ-010 Pinned and recorded configuration.** Each trial records requested and
observed model id, reasoning effort, host and agent versions, CPU, memory, disk,
timeout, network policy and image digest when used. A mismatch is `config-drift`.

- **SC-010:** Given a trial whose observed model or effort differs from the request,
  or whose resource fields are missing, when it is validated, then it is
  `config-drift` or refused, never `pass` or `fail`.

**REQ-011 Fresh run ids, no cache reuse.** Each trial has a new run id from a
register, a fresh workspace and no reused result, session or cache (the SWE-bench
`run_id` hazard). Reuse is detected by provenance, not by byte equality: at start the
register issues a nonce to the trial, and the result record carries the run id,
workspace id and nonce. The workspace path has never been used, and host and session
caches are empty at start, which is recorded. Independent trials may produce identical
result bytes.

- **SC-011:** Given a trial whose run id is already registered, or a result whose run
  id or nonce does not match its trial or whose nonce was issued to another trial,
  when it is recorded, then it refuses; two independent trials with byte-identical
  score files are both accepted.

**REQ-012 Contamination record.** Each task carries a canary id and records its
public source date against each model's stated knowledge cutoff. Reports say the
canary is a detection aid and not a guarantee; no task is called contamination-free.

- **SC-012:** Given the corpus report, when it is reviewed, then each task shows
  canary, source date and cutoff relation, and the limitation text is present.

**REQ-013 No authority and handoff.** The frozen corpus manifest is handed to
SPEC-083 and SPEC-084 by hash. No record here authorizes execution. A SPEC-083
regression verdict needs at least 20 `qa-passed` tasks in `private-holdout`, a
feasibility target separate from H1 (owner, 2026-11-24). Under OD-1 and OD-7 the first
corpus gives about 4 to 10 such tasks, so SPEC-083 reports `descriptive-only` until
later batches of new lineages reach 20; OD-1 and OD-7 are unchanged.

- **SC-013:** Given the freeze record, when it is inspected, then it lists hashes,
  counts per partition, stratum and lineage, QA status per task, the `qa-passed`
  count in `private-holdout` against the 20-task target, and
  `executionAuthorization: false`.

## Owner decisions

The owner decided OD-1 to OD-7 on 2026-11-23 (T001). The chosen answers are in the
[owner review record](evidence/t001-owner-review.md); the options offered are in
this file as merged in #1515 (`f0793dfd`). On 2026-11-24 (T002,
S82-004) the owner added a separate private-holdout target in REQ-013; OD-1 and OD-7
are unchanged. On 2026-11-25 the owner settled the points in the
[refinement record](evidence/owner-decisions-20261125.md). A confirmed finding may
reopen a decision through a dated amendment.

Task construction conventions, decided by the owner on 2026-12-13
([record](evidence/owner-decisions-20261213.md)): the task statement is the fixing
change's title without type, scope and number plus the fail-to-pass test ids; the
family is the conventional-commit scope of the title, or `unscoped`; the initial-state
commit is the fixing change's parent, with the change's non-code paths applied on top;
the canary id is `braid-082-` and 24 random hex characters, kept when a task is
rebuilt; the resource budget is 900 s, 1 CPU, 2048 MiB memory and 1024 MiB disk; the
oracle is pinned to the QA host (Linux, Python 3.13) and runs without parallelism; a
task whose pass-to-pass list exceeds the schema's 256 ids is rejected as not
expressible.

- **OD-1 Corpus size.** Build about 30 candidates and freeze those that pass QA,
  between 20 and 50. Below 20 is a feasibility result.
- **OD-2 Lineage and stratum rules.** Conservative merge by shared PR, spec, fixture
  base or unresolved relation. Strata: SPEC-049 `continuity` and `coordination`, plus
  `repair` for single-change fixes, never pooled.
- **OD-3 Private split storage.** A local private store outside the repository, with
  only salted commitments in the repository, as in ADR 0018.
- **OD-4 Second reviewer.** Cross adversarial review: Claude and Codex review each
  task blind, then critique each other's report, and the owner adjudicates every
  disagreement. This deviates from Terminal-Bench 2.0's two human auditors.
- **OD-5 Infra policy.** At most 2 reruns per trial. A job is `invalid` when infra
  errors exceed 10 % of trials or a task loses all trials.
- **OD-6 Exploit-agent venue.** SPEC-084 after its gates. If SPEC-084 is infeasible,
  tasks stay `qa-incomplete`.
- **OD-7 Split proportions.** By lineage: 40 % discovery, 40 % holdout, 20 %
  private-holdout.
- **OD-8 Task construction amendment (2026-12-13).** Answer "Enmendar y reconstruir
  (Recomendado)" ([record](evidence/owner-decisions-20261213.md)), after the blind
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
- **OD-19 Addendum for `pr-524` and `pr-1376` (2026-12-16).** Answer "Añadir anexo y
  reconstruir (Recomendado)". The cross-critiques of 2026-12-16 found that the oracles of
  `pr-524` and `pr-1376` pin interface constants that their addenda do not give (for
  `pr-1376`, five refusal texts). Under OD-18 those constants are added to
  `corpus/statement-addenda.json`, both tasks are rebuilt through the same leak check, and
  their reviews and critiques are superseded and run again. Both are then accepted with a
  `with-gap` label; the `pr-524` and `pr-1376` reference defects are recorded (OD-16).
- **OD-20 `pr-1348` addendum line 1 is reworded (2026-12-16).** Answer "Reformular la línea
  y reconstruir (Recomendado)". Line 1 of the `pr-1348` addendum says a replay at another
  commit is refused, while a pass-to-pass test accepts it (a mutant that obeys the line
  fails that test). The line is reworded to match the oracle, the task is rebuilt, its
  reviews and critiques are superseded and run again, and it is accepted with a `with-gap`
  label; its two reference defects are recorded (OD-16).
- **OD-21 `pr-1134` is not a partial leak (2026-12-16).** Answer "Aceptar con with-gap, no es
  fuga (Recomendado)". The founder-decision fixture kept under OD-15 repeats only what the
  visible tests assert and quotes no reference line, so OD-17 does not apply. The task is
  accepted with `with-gap: weak-oracle` (a fill of only the first 256 MiB and a missing
  2 s hold pass every oracle test).
- **OD-22 Supplementary disagreements (2026-12-16).** Answer "Aceptar con etiqueta with-gap
  (Recomendado)". Where the supplementary Codex pass rejects a task that the canonical
  reviews accept (`pr-1318`, `pr-1357`, `pr-1380`, `pr-1488`) or accepts one that they
  reject (`pr-462`), its reproduced facts are weak-oracle gaps, not grounds for rejection
  under OD-14. The tasks are accepted and each gap is recorded in `corpus/gap-classes.json`
  with its mutant; a refuted claim (the `pr-1357` pass-to-pass failure came from the
  reviewer's sandbox) is recorded as refuted.
- **OD-23 Uniform addendum audit (2026-12-16).** Answer "Auditar las 27 y reconstruir
  (Recomendado)". The codex-on-claude critique of `pr-1013` found a pinned constant (the
  cookie-name form) missing from its statement, as in OD-18 and OD-19. Every public task is
  audited by a deterministic check for constants and names that the oracle pins and that the
  statement and addendum do not give; each task it finds gets them in
  `corpus/statement-addenda.json`, is rebuilt through the same leak check, and has its reviews
  and critiques superseded and run again.
- **OD-24 `pr-1078` oracle overspecification (2026-12-16).** Answer "Aceptar con with-gap
  (Recomendado)". The oracle requires implementation forms the statement does not ask for
  (the parenthesised `HOOK_SCRIPT` declaration, `ProxyHandler({})`, `python -I -c`); they are
  visible in the tests and the oracle discriminates the central behaviour. Accepted with
  `with-gap: oracle-overspecified`.
- **OD-25 `pr-1477` statement underspecification (2026-12-16).** Answer "Aceptar con with-gap
  (Recomendado)". Requirements present only in the visible tests and test ids (human-only
  floors, surrogate handling, canonical risk reasons) are recorded as
  `with-gap: statement-underspecified`; the task is accepted.
- **OD-26 `pr-1077` and `pr-1069` (2026-12-16).** Answer "Aceptar ambas con with-gap
  (Recomendado)". `pr-1077` is accepted with `with-gap: weak-oracle` (a broader read grant
  passes every oracle test) and `pr-1069` with `with-gap: host-limited`, like `pr-1049` and
  `pr-959`.
- **OD-27 Scope of the OD-23 addenda: public interface only (2026-12-16).** Answer "Anexo
  solo de interfaz pública (Recomendado)", after the OD-23 audit (`evidence/t012-od23-audit/`)
  found oracle-pinned constants missing from the statements of 12 tasks, all of them visible
  in the solver's `tests.patch`. Only public interface facts go into an addendum: error and
  refusal codes, messages, command-line flags, output and document keys, and public names
  and keyword arguments. Private names (leading underscore) and exact source lines that the
  oracle pins are not added (an addendum must not quote the reference solution); they are
  recorded as `with-gap: oracle-overspecified`. The audit is not exhaustive (its candidate
  script misses f-string fragments and names that also exist elsewhere in the initial tree;
  the mutant check found ten such items by hand), and this is recorded as its limit.
- **OD-28 Public constants the OD-23 audit missed (2026-12-16).** Answer "with-gap y fuera del
  limpio (Recomendado)". The cross-critiques of the OD-27 tasks found public constants that
  their oracles pin and their addenda omit (`pr-1026`: `BUNDLE_FILES` and the `stream-truncated`
  reason; `pr-668`: the `host marker` message fragment and the 4096-byte limit; `pr-959`:
  `client_hello`). No further rebuild: the three tasks are labelled
  `with-gap: statement-underspecified` and are outside the clean subset.
- **OD-29 Disclosures in `pr-1049` and `pr-668` (2026-12-16).** Answer "Fuga parcial, fuera
  del limpio (Recomendado)". The exact rendered sandbox rules in the `pr-1049` `tests.patch` and
  the single-`lstat` technique in the `pr-668` statement (a fix-commit bullet kept by OD-8(c))
  are treated like OD-17: `with-gap: partial-leak`, outside the clean subset.
- **OD-30 `pr-1069` central integration ungraded (2026-12-16).** Answer "Aceptar fuera del
  limpio (Recomendado)". The oracle grades the process-table and lineage components but not the
  supervisor integration the title names (a broken watchdog passes). The task is accepted with
  `with-gap: ungraded-central-integration`, outside the clean subset.
- **OD-31 Two-tier analysis subset, preregistered before any trial (2026-12-16).** Answer "Dos
  niveles, preregistrados ya (Recomendado)", after the T012 gap classes left one `clean` task of
  27. OD-14 is amended before any SPEC-083 trial data exists. The `clean` label stays strict.
  A second subset, the analysis subset, excludes only tasks with a severe cause
  (`partial-leak`, `ungraded-central-integration`, `statement-underspecified`,
  `collection-setup`) or excluded by a ruling; `weak-oracle`, `ungraded-hunk`,
  `reference-defect` and `oracle-overspecified` are mild and do not exclude. SPEC-083 reports
  every result on the whole corpus, on the analysis subset and on the clean subset, and a
  conclusion holds only if it holds on the whole corpus and on the analysis subset; the clean
  subset is reported descriptively.
- **OD-32 Gap causes follow the live reproductions (2026-12-16).** Answer "Registrar lo
  reproducido (Recomendado)". Causes are taken from what the live (non-superseded) reviews and
  critiques reproduced; where a ruling (OD-19, OD-20) cited facts from superseded critiques, the
  adjudication notes it. Newly reproduced reference defects (`pr-526`, `pr-1048`, `pr-1049`,
  `pr-1069`, `pr-1363`, `pr-1477`) are handled like OD-16: recorded, the task kept, develop fixed
  in a separate pull request.
- **OD-33 Same facts, same label (2026-12-16).** Answer "Sí, mismo trato (Recomendado)".
  `pr-1649` and `pr-1077` are also `statement-underspecified` (OD-28) and `pr-1488` is
  `partial-leak` (OD-29: its statement bullets name `check_profile_binding`); all three are
  outside the clean and analysis subsets.

## Open questions

- **OQ-1** Does the owner approve adding `private-holdout` to
  `harness_verification.py` (plan.md)? Raised at T003 and still undecided; the T003
  schemas do not depend on the answer (`evidence/t003.json`).

## Non-functional requirements

No performance or availability requirement applies: this spec defines formats and
procedures. Numeric limits are in REQ-005, REQ-006, REQ-009, REQ-013 and OD-1, OD-5,
OD-7. Privacy constraints are under "Security and privacy".

## Security and privacy

- Private held-out bytes, plain identity hashes, private task ids and the secret salt
  MUST stay outside the public tree (REQ-005).
- No record MUST authorize execution (REQ-013).

## Terminology

Shared terms follow `TERMINOLOGY.md`. Glossary of terms this spec introduces:

- Lineage: a connected component of the task relation graph (REQ-004).
- Oracle: the fail-to-pass and pass-to-pass tests of a task (REQ-002).
- No-op check: the verifier run on the unchanged initial state (REQ-006).
- Canary id: an identifier carried by each task as a contamination detection aid, not
  a guarantee (REQ-012).
- Salted commitment: SHA-256 over the per-corpus secret salt followed by the file
  bytes (REQ-005).

Values named in this spec:

- Origin: `repository-history`, `synthetic`.
- Stratum: `continuity`, `coordination`, `repair`.
- Partition: `discovery`, `holdout`, `private-holdout`. L3 stays unassigned until
  resolved (REQ-004).
- QA status (closed): `pending` (built, no QA check yet), `qa-incomplete` (a QA
  check not yet passed or not runnable, for example the exploit agent under OD-6),
  `qa-passed`, `rejected`, `withdrawn` (private store deleted).
- Trial outcome: `pass`, `fail`, `infra-error`, `not-attempted`.
- Infra-error subclass: `setup`, `provider`, `quota-stop`, `runtime-crash`,
  `verifier-crash`, `config-drift`.
- Job state named in REQ-009: `invalid`, `stopped`.
- Review label: `model`, `human`.

## Non-goals

Trials, containers, Harbor (SPEC-084); telemetry (SPEC-086); native cohorts.
Verdicts and promotion are excluded under "Purpose and scope".

## Risks

- Risk: few merged PRs may have a clean fail-to-pass test, so H1 may fail (REQ-003).
- Risk: 20 % of 20–50 tasks is below SPEC-083's 20-task minimum, so the first corpus
  supports descriptive results only (REQ-013).
- Risk: one repository couples tasks, so inference counts lineages, not tasks
  (REQ-004).
- Risk: history is public, so models may have seen fixes. The private split limits
  optimizer leakage only, and repeated held-out use still leaks through selection
  (REQ-005, REQ-012).
- Risk: a model reviewer may share blind spots with the agents under test (REQ-008).
- Risk: infra classification could be chosen after seeing data; the rule is frozen
  before data (REQ-009).

## Assumptions

- Assumption: local Git history holds merged PRs whose tests fail at the parent commit
  and pass at the merge commit (REQ-003).
- Assumption: the SPEC-049 `harness_verification` partitions and D1–D3 rules stay as
  merged (REQ-004).
- Assumption: SPEC-084 provides a venue for the exploit agent; otherwise tasks stay
  `qa-incomplete` (REQ-007).
- Assumption: infra-error classes can be decided from recorded logs by a rule frozen
  before data (REQ-009).

## Exit criteria

Verification is complete when each of procedure_001 to procedure_013 in the
[validation plan](validation-plan.md) has obtained evidence, passing or failing, recorded against its task
in [tasks.md](tasks.md), and the T016 freeze record exists. A yield below 20
`qa-passed` tasks completes verification as a feasibility result (H1). The test
commands that exist are listed in the validation plan under "Test commands"; the
structural gate is `python3 -m scripts.validate_spec_kit`.

## Dependencies

SPEC-049 (D1–D3, T005 roster, `harness_verification` partitions); SPEC-083 and
SPEC-084 consume the corpus; ADR 0045 (proposed); ADR 0018 (private data outside
Git history). None blocks drafting.

Dependency checks and failures, each from a rule above:

- The SPEC-049 frozen record of a `synthetic` task is checked by its recorded
  SHA-256; a different hash refuses the task record (REQ-002, SC-002).
- The frozen selection rule is checked by its pinned SHA-256 before any inventory
  run; different bytes refuse the run (REQ-003, SC-003).
- If SPEC-084 provides no venue for the exploit agent, tasks stay `qa-incomplete`
  (OD-6, REQ-007).
- If the owner deletes the private store, its tasks are `withdrawn` and the public
  receipts then refer to nothing (REQ-005; plan.md, Rollback).

## References

- [Harnessing benchmark](../../docs/strategy/HARNESSING_BENCHMARK.md) (F6),
  [ADR 0045](../../docs/adr/0045-hybrid-harness-evaluation-substrate.md),
  [ADR 0018](../../docs/adr/0018-private-source-sidecar-and-disposable-labs.md)
- [SPEC-049](../049-harness-evaluation-learning/spec.md) and its
  [evaluation protocol](../049-harness-evaluation-learning/evaluation-protocol.md)
- [Terminal-Bench 2.0](https://arxiv.org/html/2601.11868v1),
  [SWE-bench evaluation guide](https://github.com/SWE-bench/SWE-bench/blob/main/docs/guides/evaluation.md),
  [Demystifying evals](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents),
  [infrastructure noise](https://www.anthropic.com/research/infrastructure-noise)

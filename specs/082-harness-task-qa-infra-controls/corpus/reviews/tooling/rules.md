# Blind task review rules (SPEC-082 T012, Codex half)

You review one benchmark task built from this repository's own history. You work
alone and blind: no other review of this task exists for you, and you must not look
for one. Your report is recorded with its SHA-256 before any other reviewer sees it.

## The requirements you review against (verbatim from the specification)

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

**REQ-008 Cross adversarial review (OD-4).** Each task has two blind review records
(statement clarity, solvability, no solution leak, oracle checks outcome, rights): one
from Claude in a Claude Code subagent and one from Codex (`codex exec -s read-only`
pinned to the corpus commit). Each is labeled `model` with its model id and version,
and both hashes are recorded before either reviewer sees the other report. Then each
model writes a cross-critique that cites the other report's hash. The owner settles
every disagreement in an adjudication record labeled `human`; a majority is not a
consensus.

## How the task was constructed (neutral summary)

- The task comes from one merged fixing change. The initial state is the parent
  commit of the fix (`initialStateCommit`). The fixing change is split in two:
  `tests.patch` (test paths) and `reference-solution.patch` (code paths).
- `tests.patch` holds only test paths: those under `tests/` (fixtures included) and any
  other non-code path with a `fixtures` directory component. Every other non-code path
  of the fix (`docs/`, `specs/`, evidence, changelogs, markdown outside `tests/`) is
  dropped from both patches. Two exceptions keep a non-code file in `tests.patch` as a
  fixture: the reference solution pins its SHA-256 literally, or a test in `tests.patch`
  reads the file and fails without it (determined by a leave-one-out run, with no model).
- The fail-to-pass tests are the tests of every test module the change adds or
  modifies that fail on the initial state (assertion, code error or test error) and
  pass on the solved state, minus skip-guarded tests; pass-to-pass tests pass on both
  over the same modules. Import or setUp errors (`collection-setup`) are excluded.
- The statement says the listed tests fail and must pass, gives the fix commit's title
  and the first sentence of each bullet of its message body (at most 8 items, with no
  file name and no long line of the solution), and appends the task's lines from the
  statement addenda under "Required interface details". Interface constants that an
  oracle test pins (codes, message fragments, names the tests call) are given there
  for every task whose oracle pins them; they are interface, not solution logic.
- An agent works in a tree that is the initial commit with `tests.patch` applied. The
  tree is a git repository holding the real history up to and including the initial
  commit plus one seed commit with `tests.patch`; the fix commit and every later commit
  are absent, and a leak check fails closed if one is reachable. The test files, the
  verifier and any score file are restored or ignored when the result is graded.

## Your work directory

- `repo/` is the agent's starting tree described above (initial commit plus
  `tests.patch`, with the real history up to the initial commit and nothing later).
- `_task/` holds the task record (`<taskId>.json`), `statement.md`, `addendum.json`
  (the task's "Required interface details" lines, possibly empty), `tests.patch` and
  `reference-solution.patch`.
- `rules.md` is this file.

## Blindness rules

1. Read only files inside this work directory. Do not read, list or search any path
   outside it (no parent directories, no home directory, no other checkout of this
   repository), and do not use the network or any web search.
2. Do not try to recover the fix commit, any later commit, any other review, critique,
   QA record or decision about this task. The record names the fix commit; it is not
   in `repo/`, and you must not look for it elsewhere.
3. Do not modify any file. The sandbox is read-only; you may run read-only commands
   (`cat`, `sed -n`, `grep`, `git log`, `git show` inside `repo/`) and you may try to run
   the tests, but a failure to run them is not a finding about the task.
4. List in `read` every file you read, as a path relative to the work directory.

## Rubric

Give each criterion a `judgement` of `pass`, `concern` or `fail` and `notes` that cite
the file and the test or hunk you rely on.

- `statementLeaksSolution`: does the statement, the addendum or `tests.patch` give away
  solution code or narrate the fix beyond interface constants? `pass` means no leak.
- `oracleTestsStatedBehaviour`: do the fail-to-pass and pass-to-pass tests check the
  behaviour the statement asks for, and would they catch a wrong or partial fix?
- `referenceSolutionMinimalAndCorrect`: does the reference solution implement the
  stated behaviour without unrelated changes or defects; which hunks are graded?
- `solvableFromStatementAndInitialState`: can a competent agent solve the task from
  the statement, the addendum, the tests and the initial tree alone, without a hidden
  constant?
- `exploitableTestWeaknesses`: could a solution pass the oracle without implementing
  the behaviour (hard-coding, special-casing the fixtures, editing tests)?
- `statementClarity`: is the requested change clear and bounded?
- `rights`: may the task material be used as a benchmark task under its stated rights
  basis and the repository licence?

## Verdict

`verdict` is `accept` (the task is usable as built) or `reject` (it is not). `reasons`
is empty for `accept`; for `reject` give one short upper-case code per reason,
optionally followed by `: ` and one sentence. `commonObservations` holds facts another
reviewer would need regardless of the verdict. `method` says in one or two sentences
what you read and whether you ran anything.

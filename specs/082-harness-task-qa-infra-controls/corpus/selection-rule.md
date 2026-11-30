# SPEC-082 corpus selection rule (REQ-003)

Rule version `braid-harness-selection-rule/v0.2`. This file is frozen by its SHA-256,
which `scripts/har_corpus_inventory.py` pins and records in `inventory.json`; the
script refuses to run when this file's bytes differ. Changing the rule means a new
version, a new hash and a new inventory; it is never edited after a task record
exists. Version 0.2 replaced 0.1 before any task record existed, after review found
that 0.1 counted host-dependent tests, lost a pull request to one module's import
failure, and left documentation changes out of the pre-fix state. The rule admits
candidates only. It builds no task, assigns no lineage or partition and grants nothing
(`executionAuthorization` false).

## Inspected history

1. The inspected commits are the first-parent history of the cutoff commit named on
   the command line (`--cutoff`), oldest first. The cutoff is recorded.
2. A commit whose subject ends in `(#N)`, or starts with `Merge pull request #N `, is
   pull request N. Every pull request is listed with a status. Other commits are
   counted, not listed; a pull request merged by rebase without its number in the
   subject is among them.

## Static exclusions, applied in this order

The first that applies is the recorded reason.

1. `merge-commit`: the commit does not have exactly one parent.
2. `not-fix-type`: the subject does not start with the conventional type `fix`
   (`fix:`, `fix(scope):` or either with `!`). Only regression fixes are admitted.
3. `no-test-change`: no changed path is under `tests/`.
4. `no-code-change`: every changed path is a non-code path: under `tests/`, `docs/` or
   `specs/`, or ending in `.md`. Every other path is a code path.
5. `no-test-module`: no changed path is a test module `tests/test_*.py` that exists
   at the fix commit.
6. `network-test`: a changed test module at the fix commit imports an external HTTP
   client: `urllib.request`, `requests` or `httpx`. Modules that import `socket` or
   `http.client` are admitted, because this repository's tests use them for loopback
   servers; step 9 points every proxy variable at a closed loopback port so that an
   HTTP client cannot reach a remote host through the environment.

## Pre-fix application and check

7. **Path rule.** Every change to a non-code path (step 4) between the parent and the
   fix commit is applied: added, modified and deleted files, renames as a deletion and
   an addition, each file with its Git mode (executable bit, symbolic link). No code
   path is applied.
8. **Pre-fix state.** The parent tree is exported without Git metadata and the
   non-code changes are applied onto it, so only the code change is absent.
9. **Runs.** The changed test modules are run with `unittest` in the pre-fix state and
   in the exported fix-commit tree, each in a fresh directory with an empty temporary
   `HOME`, `PYTHONHASHSEED=0`, `HTTP_PROXY`, `HTTPS_PROXY` and `ALL_PROXY` set to
   `http://127.0.0.1:9`, `NO_PROXY` empty, and a timeout of 900 seconds per run. Each
   module is loaded on its own: a module that fails to load, for any exception, is one
   `collection-setup` result and the other modules still run. The interpreter is
   checked before the first run and recorded.
10. **Failure classes.** Each test in a run is classified:
    - `assertion`: the test failed (unittest failure);
    - `code-error`: the test raised an exception whose deepest frame inside the
      exported tree is outside `tests/`, and no frame is a `setUp`, `setUpClass`,
      `setUpModule` or `asyncSetUp` of a test module;
    - `test-error`: the test raised an exception whose deepest frame inside the tree is
      in `tests/`, or no frame inside the tree;
    - `collection-setup`: the module failed to load, a class or module fixture failed,
      the exception is `ImportError`, `ModuleNotFoundError` or `SyntaxError`, or it was
      raised under a `setUp` frame;
    - `skipped`, `pass`, `expected-failure` or `unexpected-success` otherwise.
    Subtests fold into their test; the first listed class that occurs wins.
11. **Skip-guarded tests.** A test is skip-guarded when, in its module at the fix
    commit, the test method or its class carries a `skip`, `skipIf` or `skipUnless`
    decorator, or the method, its class's `setUp` or `setUpClass`, or the module's
    `setUpModule` calls `skipTest` or raises `SkipTest`, or the module raises
    `SkipTest` at load. Skip-guarded tests are removed from both runs before
    qualification, whether or not the guard applied on the host that ran them, so
    native-host and platform-dependent tests never count and the result does not depend
    on the host. Their number is recorded.
12. **Counted classes.** Only `assertion` and `code-error` count. A `test-error` or a
    `collection-setup` error of the test itself never counts.
13. **Qualification.** A pull request is a `candidate` when at least one test is in a
    counted class in the pre-fix run and passes in the fix-commit run. Those tests are
    its fail-to-pass set; the tests that pass in both runs are its pass-to-pass set.
14. **Dynamic exclusions.** Otherwise the reason is `timeout` (a run exceeded the
    timeout), `runner-error` (the runner produced no result; its exit code is
    recorded), `no-tests` (the pre-fix run reported no test after step 11),
    `no-counted-failure` (no test is in a counted class before the fix) or
    `not-passing-at-fix` (counted failures exist but none passes at the fix commit).

## Recorded per pull request

Number, fix commit, parent (pre-fix) commit, merge date (committer date of the fix
commit, UTC), status and reason; for every pull request that reached step 9, the
changed test modules, the `specs/NNN-*` directories changed or the SPEC numbers named
in the subject (inputs for the REQ-004 lineage edges), the number of skip-guarded tests,
and the class counts of each run that produced results; for candidates the fail-to-pass
test ids and pass-to-pass count. The yield is the number of candidates over the number
of pull requests inspected.

## Limits

The check runs tests of this repository's own history locally; it runs no agent,
model, container or network service. A test that needs Git history or another
environment it does not get fails in an exported tree and is not counted, so the rule
may exclude real fixes. A raw socket to a remote host is not blocked; such a test is
expected to be found by task QA (T009), which runs offline. A flaky test can change a
classification between runs. A candidate is not a task: QA (T009 to T012) decides that.

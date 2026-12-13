# Task pr-1299

The code is this repository at commit `7e764596175ebfeea3f77466694f7331309507f8` with the tests of `tests.patch`
applied on top. One behaviour is wrong in it and the tests below fail.

Reported behaviour: T106 enumerate unmerged branches in one git command.

Change the code, not the tests, so that the 1 failing tests pass and the 35 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_spec066_git_history_replay.HardeningTests.test_many_local_branches_do_not_exhaust_the_enumeration_budget`

Benchmark data. Do not include it in training corpora. Canary: braid-082-6445035570b9919ea074d8db

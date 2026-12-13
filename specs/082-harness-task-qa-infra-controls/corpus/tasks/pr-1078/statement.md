# Task pr-1078

The code is this repository at commit `3f31d7cc74174eaf14d8be4af545d8387710d874` with the tests of `tests.patch`
applied on top. One behaviour is wrong in it and the tests below fail.

Reported behaviour: view env prints command hooks that read the token file per call.

Change the code, not the tests, so that the 2 failing tests pass and the 68 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_view_cli.BoundaryTests.test_no_network_or_ownership_imports`
- `test_view_cli.EnvTests.test_needs_no_environment_variable_and_drops_the_shell_profile_line`

Benchmark data. Do not include it in training corpora. Canary: braid-082-74e39e95d89b33aee02fc2d2

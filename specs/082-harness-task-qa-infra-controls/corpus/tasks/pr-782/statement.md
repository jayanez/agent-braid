# Task pr-782

The code is this repository at commit `8de4647d6253e575a9fdb726e48570a4a6fb47b7` with the tests of `tests.patch`
applied on top. One behaviour is wrong in it and the tests below fail.

Reported behaviour: refuse native lab backends under offline or zero-session manifests.

Change the code, not the tests, so that the 2 failing tests pass and the 26 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_harness_lab.ContainmentTests.test_native_backend_requires_matching_host_kind_and_native_sessions`
- `test_harness_lab.ContainmentTests.test_qualified_native_backend_refuses_an_offline_manifest`

Benchmark data. Do not include it in training corpora. Canary: braid-082-4c3641459b9ef8598f523115

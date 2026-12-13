# Task pr-1477

The code is this repository at commit `05b53f3ed8b9d2cf4adcd4d883299abf7dd1aa59` with the tests of `tests.patch`
applied on top. The tests below fail; make them pass.

Reported behaviours:

- bind receipts and compilation to their inputs (C67 findings)
- bind receipts and compilation to their inputs (C67-002/003/004/007/008/009)
- C67-002
- C67-003
- C67-004
- C67-007
- C67-008
- C67-009

Change the code, not the tests, so that the 4 failing tests pass and the 49 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_harness_assurance_receipts.C67ReviewFindingTests.test_lone_surrogate_in_the_owner_statement_is_an_invalid_record`
- `test_harness_assurance_risk.ClassificationConsistencyTests.test_hidden_size_and_shared_file_reasons_are_refused`
- `test_harness_assurance_risk.ProfileBindingTests.test_line_threshold_and_sensitive_reason_are_bound`
- `test_harness_assurance_risk.ProfileBindingTests.test_stale_classification_from_another_profile_is_refused`

Benchmark data. Do not include it in training corpora. Canary: braid-082-1d2dab4a8786a676ab71cf91

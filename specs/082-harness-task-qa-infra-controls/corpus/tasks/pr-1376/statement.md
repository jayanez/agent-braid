# Task pr-1376

The code is this repository at commit `4ff39bc6ca1b1edcfe47b1bacce3856c48e406d0` with the tests of `tests.patch`
applied on top. One behaviour is wrong in it and the tests below fail.

Reported behaviour: name rollout attempts and System One episodes by pseudonyms.

Change the code, not the tests, so that the 4 failing tests pass and the 26 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_lightning_adapter.AdapterTests.test_each_name_kind_has_its_own_hmac_domain`
- `test_lightning_adapter.AdapterTests.test_rollout_triplets_are_redacted_with_rewards_and_losses`
- `test_spec074_boundaries.IdentifierLeakTests.test_a_raw_id_in_an_output_is_detected`
- `test_spec074_boundaries.IdentifierLeakTests.test_no_output_or_error_names_a_source_id`

Benchmark data. Do not include it in training corpora. Canary: braid-082-db4b497673d8cc9e91ba6734

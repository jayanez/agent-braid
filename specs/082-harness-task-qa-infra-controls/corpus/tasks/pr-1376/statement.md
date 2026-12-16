# Task pr-1376

The code is this repository at commit `4ff39bc6ca1b1edcfe47b1bacce3856c48e406d0` with the tests of `tests.patch`
applied on top. The tests below fail; make them pass.

Reported behaviours:

- name rollout attempts and System One episodes by pseudonyms
- separate every name domain and drop raw refusal chains

Required interface details:

- A pseudonym is the kind, a hyphen and the first 16 hex characters of HMAC-SHA256 keyed by the salt over the domain bytes of its kind followed by the UTF-8 bytes of the value.
- The domain bytes per kind are `turn` + NUL for turn (this changes the empty domain turn names use today), `loom` + NUL for strand (unchanged), `rollout` + NUL for attempt and `system-one` + NUL for episode, where NUL is the single byte 0x00.
- The tests pin one name per kind for one value and salt, so a different domain string fails them.
- The five refusals of the leak test are `AdapterError`s raised `from None` (no cause and no implicit context) whose message, and only argument, is exactly: `No events for the attempt` (a rollout read with no events for the requested attempt), `Run refused` (a rollout read whose run cannot be used), `Host transcript refused: invalid-json` (a host transcript that is not valid JSON), `Loom stream refused: execution-authorization` (a Loom stream whose execution authorization is not false) and `System One episodes refused` (an unreadable System One episode source). No message names a source id.

Change the code, not the tests, so that the 4 failing tests pass and the 26 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_lightning_adapter.AdapterTests.test_each_name_kind_has_its_own_hmac_domain`
- `test_lightning_adapter.AdapterTests.test_rollout_triplets_are_redacted_with_rewards_and_losses`
- `test_spec074_boundaries.IdentifierLeakTests.test_a_raw_id_in_an_output_is_detected`
- `test_spec074_boundaries.IdentifierLeakTests.test_no_output_or_error_names_a_source_id`

Benchmark data. Do not include it in training corpora. Canary: braid-082-db4b497673d8cc9e91ba6734

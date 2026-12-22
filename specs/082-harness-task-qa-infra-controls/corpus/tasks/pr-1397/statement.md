# Task pr-1397

The code is this repository at commit `e68f071e546a8e79c5ac7c25ffcbaa8a517ac8b6` with the tests of `tests.patch`
applied on top. The tests below fail; make them pass.

Reported behaviour: ignore informational Claude system events in the host stream.

Required interface details:

- The informational Claude stream events are those with `type` `system` and `subtype` exactly one of `hook_started`, `hook_progress`, `hook_response`, `task_summary`, `thinking_tokens` and `post_turn_summary`; any other system subtype (or a missing, null or differently cased one) remains `unknown-event-type`.

Change the code, not the tests, so that the 2 failing tests pass and the 45 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_harness_host_claude.ClaudeHostTests.test_non_init_system_events_are_ignored_and_never_exported`
- `test_harness_host_claude.ClaudeHostTests.test_non_init_system_events_do_not_mask_init_or_result_checks`

Benchmark data. Do not include it in training corpora. Canary: braid-082-848dad850b985bc2bbc7a913

# Task pr-1078

The code is this repository at commit `3f31d7cc74174eaf14d8be4af545d8387710d874` with the tests of `tests.patch`
applied on top. The tests below fail; make them pass.

Reported behaviour: view env prints command hooks that read the token file per call.

Change the code, not the tests, so that the 8 failing tests pass and the 68 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_view_cli.BoundaryTests.test_no_network_or_ownership_imports`
- `test_view_cli.EnvTests.test_a_wrong_token_is_refused_and_the_hook_still_exits_zero`
- `test_view_cli.EnvTests.test_names_the_token_file_and_prints_no_credential`
- `test_view_cli.EnvTests.test_needs_no_environment_variable_and_drops_the_shell_profile_line`
- `test_view_cli.EnvTests.test_prints_observational_command_hooks_for_claude`
- `test_view_cli.EnvTests.test_quotes_a_token_file_path_with_spaces_and_quotes`
- `test_view_cli.EnvTests.test_the_command_exits_zero_silently_when_the_viewer_is_down_and_the_token_missing`
- `test_view_cli.EnvTests.test_the_command_posts_the_payload_and_it_is_ingested`

Benchmark data. Do not include it in training corpora. Canary: braid-082-74e39e95d89b33aee02fc2d2

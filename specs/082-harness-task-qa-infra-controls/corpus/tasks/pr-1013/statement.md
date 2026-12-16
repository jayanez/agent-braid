# Task pr-1013

The code is this repository at commit `8365ae78aeec2be836b3327364a1045649ca967a` with the tests of `tests.patch`
applied on top. The tests below fail; make them pass.

Reported behaviours:

- newest-first report loading, per-instance cookie, REQ-013 text (SPEC-061 T045/T046)
- apply pre-PR review findings (SPEC-061 T045/T046)

Required interface details:

- Each `ViewServer` names its session cookie `braid_view_<port>`, where `<port>` is its bound port, and exposes that name as the attribute `cookie_name`.

Change the code, not the tests, so that the 5 failing tests pass and the 130 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_view_serve.CredentialTests.test_open_code_is_exchanged_once_for_a_strict_http_only_cookie`
- `test_view_serve.CredentialTests.test_requests_without_or_with_wrong_credentials_get_404`
- `test_view_serve.CredentialTests.test_two_viewers_on_loopback_keep_separate_sessions`
- `test_view_tail.BoundTests.test_when_a_store_cap_is_reached_the_newest_report_copies_win`
- `test_view_tail.IngestTests.test_nested_artifacts_get_a_root_relative_posix_evidence_path_with_newest_directory_first`

Benchmark data. Do not include it in training corpora. Canary: braid-082-ca22f4f212d1ebeadaa9e11d

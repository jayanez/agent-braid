# Task pr-1318

The code is this repository at commit `6905b5ba61b49a715f9a407a8dd2c31c743df00f` with the tests of `tests.patch`
applied on top. One behaviour is wrong in it and the tests below fail.

Reported behaviour: list each GitHub record once across shifted pages.

Change the code, not the tests, so that the 2 failing tests pass and the 36 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_github_tracking.PaginationTests.test_record_repeated_across_a_shifted_page_boundary_is_listed_once`
- `test_github_tracking.PaginationTests.test_shifted_issue_listing_is_not_a_duplicate_marker`

Benchmark data. Do not include it in training corpora. Canary: braid-082-0ede415e2a443943fd9604ed

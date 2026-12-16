# Task pr-1368

The code is this repository at commit `87395f9d00be8e664f1ccf5234569e134e19f09d` with the tests of `tests.patch`
applied on top. The tests below fail; make them pass.

Reported behaviours:

- name Loom strands by salted pseudonyms
- rename Loom ids by schema position with one name map

Required interface details:

- When two strand or operation ids of one stream get the same name, the Loom reader raises `AdapterError` with code `source-invalid` and the message `Loom strand pseudonyms collide`.

Change the code, not the tests, so that the 2 failing tests pass and the 17 tests that pass now still pass. The test files, the verifier and any score file are restored or ignored when the result is graded.

Failing tests that must pass:

- `test_lightning_adapter.AdapterTests.test_loom_messages_and_triplets`
- `test_lightning_adapter.AdapterTests.test_loom_strand_ids_are_pseudonyms`

Benchmark data. Do not include it in training corpora. Canary: braid-082-acc52c7ad532765654e1c9d7
